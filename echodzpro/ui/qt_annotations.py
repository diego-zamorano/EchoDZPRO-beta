"""Data-coordinate drawing and marker interaction."""
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QColorDialog, QInputDialog, QFileDialog, QMenu
from dataclasses import replace
from .icons import tool_icon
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
        self.waypoint_order=[]
        self.waypoint_color = "#ff3030"
        self.labels = []
        plot.getViewBox().sigRangeChanged.connect(self._place_labels)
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
    def _update_buttons(self):
        for key, mode in (("waypoint", "waypoint"), ("brush", "brush"), ("annotation_erase", "erase")):
            if key in self.owner.actions:
                self.owner.actions[key].setChecked(self.mode == mode)

    def waypoint_menu(self, button, position):
        menu = QMenu(button)
        menu.addAction("Change waypoint color...", self.choose_waypoint_color)
        export = menu.addAction("Export", self.export_waypoints)
        from .waypoint_context import waypoints
        export.setEnabled(bool(waypoints(self.owner)))
        menu.exec(button.mapToGlobal(position))

    def choose_waypoint_color(self):
        from PySide6.QtGui import QColor
        color = QColorDialog.getColor(QColor(self.waypoint_color), self.owner, "Waypoint color")
        if color.isValid():
            self.waypoint_color = color.name()
            marks = self.marks()
            self.owner.commit_marks(self.key(), marks, tuple(
                replace(mark, color=self.waypoint_color) if mark.kind != "brush" else mark
                for mark in marks), "Change waypoint color")

    def export_waypoints(self):
        from echodzpro.waypoints import waypoint_placemark, write_waypoints
        from .waypoint_context import waypoints, locate
        choices=("Last waypoint added in this session", "All waypoints in current file", "All waypoints in project")
        chosen,ok=QInputDialog.getItem(self.owner,"Export waypoints","Export:",choices,0,False)
        if not ok:return
        scope=dict(zip(choices,('last','file','project'))).get(chosen)
        if scope is None:return
        points = []
        skipped = 0
        selected=waypoints(self.owner,scope)
        for entry,paired,mark in selected:
            try:
                p, trace, sample = locate(self.owner,entry,paired,mark)
                points.append(waypoint_placemark(mark.label, p, trace,
                                                self.owner.track_plot.source_reference(p),
                                                ground_sample=sample,source_file=entry.path.name))
            except (OSError, RuntimeError, ValueError):
                skipped += 1
        if not points:
            message=("No last waypoint is available for this session." if scope=='last' and not skipped
                     else "No waypoint has a valid geographic reference for export.")
            self.owner.statusBar().showMessage(message,10000)
            return
        if skipped:
            from PySide6.QtWidgets import QMessageBox
            answer = QMessageBox.question(
                self.owner, "Export located waypoints?",
                f"{skipped} waypoint(s) lack a valid geographic location. Export the other {len(points)}?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        formats = {"KMZ (*.kmz)": ".kmz", "Shapefile ZIP (*.zip)": ".zip", "GPX (*.gpx)": ".gpx"}
        entry = self.owner.session.active
        entry = self.owner.session.active
        if scope=='last' and selected:entry=selected[0][0]
        name=('project_waypoints.kmz' if scope=='project' else
              entry.path.stem + ('_waypoint.kmz' if scope=='last' else '_waypoints.kmz'))
        suggested = str(entry.path.with_name(name)) if entry else name
        path, chosen = QFileDialog.getSaveFileName(
            self.owner, "Export waypoints", suggested, ";;".join(formats))
        if not path:
            return
        suffix = formats.get(chosen, ".kmz")
        from pathlib import Path
        if path == suggested and suffix != '.kmz':path = str(Path(path).with_suffix(suffix))
        elif not path.lower().endswith(suffix):path += suffix
        try:
            write_waypoints(path, points)
        except (OSError, RuntimeError, ValueError) as exc:
            self.owner.statusBar().showMessage(str(exc))

    def choose_color(self):
        from PySide6.QtGui import QColor
        c=QColorDialog.getColor(QColor(self.color),self.owner,"Brush color")
        if c.isValid():self.color=c.name()
    def start(self,mode):
        previous = self.mode
        self.clear()
        if self.plot.profile is None or previous == mode:return
        self.plot.picking_tool.clear();self.plot.measurement.clear()
        self.mode=mode;self.plot.setFocus();self.plot.setCursor(QCursor(tool_icon("annotation_erase").pixmap(24, 24), 5, 18)
                            if mode == "erase" else Qt.CursorShape.CrossCursor)
        self._update_buttons()
        self.owner.statusBar().showMessage({"brush":"Draw with left mouse button. Esc exits.","erase":"Drag over a stroke or marker to erase. Esc exits.","poi":"Click the profile to mark a point of interest.","waypoint":"Click the profile to place a waypoint. Esc exits."}[mode])
    def clear(self):
        self.mode=None;self.points=[];self.before=None;self.pending=None
        self.preview.hide();self.plot.unsetCursor()
        self._update_buttons()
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
            try:
                mark = Mark("waypoint", self.waypoint_color, (self.plot.canonical_annotation(xy),))
                self.refresh(self.before + (mark,))
                label, ok = QInputDialog.getText(self.owner, "Waypoint", "Name:")
                if ok:
                    self.owner.commit_marks(self.key(), self.before,
                                            self.before + (replace(mark, label=label[:128]),),
                                            "Add waypoint")
            except (ValueError, OSError, RuntimeError) as exc:
                self.owner.statusBar().showMessage(str(exc))
            finally:
                self.refresh()
            self.before=None;self.pending=None;self.points=[]
        return True
    def erase(self,xy):
        self.plot.measurement.erase_at(*xy)
        vb=self.plot.getViewBox()
        dx,dy=vb.viewPixelSize()
        x,y=self.plot.canonical_annotation(xy)
        left,_=self.plot.canonical_annotation((xy[0]-abs(dx)*9,xy[1]))
        right,_=self.plot.canonical_annotation((xy[0]+abs(dx)*9,xy[1]))
        self.pending=erase_marks(self.pending,x,y,max(x-left,right-x,1e-12),max(abs(dy)*9,1e-12))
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
                after=self.before+(Mark("brush",self.color,tuple(map(self.plot.canonical_annotation,self.points))),)
            else:after=self.pending
            self.owner.commit_marks(self.key(),self.before,after,"Draw brush stroke" if self.mode=="brush" else "Erase annotation")
        except ValueError as e:self.owner.statusBar().showMessage(str(e))
        finally:
            self.before=None;self.pending=None;self.points=[];self.preview.hide();self.refresh()
        return True
    def refresh(self,marks=None):
        for item in self.items:self.plot.removeItem(item)
        self.items=[]
        self.labels=[]
        for m in self.marks() if marks is None else marks:
            x,y=zip(*map(self.plot.displayed_annotation,m.points))
            if m.kind=="brush":
                item=pg.PlotDataItem(x,y,pen=pg.mkPen(m.color,width=2.5),symbol="o" if len(x)==1 else None,symbolBrush=m.color,symbolSize=4)
                self.items.append(item)
            else:
                if not np.isfinite(x[0]):continue
                item=pg.InfiniteLine(pos=y[0] if self.plot.display_geometry.side else x[0],angle=0 if self.plot.display_geometry.side else 90,pen=pg.mkPen(m.color,width=1.5,style=Qt.PenStyle.DashLine))
                self.items.append(item)
                cross = pg.ScatterPlotItem(x, y, symbol="+", size=12, pen=pg.mkPen(m.color, width=2))
                self.items.append(cross)
                if m.label:
                    text = pg.TextItem(m.label, color="#ffffff", border=pg.mkPen(m.color),
                                       fill=pg.mkBrush("#283440"), anchor=(.5, 1))
                    self.labels.append((text, x[0], y[0]))
                    self.items.append(text)
        for item in self.items:self.plot.addItem(item,ignoreBounds=True);item.setZValue(45)

        self._place_labels()

    def _place_labels(self, *_args):
        if self.plot.display_geometry is None:
            return
        box = self.plot.getViewBox()
        dx, dy = map(abs, box.viewPixelSize())
        x_range, y_range = box.viewRange()
        for label, x, y in self.labels:
            if self.plot.display_geometry.side:
                label.setAnchor((0, 1))
                label.setPos(x_range[0] + dx * 4, y)
            else:
                label.setPos(x, y_range[1] - dy * 4)
