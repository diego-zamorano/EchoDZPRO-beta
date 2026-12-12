"""Non-modal native picking; Qt only adapts the scientific model."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt,QThread,Signal
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QProgressBar,QPushButton
from echodzpro.picking.rsd import detect_bottom,Detection
from echodzpro.picking.unified import native_pick,manual_segment,smart_anchors,display_factor,SeismicDetection
from echodzpro.picking.catalog import Provenance
from echodzpro.readers.io import CancellationToken
from .viewer import native_value

class BottomWorker(QThread):
    progress=Signal(int)
    def __init__(self,profile,config,parent):
        super().__init__(parent)
        self.profile=profile; self.config=config; self.token=CancellationToken()
        self.result=None; self.error=None
    def run(self):
        try:
            self.result=detect_bottom(self.profile,config=self.config,token=self.token,
                progress=lambda d,t:self.progress.emit(int(100*d/max(1,t))))
        except Exception as e: self.error=e

class BottomDialog(QDialog):
    def __init__(self,profile,config,parent):
        super().__init__(parent)
        self.setWindowTitle("Automatic bottom detection")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        layout=QVBoxLayout(self)
        self.label=QLabel("Searching native echoes...")
        self.bar=QProgressBar(); self.bar.setRange(0,100)
        self.cancel=QPushButton("Cancel")
        for w in (self.label,self.bar,self.cancel):layout.addWidget(w)
        self.worker=BottomWorker(profile,config,self)
        self.worker.progress.connect(self.bar.setValue)
        self.worker.finished.connect(self.accept)
        self.cancel.clicked.connect(self.reject)
    def reject(self):
        self.worker.token.cancel()
        self.cancel.setEnabled(False); self.label.setText("Cancelling...")
    def execute(self):
        self.worker.start()
        self.exec()
        self.worker.wait()
        self.worker.token.check()
        if self.worker.error is not None: raise self.worker.error
        return self.worker.result

class PickingTool:
    def __init__(self,plot):
        self.plot=plot; self.mode=None; self.context=None; self.anchors=[]; self.pending=None
        self.anchor_history = {"undo": [], "redo": []}
        self.history_changed = None
        self.config=Detection(); self.seismic_config=SeismicDetection()
        self.read_context=None; self.commit=None; self.notice=None
        self.curves={}
        self.dots={}
        self.preview=pg.PlotDataItem(pen=pg.mkPen("#ffed66",width=2,style=Qt.PenStyle.DashLine),connect="finite")
        self.markers=pg.PlotDataItem(pen=None,symbol="o",symbolSize=8,symbolBrush="#ffed66")
        for item in (self.preview,self.markers):
            plot.addItem(item,ignoreBounds=True); item.setZValue(40); item.hide()
        plot.scene().sigMouseClicked.connect(self.click)

    def say(self,text):
        if self.notice: self.notice(text)

    def clear(self):
        was=self.mode is not None
        self.mode=None; self.context=None; self.anchors=[]; self.pending=None
        self.preview.hide(); self.markers.hide()
        for stack in self.anchor_history.values():
            stack.clear()
        if was:
            self.plot.unsetCursor()
            if self.history_changed:
                self.history_changed()

    def refresh(self,catalog):
        current=self.read_context() if self.read_context else None
        if self.context is not None and current!=self.context: self.clear()
        g=self.plot.display_geometry
        active=set()
        if catalog is not None and display_factor(catalog.profile,g) is not None:
            p=catalog.profile
            x=g.x.origin+g.x.step*np.arange(p.shape[1])
            factor=display_factor(p,g)
            for h in catalog.horizons:
                if not h.visible: continue
                active.add(h.id)
                if h.id not in self.curves:
                    curve=pg.PlotDataItem(connect="finite")
                    self.plot.addItem(curve,ignoreBounds=True); curve.setZValue(20)
                    self.curves[h.id]=curve
                    dots=pg.ScatterPlotItem()
                    self.plot.addItem(dots,ignoreBounds=True);dots.setZValue(21)
                    self.dots[h.id]=dots
                y=np.full(p.shape[1],np.nan)
                for key,pick in h.picks.items():
                    j=p.position_of(key)
                    if j is not None:y[j]=pick.value/factor
                curve=self.curves[h.id]
                curve.setPen(pg.mkPen(h.color,width=1.7))
                finite=np.isfinite(x)&np.isfinite(y)
                # Keep NaN gaps for lines; never hand NaN locations to ScatterPlotItem.
                curve.setData(x,y,connect="finite",symbol=None)
                dots=self.dots[h.id]
                dots.setData(x=x[finite],y=y[finite],symbol="o",size=3,brush=h.color,pen=None)
                dots.setVisible(bool(finite.any()))
        for k in set(self.curves)-active:
            self.plot.removeItem(self.curves.pop(k))
            self.plot.removeItem(self.dots.pop(k))

    def start(self,mode):
        if self.plot.annotation_tool:self.plot.annotation_tool.clear()
        self.clear()
        context=self.read_context() if self.read_context else None
        if context is None:return
        self.plot.measurement.clear()
        self.context=context; self.mode=mode
        self.plot.setFocus(); self.plot.setCursor(Qt.CursorShape.CrossCursor)
        self.say({"manual":"Click anchors; Enter commits a smooth segment; Esc cancels.",
                  "gap":"Click a trace to erase its pick. Esc exits.",
                  "smart":"Select two or more anchors on the same reflector; Enter commits; Esc cancels."}[mode])

    def click(self,event):
        if self.mode is None or event.button()!=Qt.MouseButton.LeftButton:return
        vb=self.plot.getViewBox()
        if not vb.sceneBoundingRect().contains(event.scenePos()):return
        v=vb.mapSceneToView(event.scenePos()); event.accept()
        self.select(v.x(),v.y())

    def _xy(self,updates):
        p,g=self.plot.profile,self.plot.display_geometry
        factor=display_factor(p,g)
        return ([g.x.origin+g.x.step*p.position_of(k) for k,_ in updates],
                [np.nan if v is None else v.value/factor for _,v in updates])

    def select(self,x,y):
        if self.mode is None:return
        if self.read_context()!=self.context:
            self.clear(); self.say("Picking context changed.");return
        p,g=self.plot.profile,self.plot.display_geometry
        try:
            if self.mode=="gap":
                j=int(np.floor((x-g.x.origin)/g.x.step+.5))
                if not 0<=j<p.shape[1]:raise ValueError("Select a trace inside the profile.")
                self._commit(((p.key_at(j),None),),"Erase pick",repeat=True)
                return
            v=native_value(p,g,x,y)
            if v is None:raise ValueError("Select a valid native sample.")
            j,i=v[:2]
            # New click on the same ping replaces its previous anchor.
            updated = sorted([a for a in self.anchors if a[0]!=j]+[(j,i)])
            if updated == self.anchors:
                return
            self._remember("undo")
            self.anchor_history["redo"].clear()
            self.anchors = updated
            self._redraw_anchors()
        except (ValueError,TypeError,IndexError,RuntimeError) as e:
            self.say(str(e))

    def _remember(self, op):
        stack = self.anchor_history[op]
        stack.append(tuple(self.anchors))
        del stack[:-100]

    def anchor_step(self, op):
        if self.mode not in ("manual", "smart") or not any(self.anchor_history.values()):
            return False
        if self.read_context() != self.context:
            self.clear()
            return True
        if self.anchor_history[op]:
            self._remember("redo" if op == "undo" else "undo")
            self.anchors = list(self.anchor_history[op].pop())
            self._redraw_anchors()
        return True

    def _redraw_anchors(self):
        if self.history_changed:
            self.history_changed()
        p = self.plot.profile
        if not self.anchors:
            self.pending = None
            self.preview.hide()
            self.markers.hide()
            self.say("No anchors. Click to start or redo to restore.")
            return
        try:
            self.pending=None;self.preview.hide()
            points=tuple(native_pick(p,*a) for a in self.anchors)
            self.markers.setData(*self._xy(points));self.markers.show()
            if self.mode=="manual":
                self.pending=manual_segment(p,self.anchors)
            elif len(self.anchors)>=2:
                self.pending=smart_anchors(p,self.anchors,sonar_config=self.config,seismic_config=self.seismic_config)
            if self.pending is not None:
                self.preview.setData(*self._xy(self.pending));self.preview.show()
                n=sum(v is not None for _,v in self.pending)
                self.say(f"{len(self.anchors)} anchors | {n}/{len(self.pending)} supported picks. Enter applies; Esc discards.")
        except (ValueError, TypeError, IndexError, RuntimeError) as exc:
            self.say(str(exc))

    def _commit(self,updates,label,repeat=False):
        mode=self.mode; expected=self.context
        # Clear before publishing, because refresh invalidates stale context.
        self.clear()
        self.commit(updates,label,expected)
        if repeat:self.start(mode)

    def accept(self):
        if self.mode not in ("manual","smart") or self.pending is None:return False
        # Unsupported proposals never erase earlier manual interpretation.
        label="Smart picking segment" if self.mode=="smart" else "Manual picking segment"
        try:self._commit(tuple((k,v) for k,v in self.pending if v is not None),label)
        except (ValueError,TypeError,RuntimeError) as e:self.say(str(e))
        return True
