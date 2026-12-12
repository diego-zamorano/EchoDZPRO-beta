"""Data-coordinate drawing and marker interaction."""
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QColorDialog,QInputDialog,QFileDialog
from echodzpro.annotations import Mark,erase_marks
from .map_model import trace_at_cursor
import numpy as np

def native_ground(plot,p,j,point):
    from .viewer import native_value
    if plot.pair is None:
        hit=native_value(p,plot.display_geometry,*point)
    else:
        row=plot.pair.point(*point)
        hit=row[1:] if row is not None and row[0] is p else None
    if hit is None or hit[0]!=j:raise ValueError("Select a valid native SideVu bottom sample.")
    return hit[1]


class AnnotationTool:
    def __init__(self,plot,owner):
        self.plot=plot;self.owner=owner;self.mode=None;self.color="#ff3030"
        self.points=[];self.before=None;self.pending=None;self.items=[]
        self.preview=pg.PlotDataItem()
        plot.addItem(self.preview,ignoreBounds=True);self.preview.setZValue(50);self.preview.hide()
    def key(self):
        e=self.owner.session.active
        if e is None:return None
        pair=self.plot.pair
        if pair is not None:
            e=next((a for a in self.owner.session.entries if a.profile is pair.port),e)
        return e.id,pair is not None
    def marks(self):
        k=self.key()
        return () if k is None else self.owner.session.project.marks(*k)
    def choose_color(self):
        from PySide6.QtGui import QColor
        c=QColorDialog.getColor(QColor(self.color),self.owner,"Brush color")
        if c.isValid():self.color=c.name()
    def start(self,mode):
        self.clear()
        if self.plot.profile is None:return
        self.plot.picking_tool.clear();self.plot.measurement.clear()
        self.mode=mode;self.plot.setFocus();self.plot.setCursor(Qt.CursorShape.CrossCursor)
        self.owner.statusBar().showMessage({"brush":"Draw with left mouse button. Esc exits.","erase":"Drag over a stroke or marker to erase. Esc exits.","poi":"Click the profile to mark a point of interest.","waypoint":"Click a trace with valid GPS to mark a waypoint."}[mode])
    def clear(self):
        self.mode=None;self.points=[];self.before=None;self.pending=None
        self.preview.hide();self.plot.unsetCursor()
    def xy(self,event):
        vb=self.plot.getViewBox()
        p=self.plot.mapToScene(event.position().toPoint())
        if not vb.sceneBoundingRect().contains(p):return None
        v=vb.mapSceneToView(p)
        return (float(v.x()),float(v.y()))
    def press(self,event):
        if self.mode is None or event.button()!=Qt.MouseButton.LeftButton:return False
        xy=self.xy(event)
        if xy is None:return False
        self.before=self.marks();self.pending=self.before;self.points=[xy]
        if self.mode=="brush":
            self.preview.setPen(pg.mkPen(self.color,width=2.5));self.preview.setData([xy[0]],[xy[1]]);self.preview.show()
        elif self.mode=="erase":self.erase(xy)
        else:
            ref=trace_at_cursor(self.plot.display_geometry,*xy,self.plot.pair,self.plot.profile)
            if ref is None:return True
            if self.mode=="waypoint":
                p,j=ref;c=p.coordinates
                if c is None or not c.horizontal_valid[j]:
                    self.owner.statusBar().showMessage("Waypoint requires valid GPS.");self.before=None;return True
            label,ok=QInputDialog.getText(self.owner,"Point of interest" if self.mode=="poi" else "Waypoint","Name:")
            if ok:
                try:
                    mark=Mark(self.mode,self.color,(xy,),label[:128])
                    if self.mode=="waypoint":
                        from echodzpro.waypoints import write_waypoint
                        from echodzpro.rsd_crs import effective_rsd_crs
                        crs=effective_rsd_crs(p,self.owner.session.project)
                        if (not crs and p.source.stream=="bubbles:txt" and c.x_unit==c.y_unit=="deg"
                                and self.owner.track_plot.map_settings.value("txt/"+p.source.sha256,False,type=bool)):
                            crs="EPSG:4326"
                        sample=None
                        title="Save surface GPS waypoint"
                        if str(p.modality)=="SideVu":
                            choices=["Surface GPS","Estimated bottom (flat bed, local GPS course)"]
                            choice,accepted=QInputDialog.getItem(self.owner,"SideVu waypoint","Location",choices,0,False)
                            if not accepted:self.clear();return True
                            if choice==choices[1]:
                                from echodzpro.waypoints import bottom_position
                                sample=native_ground(self.plot,p,j,xy)
                                bottom_position(p,j,sample,crs)
                                mark=Mark("ground",self.color,(xy,),label[:128])
                                title="Save estimated bottom waypoint"
                        path,_=QFileDialog.getSaveFileName(self.owner,title,"","KMZ (*.kmz)")
                        if not path:self.before=None;return True
                        if not path.lower().endswith(".kmz"):path+=".kmz"
                        write_waypoint(path,label,p,j,crs,ground_sample=sample)
                    self.owner.commit_marks(self.key(),self.before,self.before+(mark,),"Add "+("POI" if self.mode=="poi" else "waypoint"))
                except (ValueError,OSError,RuntimeError) as e:self.owner.statusBar().showMessage(str(e))
            self.before=None;self.pending=None;self.points=[]
        return True
    def erase(self,xy):
        vb=self.plot.getViewBox()
        dx,dy=vb.viewPixelSize()
        self.pending=erase_marks(self.pending,*xy,max(abs(dx)*9,1e-12),max(abs(dy)*9,1e-12))
        self.refresh(self.pending)
    def move(self,event):
        if self.mode not in ("brush","erase") or self.before is None or not event.buttons()&Qt.MouseButton.LeftButton:return False
        xy=self.xy(event)
        if xy is not None:
            if self.mode=="brush" and len(self.points)<4096 and xy!=self.points[-1]:
                self.points.append(xy);self.preview.setData(*zip(*self.points))
            elif self.mode=="erase":self.erase(xy)
        return True
    def release(self,event):
        if self.mode not in ("brush","erase") or self.before is None or event.button()!=Qt.MouseButton.LeftButton:return False
        try:
            if self.mode=="brush":
                xy=self.xy(event)
                if xy is not None and len(self.points)<4096 and xy!=self.points[-1]:self.points.append(xy)
                after=self.before+(Mark("brush",self.color,tuple(self.points)),)
            else:after=self.pending
            self.owner.commit_marks(self.key(),self.before,after,"Draw brush stroke" if self.mode=="brush" else "Erase annotation")
        except ValueError as e:self.owner.statusBar().showMessage(str(e))
        finally:
            self.before=None;self.pending=None;self.points=[];self.preview.hide();self.refresh()
        return True
    def refresh(self,marks=None):
        for item in self.items:self.plot.removeItem(item)
        self.items=[]
        for m in self.marks() if marks is None else marks:
            x,y=zip(*m.points)
            if m.kind=="brush":
                item=pg.PlotDataItem(x,y,pen=pg.mkPen(m.color,width=2.5),symbol="o" if len(x)==1 else None,symbolBrush=m.color,symbolSize=4)
                self.items.append(item)
            else:
                item=pg.InfiniteLine(pos=y[0] if self.plot.display_geometry.side else x[0],angle=0 if self.plot.display_geometry.side else 90,pen=pg.mkPen(m.color,width=1.5,style=Qt.PenStyle.DashLine))
                self.items.append(item)
                text=pg.TextItem(m.label or m.kind.upper(),color=m.color,anchor=(0,1));text.setPos(x[0],y[0]);self.items.append(text)
        for item in self.items:self.plot.addItem(item,ignoreBounds=True);item.setZValue(45)
