"""Merge dialog, following the SonarDZPRO selection and interval workflow."""
import numpy as np
from PySide6.QtCore import Qt,QThread,Signal
from PySide6.QtGui import QKeySequence,QShortcut
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QTableWidget,
    QTableWidgetItem,QDoubleSpinBox,QFormLayout,QPushButton,QMessageBox,QFileDialog,
    QInputDialog,QProgressBar,QCheckBox)
import pyqtgraph as pg
from pyproj import Transformer
from echodzpro.projects.merge import geographic,make_plan,write_merge,intervals
from echodzpro.readers.io import CancellationToken,Cancelled
from echodzpro.readers.rsd_project import retained,DEFAULT_BUDGET
from .qt_tiles import TileLayer
from .basemap import BASEMAP_CREDITS

class MergeWorker(QThread):
    progress=Signal(str,int)
    def __init__(self,plan,path,options,parent):
        super().__init__(parent);self.plan=plan;self.path=path;self.options=options
        self.token=CancellationToken();self.result=None;self.error=None
    def run(self):
        try:self.result=write_merge(self.plan,self.path,token=self.token,progress=lambda s,d,t:self.progress.emit(s,int(100*d/max(t,1))),**self.options)
        except Exception as exc:self.error=exc

class MergeProgress(QDialog):
    def __init__(self,plan,path,options,parent):
        super().__init__(parent);self.setWindowTitle("Merge Seismics")
        layout=QVBoxLayout(self);self.label=QLabel("Verifying sources...");self.bar=QProgressBar();self.cancel=QPushButton("Cancel")
        for w in (self.label,self.bar,self.cancel):layout.addWidget(w)
        self.worker=MergeWorker(plan,path,options,self)
        self.worker.progress.connect(self.update_progress);self.worker.finished.connect(self.accept);self.cancel.clicked.connect(self.reject)
    def update_progress(self,s,n):
        if self.cancel.isEnabled():self.label.setText(s);self.bar.setValue(n)
    def reject(self):
        self.worker.token.cancel();self.cancel.setEnabled(False);self.label.setText("Cancelling...")
    def execute(self):
        self.worker.start();self.exec();self.worker.wait()
        if self.worker.error:raise self.worker.error
        return self.worker.result

