"""Shared small/large native-coordinate map with viewport navigation."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt,QRectF,QSignalBlocker,QSettings,QTimer
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QMenu,QMessageBox,QToolButton,QHBoxLayout,QToolTip
from .basemap import BASEMAP_NAMES, BASEMAP_CREDITS
from .qt_tiles import TileLayer
from .map_model import TRACK_TYPES,TRACK_SECONDARY,track_type,native_txt,project_tracks,visible_window,viewport_box,nearest_track,center_range,track_point,union_boxes,follow_bounds
from .icons import tool_icon

class MapAxis(pg.AxisItem):
    def tickStrings(self, values, scale, spacing):
        digits = int(np.clip(np.ceil(-np.log10(abs(spacing * scale))), 0, 10)) if spacing and scale else 0
        return [f"{value * scale:.{digits}f}" for value in values]

    def drawPicture(self, p, axisSpec, tickSpecs, textSpecs):
        kept = []
        for spec in textSpecs:
            rect = spec[0]
            if any(rect.adjusted(-3, 0, 3, 0).intersects(item[0]) for item in kept):
                continue
            kept.append(spec)
        super().drawPicture(p, axisSpec, tickSpecs, kept)


class VerticalMapAxis(MapAxis):
    """Rotate the numeric tick labels, not only the axis title."""
    def boundingRect(self):
        rect=super().boundingRect()
        # Base AxisItem rejects horizontal label rectangles that would not
        # fit before rotation. Widen only while calculating drawing specs.
        return rect.adjusted(-160,0,0,0) if getattr(self,"_generating_rotated",False) else rect

    def generateDrawSpecs(self,p):
        self._generating_rotated=True
        try:return super().generateDrawSpecs(p)
        finally:self._generating_rotated=False

    def drawPicture(self,p,axisSpec,tickSpecs,textSpecs):
        super().drawPicture(p,axisSpec,tickSpecs,[])
        used=[]
        for rect,flags,label in textSpecs:
            cy=rect.center().y()
            a,b=cy-rect.width()/2,cy+rect.width()/2
            if any(a<hi+3 and b>lo-3 for lo,hi in used):continue
            used.append((a,b))
            p.save()
            p.translate(rect.right()-6,rect.center().y())
            p.rotate(-90)
            p.drawText(QRectF(-rect.width()/2,-rect.height()/2,rect.width(),rect.height()),int(flags),label)
            p.restore()

class WaypointLabel(pg.TextItem):
    def updateTextPos(self):
        super().updateTextPos()
        self.textItem.moveBy(8, 0)


class TrackMap(pg.PlotWidget):
    def __init__(self,window):
        super().__init__(background="w",axisItems={"left":VerticalMapAxis(orientation="left"),
                                                  "bottom":MapAxis(orientation="bottom")})
        self.owner=window
        self.active_track=None
        self._tracks=()
        self._track_cache={}
        self.map_settings = QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                                      "EchoDZPRO", "Map")
        self.txt_button = None
        self._signature=None
        self.rectangle=None
        self.cross=None
        self.follow=True
        self.follow_button=None
        self.credit_button=None
        self.legend=None
        self._profile_tracks={}
        self._last_box=None
        self._last_hover=None
        self._drag = None
        self._hover_position = None
        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.setInterval(500)
        self._hover_timer.timeout.connect(self._show_track_tooltip)
        self.viewport().setMouseTracking(True)
        self._mark_items=[]
        self.basemap=True
        self.provider="satellite"
        self.attribution=None
        self.setMenuEnabled(False)
        self.getViewBox().setMenuEnabled(False)
        self.getAxis("left").setStyle(tickTextWidth=15,tickTextOffset=1,autoExpandTextSpace=False)
        self.getAxis("bottom").setStyle(tickTextOffset=1)
        self.viewport().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.viewport().customContextMenuRequested.connect(lambda point:self._provider_menu(self.viewport().mapToGlobal(point)))
        self.tiles=TileLayer(self)
        self.projected=False
        self.scene().sigMouseClicked.connect(self._clicked)
        self.owner.plot.trace_hovered.connect(self.update_cursor)

    def set_basemap(self,enabled):
        self.set_provider(self.provider if enabled and self.provider!="none" else ("satellite" if enabled else "none"))

    def set_provider(self,provider):
        if provider not in BASEMAP_NAMES: raise ValueError("Unknown map provider")
        self.provider=provider
        self.basemap=provider!="none"
        self._signature=None
        self.refresh_tracks()
        self.update_attribution()

    def add_controls(self,layout):
        row=QHBoxLayout()
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(3)
        self.follow_button=QToolButton()
        self.follow_button.setObjectName("mapFollowButton")
        self.follow_button.setIcon(tool_icon("map_follow"))
        self.follow_button.setCheckable(True)
        self.follow_button.setChecked(self.follow)
        self.follow_button.setToolTip("Auto-center and zoom map to the visible acoustic interval")
        self.follow_button.toggled.connect(self.set_follow)
        row.addWidget(self.follow_button)
        if self is self.owner.track_plot:
            self.expand_button=QToolButton()
            self.expand_button.setObjectName("expandLocationMap")
            self.expand_button.setIcon(tool_icon("map_expand"))
            self.expand_button.setToolTip("Open large location map")
            self.expand_button.clicked.connect(self.owner.open_large_map)
            row.addWidget(self.expand_button)
        self.txt_button = QToolButton()
        self.txt_button.setObjectName("txtMapDatum")
        self.txt_button.setCheckable(True)
        self.txt_button.setToolTip("Use WGS 84 longitude/latitude for this TXT on both maps only. "
                                   "Remembered on this computer. Online maps request visible tiles.")
        self.txt_button.hide()
        self.txt_button.clicked.connect(self.set_txt_wgs84)
        row.addWidget(self.txt_button)
        self.retry_map = QToolButton()
        self.retry_map.setText("Retry map")
        self.retry_map.setToolTip("Some tiles could not be loaded. Check your connection or right-click to change provider.")
        self.retry_map.hide()
        self.retry_map.clicked.connect(self.tiles.retry)
        self.tiles.unavailable.connect(self.retry_map.setVisible)
        row.addWidget(self.retry_map)
        row.addStretch(1)
        self.credit_button=QToolButton()
        self.credit_button.setObjectName("mapCreditsButton")
        self.credit_button.setText("ⓘ Esri")
        self.credit_button.setToolTip("Map credits — click to view full attribution")
        self.credit_button.clicked.connect(self.show_credits)
        row.addWidget(self.credit_button)
        layout.addLayout(row)
        self.legend=QLabel()
        self.legend.setObjectName("trackTypeLegend")
        self.legend.setWordWrap(True)
        self.legend.setStyleSheet("font-size: 10px;")
        layout.addWidget(self.legend)
        self.update_attribution()

    def source_reference(self,p):
        from .coordinate_settings import reference
        return reference(p,self.owner.session.project,self.map_settings)

    def set_txt_wgs84(self, enabled):
        from .coordinate_settings import key
        entry = self.owner.session.active
        if not entry or entry.profile.source.stream != "bubbles:txt":
            return
        for e in self.owner.session.entries:
            if native_txt(e.profile):
                self.map_settings.remove(key(e.profile))
                self.map_settings.setValue("txt/" + e.profile.source.sha256, bool(enabled))
        self.map_settings.sync()
        self.owner.refresh()
        for view in dict.fromkeys((self, self.owner.track_plot)):
            view.refresh_tracks()

    def set_follow(self,enabled):
        self.follow=bool(enabled)
        if self.follow_button is not None:
            with QSignalBlocker(self.follow_button):
                self.follow_button.setChecked(self.follow)
        if self.follow:self.update_viewport(force=True)

    def show_overview(self):
        self.set_follow(False)
        if self._tracks:self.autoRange()

    def show_credits(self):
        if not self.basemap:return
        dlg=QMessageBox(self)
        dlg.setWindowTitle("Map credits")
        dlg.setTextFormat(Qt.TextFormat.RichText)
        prefix='<a href="https://www.esri.com/">Powered by Esri</a><br>' if self.provider=="satellite" else ""
        dlg.setText(prefix+BASEMAP_CREDITS[self.provider])
        dlg.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        try:
            dlg.exec()
        finally:
            dlg.deleteLater()

    def update_attribution(self):
        if self.attribution is not None:
            self.attribution.setText(BASEMAP_CREDITS[self.provider] if self.provider=="street" else "")
            self.attribution.setVisible(self.active_track is not None and self.projected and self.basemap and self.provider=="street")
        if self.credit_button is not None:
            self.credit_button.setVisible(self.active_track is not None and self.projected and self.basemap and self.provider=="satellite")

    def contextMenuEvent(self,event):
        self._provider_menu(event.globalPos())
        event.accept()

    def _provider_menu(self,position):
        menu=QMenu(self)
        for key,label in BASEMAP_NAMES.items():
            a=menu.addAction(label)
            a.setCheckable(True);a.setChecked(key==self.provider)
            a.triggered.connect(lambda checked=False,k=key:self.set_provider(k))
        menu.addSeparator()
        follow=menu.addAction("Auto-center and zoom")
        follow.setCheckable(True);follow.setChecked(self.follow)
        follow.toggled.connect(self.set_follow)
        menu.addAction("Show all compatible profiles",self.show_overview)
        if self.basemap:menu.addAction("Map credits...",self.show_credits)
        try:
            menu.exec(position)
        finally:
            menu.deleteLater()


    def stop_tiles(self):
        self.tiles.stop()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"tiles"):
            if self.follow:self.update_viewport(force=True)
            self.tiles.schedule()

    def showEvent(self,event):
        super().showEvent(event)
        if hasattr(self,"tiles"):
            if self.follow:self.update_viewport(force=True)
            self.tiles.schedule()

    def refresh_tracks(self):
        session=self.owner.session
        active=session.active
        pair=self.owner.plot.pair
        references = {e.profile:self.source_reference(e.profile) for e in session.entries}
        confirmed = frozenset(p.source.sha256 for p,code in references.items() if code=="EPSG:4326")
        if self.txt_button is not None:
            p = active.profile if active else None
            show = bool(p and native_txt(p))
            self.txt_button.setVisible(show)
            if show:
                group = [e for e in session.entries if native_txt(e.profile)]
                checked = all(e.profile.source.sha256 in confirmed for e in group)
                self.txt_button.setChecked(checked)
                text = "WGS 84" if checked else "Use WGS 84 map"
                if len(group)>1:
                    text = f"WGS 84 ({len(group)} TXT)"
                self.txt_button.setText(text)
                self.txt_button.setToolTip(
                    f"Use WGS 84 on both maps for all {len(group)} open TXT file(s) without a declared CRS. "
                    "Only enable if their datum is WGS 84. Remembered by file on this computer. "
                    "Online maps request visible tiles.")
        signature=(tuple(e.profile for e in session.entries),active.id if active else None,session.project.rsd_crs if session.project else None,self.provider,self.basemap,pair,tuple(references.values()))
        if signature==self._signature:
            self.update_viewport()
            self.refresh_marks()
            return
        self._signature=signature
        self._drag = None
        self.viewport().unsetCursor()
        self.tiles.stop()
        self.rectangle=None
        self.cross=None
        self.clear()
        self._mark_items=[]
        self.active_track=None
        self._profile_tracks={}
        self._last_box=None
        self._last_hover=None
        self._tracks,self.projected=project_tracks(session.entries,active,session.project,self._track_cache,references=references)
        self._txt_extent = None
        self.getViewBox().setAspectLocked(self.projected)
        p=self.owner.plot
        profiles=p.pair.profiles if p.pair is not None else (p.profile,)
        entries={e.id:e for e in session.entries}
        for id,t in sorted(self._tracks,key=lambda item:any(entries[item[0]].profile is q for q in profiles)):
            profile=entries[id].profile
            self._profile_tracks[profile.source]=t
            selected=any(profile is q for q in profiles)
            kind=track_type(profile)
            color=(TRACK_TYPES if selected else TRACK_SECONDARY)[kind]
            if selected:
                self.plot(t.x,t.y,pen=pg.mkPen("#111827",width=5),connect="finite")
            self.plot(t.x,t.y,pen=pg.mkPen(color,width=3.5 if selected else 3),connect="finite")
            if id==active.id or (selected and self.active_track is None):
                self.active_track=t
            if selected:
                ids=np.flatnonzero(np.isfinite(t.x)&np.isfinite(t.y))
                if len(ids):
                    for j,c in ((ids[0],"#16a34a"),(ids[-1],"#dc2626")):
                        self.plot([t.x[j]],[t.y[j]],pen=None,symbol="o",symbolBrush=c,symbolSize=7)
        represented={entries[id].profile.source.sha256 for id,_ in self._tracks}
        if len(represented)>1:
            self._txt_extent = union_boxes(viewport_box(t,(0,len(t.x))) for _,t in self._tracks)
        if self.legend is not None:
            kinds={track_type(entries[id].profile) for id,_ in self._tracks}
            missing={e.path.name for e in session.entries if e.profile.source.sha256 not in represented}
            labels=" &nbsp; ".join(f'<span style="color:{color}">●</span> {kind}'
                for kind,color in TRACK_TYPES.items() if kind in kinds)
            if missing: labels+=f'<br><span style="color:#9a3412">{len(missing)} file(s) without compatible map coordinates</span>'
            self.legend.setText(labels)
            self.legend.setToolTip("Tracks without compatible coordinates: " + ", ".join(sorted(missing)) if missing else "Track colors by acquisition type")
        self.rectangle=pg.PlotDataItem(pen=pg.mkPen("#ef4444",width=2))
        self.rectangle.setZValue(10)
        self.addItem(self.rectangle,ignoreBounds=True)
        self.cross=pg.ScatterPlotItem(symbol="+",size=18,pen=pg.mkPen("#000000",width=1.5),brush=pg.mkBrush("#00ffff"))
        self.cross.setZValue(20)
        self.addItem(self.cross,ignoreBounds=True)
        # Keep numeric ticks; CRS and unit information remains discoverable.
        self.setLabel("bottom","")
        self.setLabel("left","")
        self.getAxis("bottom").showLabel(False)
        self.getAxis("left").showLabel(False)
        if self.active_track is not None:
            t=self.active_track
            self.setToolTip("")
            self.autoRange()
        else:self.setToolTip("No valid native coordinates")
        self.update_viewport(force=True)
        if self.active_track is not None and self.projected and self.basemap:self.tiles.start(self.provider)
        self.update_attribution()
        self.refresh_marks()

    def refresh_marks(self):
        for item in self._mark_items:self.removeItem(item)
        self._mark_items=[]
        plot=self.owner.plot
        tool=plot.annotation_tool
        if tool is None or plot.profile is None:return
        from .waypoint_context import waypoints, locate
        marks=waypoints(self.owner)
        active_key=tool.key()
        active_colors=[pg.mkColor(mark.color) for entry,paired,mark in marks
                       if (entry.id,paired)==active_key]
        candidates=('#1687ef','#f59e0b','#b447df','#26bb8a')
        def distinction(color):
            c=pg.mkColor(color)
            return min(((c.red()-v.red())**2+(c.green()-v.green())**2+(c.blue()-v.blue())**2
                        for v in active_colors),default=1)
        secondary=max(candidates,key=distinction)
        for entry,paired,mark in marks:
            try:p,j,sample=locate(self.owner,entry,paired,mark)
            except (ValueError,RuntimeError,IndexError):continue
            xy=track_point(self._profile_tracks.get(p.source),j)
            if mark.kind=="ground":
                from echodzpro.waypoints import bottom_position
                from pyproj import Transformer
                if not self.projected:continue
                try:
                    lon,lat=bottom_position(p,j,sample,self.source_reference(p))
                    xy=Transformer.from_crs(4326,3857,always_xy=True).transform(lon,lat,errcheck=True)
                except (ValueError,RuntimeError,IndexError):continue
            if xy is None:continue
            selected=(entry.id,paired)==active_key
            item = pg.ScatterPlotItem([xy[0]], [xy[1]], symbol="o", size=11,
                                      brush=mark.color if selected else secondary, pen=pg.mkPen("k", width=1.5))
            self.addItem(item, ignoreBounds=True)
            item.setZValue(18)
            self._mark_items.append(item)
            if mark.label:
                label = WaypointLabel(mark.label, color="#ffffff", fill=pg.mkBrush("#283440"),
                                      anchor=(0, .5))
                label.setPos(*xy)
                self.addItem(label, ignoreBounds=True)
                label.setZValue(19)
                self._mark_items.append(label)

    def update_cursor(self,reference):
        if self.cross is None:return
        point=None
        if reference is not None:
            profile,j=reference
            p=self.owner.plot
            if profile is p.profile or (p.pair is not None and any(profile is q for q in p.pair.profiles)):
                point=track_point(self._profile_tracks.get(profile.source),j)
        if point==self._last_hover:return
        self._last_hover=point
        if point is None:self.cross.setData([],[])
        else:self.cross.setData([point[0]],[point[1]])

    def update_viewport(self,*args,force=False):
        if self.rectangle is None:return
        p=self.owner.plot
        window=visible_window(p.display_geometry,p.getViewBox().viewRange())
        if p.pair is not None:
            b=union_boxes(viewport_box(self._profile_tracks.get(q.source),p.pair.native_window(q,window)) for q in p.pair.profiles)
        else:b=viewport_box(self._profile_tracks.get(p.profile.source) if p.profile is not None else None,window)
        if b is None:
            self.rectangle.setData([],[])
            self._last_box=None
            return
        if b==self._last_box and not force:return
        self._last_box=b
        x0,x1,y0,y1=b
        self.rectangle.setData([x0,x1,x1,x0,x0],[y0,y0,y1,y1,y0])
        if self.follow and self._drag is None:
            along=p.display_geometry.y if p.display_geometry.side else p.display_geometry.x
            overview = (self._txt_extent is not None and window == (0,along.count))
            bounds=follow_bounds(self._txt_extent if overview else b,
                                 factor=1.12 if overview else 2.5,
                                 minimum=8. if self.projected else 0.)
            self.getViewBox().setRange(xRange=bounds[0],yRange=bounds[1],padding=0,disableAutoRange=True)

    def _inside_window(self, position):
        if self._last_box is None or self.owner.plot.display_geometry is None:
            return False
        vb = self.getViewBox()
        loc = self.mapToScene(position)
        if not vb.sceneBoundingRect().contains(loc):
            return False
        point = vb.mapSceneToView(loc)
        sx, sy = map(abs, vb.viewPixelSize())
        x0, x1, y0, y1 = self._last_box
        return (x0-5*sx <= point.x() <= x1+5*sx and
                y0-5*sy <= point.y() <= y1+5*sy)

    def mousePressEvent(self, event):
        pos = event.position().toPoint()
        if event.button() == Qt.MouseButton.LeftButton and self._inside_window(pos):
            p = self.owner.plot
            g = p.display_geometry
            ranges = tuple(map(tuple, p.getViewBox().viewRange()))
            axis = g.y if g.side else g.x
            center = float(axis.position(np.mean(ranges[int(g.side)])))
            candidates = []
            for side, profile in enumerate(p.pair.profiles if p.pair else (p.profile,)):
                track = self._profile_tracks.get(profile.source)
                if track is None:continue
                idx = np.flatnonzero(np.isfinite(track.x) & np.isfinite(track.y))
                rows = np.asarray(track.positions[idx], dtype=int)
                if p.pair:
                    lookup = np.empty(profile.shape[1], dtype=int)
                    native = p.pair.rows[:,side]
                    valid = native >= 0
                    lookup[native[valid]] = np.flatnonzero(valid)
                    rows = lookup[rows]
                if len(idx):
                    candidates.append((track.x[idx], track.y[idx], rows))
            if candidates:
                x, y, rows = [np.concatenate(v) for v in zip(*candidates)]
                anchor = np.argmin(np.abs(rows-center))
                sx, sy = map(abs, self.getViewBox().viewPixelSize())
                self._drag = dict(start=pos, ranges=ranges, geometry=g, rows=rows,
                                  dx=(x-x[anchor])/sx, dy=(y[anchor]-y)/sy,
                                  anchor=rows[anchor], center=center, last=center, moved=False)
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                event.accept()
                return
        super().mousePressEvent(event)

    def _drag_to(self, pos):
        state = self._drag
        delta = pos - state["start"]
        if not state["moved"] and delta.manhattanLength() < 4:return
        state["moved"] = True
        # Distances are in screen pixels. Repeated GPS fixes should not jump
        # to the first record when the current row is equally close.
        d = (state["dx"]-delta.x())**2 + (state["dy"]-delta.y())**2
        rows = state["rows"][d <= d.min()+1e-8]
        options = rows-state["anchor"]+state["center"]
        target = options[np.argmin(abs(options-state["last"]))]
        g = state["geometry"]
        target = np.clip(target, 0, (g.y if g.side else g.x).count-1)
        if target == state["last"]:return
        state["last"] = target
        self.owner.plot._set_range(center_range(g, state["ranges"], target))

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        if self._drag is not None:
            self._hover_timer.stop()
            QToolTip.hideText()
            self._drag_to(pos)
            event.accept()
            return
        super().mouseMoveEvent(event)
        self._hover_position = pos
        QToolTip.hideText()
        self._hover_timer.start()
        hit = self._track_at(self.mapToScene(pos))
        active = self.owner.session.active
        if hit is not None and active is not None and hit[0] != active.id:
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        elif self._inside_window(pos):
            self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
        elif self.viewport().cursor().shape() in (Qt.CursorShape.OpenHandCursor, Qt.CursorShape.PointingHandCursor):
            self.viewport().unsetCursor()

    def _track_at(self, scene):
        active = self.owner.session.active
        box = self.getViewBox()
        if active is None or not box.sceneBoundingRect().contains(scene):
            return None
        point = box.mapSceneToView(scene)
        return nearest_track(self._tracks, active.id, point.x(), point.y(),
                             units_per_pixel=tuple(map(abs, box.viewPixelSize())))

    def _show_track_tooltip(self):
        pos = self._hover_position
        active = self.owner.session.active
        if pos is None or active is None:
            return
        scene = self.mapToScene(pos)
        box = self.getViewBox()
        if not box.sceneBoundingRect().contains(scene):
            return
        point = box.mapSceneToView(scene)
        hit = nearest_track(self._tracks, active.id, point.x(), point.y(),
                            units_per_pixel=tuple(map(abs, box.viewPixelSize())))
        if hit is None or hit[0] == active.id:
            return
        entry = next((e for e in self.owner.session.entries if e.id == hit[0]), None)
        if entry is not None:
            QToolTip.showText(self.viewport().mapToGlobal(pos), entry.path.name, self.viewport())

    def leaveEvent(self, event):
        self._hover_timer.stop()
        self._hover_position = None
        QToolTip.hideText()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._drag is not None and event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            self._drag_to(pos)
            moved = self._drag["moved"]
            self._drag = None
            self.viewport().unsetCursor()
            if moved:
                self.update_viewport(force=True)
            else:
                self._navigate_click(self.mapToScene(pos))
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _clicked(self,event):
        if event.button()!=Qt.MouseButton.LeftButton or not self.getViewBox().sceneBoundingRect().contains(event.scenePos()):return
        self._navigate_click(event.scenePos())

    def _navigate_click(self, scene_pos):
        active=self.owner.session.active
        if active is None:return
        hit=self._track_at(scene_pos)
        if hit is None:return
        id,j=hit
        if id!=active.id:
            entry = next((e for e in self.owner.session.entries if e.id == id), None)
            if entry is None:
                return
            answer = QMessageBox.question(self, "Change profile?",
                f"Switch to profile {entry.path.name}?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if answer != QMessageBox.StandardButton.Yes:
                return
            self.owner.session.select(id)
            self.owner.refresh()
            self.refresh_tracks()
        p=self.owner.plot
        if j is not None and p.display_geometry is not None:
            if p.pair is not None:j=p.pair.row_for(p.profile,j)
            if j is not None:p._set_range(center_range(p.display_geometry,p.getViewBox().viewRange(),j))

class LargeMap(QDialog):
    def __init__(self,window):
        super().__init__(window)
        self.setWindowFlag(Qt.WindowType.Tool, True)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setWindowTitle("Location map")
        self.resize(680,500)
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel("Green: start; red: end / viewport. Click a track to select/navigate."))
        self.map=TrackMap(window)
        self.map.map_settings=window.track_plot.map_settings
        self.map.follow=False
        layout.addWidget(self.map,1)
        self.map.add_controls(layout)
        attribution=QLabel("")
        attribution.setOpenExternalLinks(True)
        attribution.setWordWrap(True)
        layout.addWidget(attribution)
        self.map.attribution=attribution
        self.map.set_provider(window.track_plot.provider)
        window.plot.getViewBox().sigRangeChanged.connect(self.map.update_viewport)

    def done(self,result):
        self.map.stop_tiles()
        try:self.map.owner.plot.trace_hovered.disconnect(self.map.update_cursor)
        except (RuntimeError,TypeError):pass
        try:self.map.owner.plot.getViewBox().sigRangeChanged.disconnect(self.map.update_viewport)
        except (RuntimeError,TypeError):pass
        super().done(result)
