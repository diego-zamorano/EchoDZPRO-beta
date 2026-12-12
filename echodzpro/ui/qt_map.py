"""Shared small/large native-coordinate map with viewport navigation."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt,QRectF,QSignalBlocker,QSettings
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QMenu,QMessageBox,QToolButton,QHBoxLayout
from .basemap import BASEMAP_NAMES, BASEMAP_CREDITS
from .qt_tiles import TileLayer
from .map_model import project_tracks,visible_window,viewport_box,nearest_track,center_range,track_point,union_boxes,follow_bounds
from .icons import tool_icon

class VerticalMapAxis(pg.AxisItem):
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
            p.translate(rect.right()-8,rect.center().y())
            p.rotate(-90)
            p.drawText(QRectF(-rect.width()/2,-rect.height()/2,rect.width(),rect.height()),int(flags),label)
            p.restore()

class TrackMap(pg.PlotWidget):
    def __init__(self,window):
        super().__init__(background="w",axisItems={"left":VerticalMapAxis(orientation="left")})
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
        self._profile_tracks={}
        self._last_box=None
        self._last_hover=None
        self._mark_items=[]
        self.basemap=True
        self.provider="satellite"
        self.attribution=None
        self.setMenuEnabled(False)
        self.getViewBox().setMenuEnabled(False)
        self.getAxis("left").setStyle(tickTextWidth=23,autoExpandTextSpace=False)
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
        self.update_attribution()

    def set_txt_wgs84(self, enabled):
        entry = self.owner.session.active
        if not entry or entry.profile.source.stream != "bubbles:txt":
            return
        self.map_settings.setValue("txt/" + entry.profile.source.sha256, bool(enabled))
        self.map_settings.sync()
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
        dlg.exec()

    def update_attribution(self):
        if self.attribution is not None:
            self.attribution.setText(BASEMAP_CREDITS[self.provider] if self.provider=="street" else "")
            self.attribution.setVisible(self.projected and self.basemap and self.provider=="street")
        if self.credit_button is not None:
            self.credit_button.setVisible(self.projected and self.basemap and self.provider=="satellite")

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
        menu.exec(position)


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
        confirmed = frozenset(e.profile.source.sha256 for e in session.entries
                              if e.profile.source.stream == "bubbles:txt" and
                              self.map_settings.value("txt/" + e.profile.source.sha256, False, type=bool))
        if self.txt_button is not None:
            p = active.profile if active else None
            show = bool(p and p.source.stream == "bubbles:txt" and p.coordinates is not None
                        and not p.coordinates.crs)
            self.txt_button.setVisible(show)
            if show:
                checked = p.source.sha256 in confirmed
                self.txt_button.setChecked(checked)
                self.txt_button.setText("WGS 84" if checked else "Use WGS 84 map")
        signature=(tuple(e.profile for e in session.entries),active.id if active else None,session.project.rsd_crs if session.project else None,self.provider,self.basemap,pair,confirmed)
        if signature==self._signature:
            self.update_viewport()
            self.refresh_marks()
            return
        self._signature=signature
        self.tiles.stop()
        self.rectangle=None
        self.cross=None
        self.clear()
        self._mark_items=[]
        self.active_track=None
        self._profile_tracks={}
        self._last_box=None
        self._last_hover=None
        self._tracks,self.projected=project_tracks(session.entries,active,session.project,self._track_cache,confirmed)
        self.getViewBox().setAspectLocked(self.projected)
        p=self.owner.plot
        profiles=p.pair.profiles if p.pair is not None else (p.profile,)
        entries={e.id:e for e in session.entries}
        for id,t in self._tracks:
            profile=entries[id].profile
            self._profile_tracks[profile.source]=t
            selected=any(profile is q for q in profiles)
            self.plot(t.x,t.y,pen=pg.mkPen("#2563eb" if selected else "#9ca3af",width=2 if selected else 1),connect="finite")
            if id==active.id or (selected and self.active_track is None):
                self.active_track=t
            if selected:
                ids=np.flatnonzero(np.isfinite(t.x)&np.isfinite(t.y))
                if len(ids):
                    for j,c in ((ids[0],"#16a34a"),(ids[-1],"#dc2626")):
                        self.plot([t.x[j]],[t.y[j]],pen=None,symbol="o",symbolBrush=c,symbolSize=7)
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
            self.setToolTip(f"{t.x_label} | {t.y_label} | {t.reference} | {len(self._tracks)} compatible channel(s)" + (" | Active profile has no mapped GPS" if self.active_track is None else ""))
            self.autoRange()
        else:self.setToolTip("No valid native coordinates")
        self.update_viewport(force=True)
        if self.projected and self.basemap:self.tiles.start(self.provider)
        self.update_attribution()
        self.refresh_marks()

    def refresh_marks(self):
        for item in self._mark_items:self.removeItem(item)
        self._mark_items=[]
        plot=self.owner.plot
        tool=plot.annotation_tool
        if tool is None or plot.profile is None:return
        from .map_model import trace_at_cursor
        for mark in tool.marks():
            if mark.kind=="brush":continue
            ref=trace_at_cursor(plot.display_geometry,*mark.points[0],plot.pair,plot.profile)
            if ref is None:continue
            p,j=ref
            xy=track_point(self._profile_tracks.get(p.source),j)
            if xy is None:continue
            item=pg.ScatterPlotItem([xy[0]],[xy[1]],symbol="d" if mark.kind=="waypoint" else "+",size=12,brush=mark.color,pen=pg.mkPen(mark.color,width=2))
            self.addItem(item,ignoreBounds=True);item.setZValue(18);self._mark_items.append(item)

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
        if self.follow:
            bounds=follow_bounds(b,minimum=8. if self.projected else 0.)
            self.getViewBox().setRange(xRange=bounds[0],yRange=bounds[1],padding=0,disableAutoRange=True)

    def _clicked(self,event):
        if event.button()!=Qt.MouseButton.LeftButton or not self.getViewBox().sceneBoundingRect().contains(event.scenePos()):return
        point=self.getViewBox().mapSceneToView(event.scenePos())
        active=self.owner.session.active
        if active is None:return
        hit=nearest_track(self._tracks,active.id,point.x(),point.y(),
                          units_per_pixel=self.getViewBox().viewPixelSize())
        if hit is None:return
        id,j=hit
        if id!=active.id:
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
        self.setWindowTitle("Location map")
        self.resize(900,650)
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel("Green: start; red: end / viewport. Click a track to select/navigate."))
        self.map=TrackMap(window)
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