class MergeDialog(QDialog):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.project=owner.session.project
        self.setWindowTitle("EchoDZPRO | Merge Seismics");self.resize(1050,680)
        self.entries=[e for e in self.project.entries if str(e.profile.modality)=="Seismics"]
        self.destination=None;self.plan=None;self.selection=[];self.interval_mode=False;self.endpoints=[]
        self.undo=[];self.redo=[];self.preview_items=[];self.interval_items=[]
        root=QVBoxLayout(self);row=QHBoxLayout();root.addLayout(row,1)
        left=QVBoxLayout();row.addLayout(left,2)
        self.map=pg.PlotWidget(background="#dfe7ec");self.map.setAspectLocked(True);self.map.setMenuEnabled(False)
        self.map.getViewBox().setMouseMode(pg.ViewBox.PanMode)
        self.map.hideAxis("left");self.map.hideAxis("bottom")
        self.map.setStyleSheet("border: 2px solid #16943b;")
        left.addWidget(QLabel("Merge Seismics Mode"));left.addWidget(self.map,1)
        controls=QHBoxLayout();left.addLayout(controls)
        fit=QPushButton("Fit tracks");fit.clicked.connect(self.fit);controls.addWidget(fit)
        self.base=QCheckBox("Satellite");controls.addWidget(self.base)
        credit=QLabel(BASEMAP_CREDITS["satellite"]);credit.setOpenExternalLinks(True);credit.setWordWrap(True);left.addWidget(credit)
        self.tiles=TileLayer(self.map);self.base.toggled.connect(lambda b:(self.tiles.start() if b else self.tiles.stop(),credit.setVisible(b)))
        self.routes={};self.lines={}
        transform=Transformer.from_crs(4326,3857,always_xy=True)
        for i,e in enumerate(self.entries):
            try:
                xy=geographic(e.profile)
                x,y=transform.transform(xy[:,0],xy[:,1],errcheck=True)
                route=np.column_stack([x,y]);self.routes[i]=route
                self.lines[i]=self.map.plot(x,y,pen=pg.mkPen("#555555",width=2))
            except Exception:pass
        self.map.scene().sigMouseClicked.connect(self.clicked)
        right=QVBoxLayout();row.addLayout(right,1)
        right.addWidget(QLabel("Select tracks on map or in table."))
        self.table=QTableWidget(len(self.entries),3);self.table.setHorizontalHeaderLabels(["Join","Order","Source file"]);right.addWidget(self.table,1)
        self.table.blockSignals(True)
        for i,e in enumerate(self.entries):
            item=QTableWidgetItem(str(e.profile.shape[1])+" traces");item.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if e.id==owner.session.active.id else Qt.CheckState.Unchecked)
            self.table.setItem(i,0,item)
            self.table.setItem(i,1,QTableWidgetItem(""));self.table.setItem(i,2,QTableWidgetItem(e.path.name))
            for j in (1,2):self.table.item(i,j).setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsSelectable)
        self.table.blockSignals(False);self.table.resizeColumnsToContents();self.table.itemChanged.connect(self.changed)
        self.selection=self.checked()
        buttons=QHBoxLayout();right.addLayout(buttons)
        for label,value in (("Select all",True),("Clear",False)):
            b=QPushButton(label);b.clicked.connect(lambda _,v=value:self.set_selection(list(range(len(self.entries))) if v else []));buttons.addWidget(b)
        form=QFormLayout();right.addLayout(form);self.limits=[]
        for label,value,lo,hi in (("Max. join distance (m)",30,.001,1e7),("Max. UTC gap (s)",30,0,3600),("Max. heading change (deg)",60,.001,180)):
            from .qt_filter_form import CompactNumber
            spin=CompactNumber();spin.setDecimals(3);spin.setRange(lo,hi);spin.setValue(value);spin.valueChanged.connect(self.replan);form.addRow(label,spin);self.limits.append(spin)
        self.status=QLabel();self.status.setWordWrap(True);right.addWidget(self.status)
        self.preview=QPushButton("Merge preview (hold)");self.preview.pressed.connect(self.show_preview);self.preview.released.connect(self.hide_preview);right.addWidget(self.preview)
        self.interval=QPushButton("Select interval on map");self.interval.setCheckable(True);self.interval.toggled.connect(self.toggle_interval);right.addWidget(self.interval)
        self.export=QPushButton("Merge and Save...");self.export.clicked.connect(self.save);right.addWidget(self.export)
        close=QPushButton("Close");close.clicked.connect(self.reject);right.addWidget(close)
        for seq,fn in (("Ctrl+Z",self.undo_selection),("Ctrl+Shift+Z",self.redo_selection)):
            shortcut=QShortcut(QKeySequence(seq),self);shortcut.activated.connect(fn)
        self.replan();self.fit();self.base.setChecked(True)
    def checked(self):
        return [i for i in range(len(self.entries)) if self.table.item(i,0).checkState()==Qt.CheckState.Checked]
    def changed(self,item):
        if item.column()==0:self.set_selection(self.checked())
    def set_selection(self,ids,record=True):
        ids=sorted(set(ids))
        if ids!=self.selection and record:
            self.undo=(self.undo+[self.selection])[-20:];self.redo=[]
        self.selection=ids;self.table.blockSignals(True)
        for i in range(len(self.entries)):self.table.item(i,0).setCheckState(Qt.CheckState.Checked if i in ids else Qt.CheckState.Unchecked)
        self.table.blockSignals(False);self.replan()
    def undo_selection(self):
        if self.interval_mode and self.endpoints:self.endpoints.pop();self.paint_interval();return
        if self.undo:self.redo.append(self.selection);self.set_selection(self.undo.pop(),False)
    def redo_selection(self):
        if self.redo:self.undo.append(self.selection);self.set_selection(self.redo.pop(),False)
    def replan(self,*args):
        self.hide_preview();self.endpoints=[];self.interval_mode=False
        self.interval.blockSignals(True);self.interval.setChecked(False);self.interval.blockSignals(False)
        self.paint_interval();self.plan=None
        for i,line in self.lines.items():line.setPen(pg.mkPen("#16a34a" if i in self.selection else "#555555",width=3 if i in self.selection else 2))
        self.table.blockSignals(True)
        for i in range(len(self.entries)):self.table.item(i,1).setText("")
        self.table.blockSignals(False)
        try:
            if len(self.selection)<2:raise ValueError("Select at least two profiles.")
            for i in self.selection:
                if any(s["baked"] is not None for s in self.project._cuts.get(self.entries[i].id,{}).get("stages",[])):
                    raise ValueError("Merge uses original samples. Reopen the source before merging a filtered Cut.")
            self.plan=make_plan([self.entries[i] for i in self.selection],max_distance=self.limits[0].value(),max_seconds=self.limits[1].value(),max_angle=self.limits[2].value())
            order={e.id:j+1 for j,e in enumerate(self.plan.entries)}
            self.table.blockSignals(True)
            for i in self.selection:self.table.item(i,1).setText(str(order[self.entries[i].id]))
            self.table.blockSignals(False)
            self.status.setText(f"{self.plan.count} traces | max join {max(self.plan.gaps_m):.1f} m | "+self.plan.note)
        except Exception as exc:self.status.setText(str(exc))
        self.preview.setEnabled(self.plan is not None);self.interval.setEnabled(self.plan is not None)
        self.export.setEnabled(self.plan is not None and not self.interval_mode)
    def fit(self):self.map.autoRange(padding=.1)
    def hide_preview(self):
        for item in self.preview_items:self.map.removeItem(item)
        self.preview_items=[]
    def show_preview(self):
        if not self.plan:return
        ids=[next(i for i,e in enumerate(self.entries) if e.id==entry.id) for entry in self.plan.entries]
        for j,i in enumerate(ids):
            r=self.routes[i];self.preview_items.append(self.map.plot(*r.T,pen=pg.mkPen("#00cde8",width=4)))
            if j:
                a=self.routes[ids[j-1]][-1];b=r[0]
                self.preview_items.append(self.map.plot([a[0],b[0]],[a[1],b[1]],pen=pg.mkPen("#f58b25",width=2,style=Qt.PenStyle.DashLine)))
    def toggle_interval(self,enabled):
        self.interval_mode=enabled;self.endpoints=[];self.paint_interval()
        if not enabled:self.replan()
    def paint_interval(self):
        for item in self.interval_items:self.map.removeItem(item)
        self.interval_items=[]
        if not self.interval_mode:return
        if self.plan is None:return
        offset=0
        for e in self.plan.entries:
            i=next(i for i,v in enumerate(self.entries) if v.id==e.id);r=self.routes[i]
            for point in self.endpoints:
                if offset<=point<offset+len(r):
                    xy=r[point-offset];self.interval_items.append(self.map.plot([xy[0]],[xy[1]],pen=None,symbol="o",symbolBrush="#00e6c3",symbolSize=10))
            offset+=len(r)
        if len(self.endpoints)==2:
            for k,a,b in intervals(self.plan,self.endpoints[0],self.endpoints[1]+1):
                i=next(i for i,e in enumerate(self.entries) if e.id==self.plan.entries[k].id);r=self.routes[i][a:b]
                self.interval_items.append(self.map.plot(*r.T,pen=pg.mkPen("#00e6c3",width=5)))
        self.export.setEnabled(len(self.endpoints)==2)
        self.status.setText("Select START trace." if not self.endpoints else "Select END trace later in order." if len(self.endpoints)==1 else f"{self.endpoints[1]-self.endpoints[0]+1} selected traces.")
    def clicked(self,event):
        if event.button()!=Qt.MouseButton.LeftButton or not self.map.getViewBox().sceneBoundingRect().contains(event.scenePos()):return
        vb=self.map.getViewBox();pt=vb.mapSceneToView(event.scenePos());x,y=pt.x(),pt.y()
        pixel=max(vb.viewPixelSize());tol=10*pixel;hits=[]
        ids=range(len(self.entries)) if not self.interval_mode else ([next(i for i,e in enumerate(self.entries) if e.id==v.id) for v in self.plan.entries] if self.plan else [])
        offset=0
        for i in ids:
            r=self.routes.get(i)
            if r is None:continue
            # nearest measured segment, including repeated points; never select connectors.
            if len(r)>1:
                d=np.diff(r,axis=0);a=r[:-1];den=np.sum(d*d,axis=1);u=np.clip(np.sum((np.array([x,y])-a)*d,axis=1)/np.maximum(den,1e-30),0,1)
                dist=np.linalg.norm(a+u[:,None]*d-[x,y],axis=1);best=float(dist.min())
                if best<=tol:
                    candidates=np.flatnonzero(dist<=min(tol,best+1.5*pixel))
                    for run in np.split(candidates,np.flatnonzero(np.diff(candidates)>1)+1):
                        j=int(run[np.argmin(dist[run])]);pos=j+int(u[j]>=.5)
                        if self.interval_mode and len(self.endpoints)==1 and den[j]==0:pos=int(run[-1])+1
                        hits.append((float(dist[j]),i,offset+pos))
            elif len(r):
                dist=float(np.linalg.norm(r[0]-[x,y]))
                if dist<=tol:hits.append((dist,i,offset))
            offset+=len(r)
        if not hits:return
        best=min(h[0] for h in hits);hits=[h for h in hits if h[0]<=min(tol,best+1.5*pixel)]
        if self.interval_mode and len(self.endpoints)==1:hits=[h for h in hits if h[2]>self.endpoints[0]]
        if not hits:return
        if not self.interval_mode:hits=list({h[1]:h for h in hits}.values())
        if len(hits)>1:
            labels=[self.entries[h[1]].path.name+(f" | global trace {h[2]+1}" if self.interval_mode else "") for h in hits]
            choice,ok=QInputDialog.getItem(self,"Track crossing","Choose measured trace:",labels,0,False)
            if not ok:return
            h=hits[labels.index(choice)]
        else:h=hits[0]
        if self.interval_mode:
            self.endpoints=[h[2]] if len(self.endpoints)!=1 else self.endpoints+[h[2]];self.paint_interval()
        else:self.set_selection([i for i in self.selection if i!=h[1]] if h[1] in self.selection else self.selection+[h[1]])
    def save(self):
        if not self.plan:return
        parts=intervals(self.plan,*([self.endpoints[0],self.endpoints[1]+1] if self.interval_mode and len(self.endpoints)==2 else []))
        start,stop=(self.endpoints[0],self.endpoints[1]+1) if self.interval_mode and len(self.endpoints)==2 else (0,self.plan.count)
        yes=QMessageBox.StandardButton.Yes;no=QMessageBox.StandardButton.No
        if self.plan.spatial_only and QMessageBox.question(self,"Merge without UTC","Confirm these form one acquisition. UTC will not be synthesized.",yes|no,no)!=yes:return
        units={self.plan.entries[k].profile.amplitude_unit for k,_,_ in parts}
        if len(units)>1 and QMessageBox.question(self,"Amplitude compatibility","Confirm compatible amplitude units. Values will not be rescaled.",yes|no,no)!=yes:return
        all_txt=all(self.plan.entries[k].profile.source.stream=="bubbles:txt" for k,_,_ in parts)
        first=self.plan.entries[parts[0][0]].path
        name,_=QFileDialog.getSaveFileName(self,"Save merged recording",str(first.with_name(first.stem+"_merged"+(".txt" if all_txt else ".sgy"))),"Bubbles TXT (*.txt);;SEG-Y (*.sgy *.segy)" if all_txt else "SEG-Y (*.sgy *.segy)")
        if not name:return
        options=dict(annotations={e.id:self.project.marks(e.id) for e in self.plan.entries},start=start,stop=stop,confirm_spatial=True,confirm_units=True,budget=max(0,DEFAULT_BUDGET-retained(self.project)))
        dlg=MergeProgress(self.plan,name,options,self)
        try:
            self.destination=dlg.execute()
            if self.destination:self.accept()
        except Cancelled:self.status.setText("Merge cancelled. Original files unchanged.")
        except Exception as exc:QMessageBox.warning(self,"Merge failed",str(exc))
        finally:dlg.deleteLater()
    def done(self,result):
        self.tiles.stop();super().done(result)
