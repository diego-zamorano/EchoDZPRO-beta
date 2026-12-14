"""Thin Qt adapter for the tested viewport model."""
import pyqtgraph as pg
from PySide6.QtCore import Qt, QTimer, QRectF, Signal
from .airborne_surface_render import AirborneSurfaceView
from .radar_display import RadarDisplay
from .sidevu import RAW3, display_counts
from .viewer import TracePreviewCache
from .viewer import geometry, render_frame, levels, navigate, native_value
import numpy as np
from echodzpro.domain import Modality
from .seismic_display import SeismicDisplay, seismic_levels, cumulative_distance, bottom_values, cursor_text, time_factor

class MappedAxis(pg.AxisItem):
    """Tick labels only; view coordinates stay in the original geometry."""
    def __init__(self,orientation):
        self.mapper=None
        super().__init__(orientation=orientation)
    def tickStrings(self,values,scale,spacing):
        if self.mapper is None:return super().tickStrings(values,scale,spacing)
        mapped=np.asarray(self.mapper(np.asarray(values,dtype=float)))
        return [f"{v:.6g}" if np.isfinite(v) else "" for v in mapped]
    def mapping(self,mapper):
        self.mapper=mapper
        self.enableAutoSIPrefix(mapper is None)
        self.picture=None
        self.update()

class ProfilePlot(pg.PlotWidget):
    trace_hovered=Signal(object)
    sample_inspected=Signal(object, int, int)
    profile_reset=Signal()
    def __init__(self, parent=None):
        super().__init__(parent=parent,background="k",axisItems={k:MappedAxis(k) for k in ("bottom","right","left")})
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for axis in ("left","bottom"):
            self.getAxis(axis).setPen(pg.mkPen("#bfc5cc"))
            self.getAxis(axis).setTextPen(pg.mkPen("#e3e7eb"))
        self.image=pg.ImageItem(axisOrder="row-major")
        self.addItem(self.image)
        self.bottom_curve=pg.PlotDataItem(pen=pg.mkPen("#00cbd4",width=1.5),connect="finite")
        self.addItem(self.bottom_curve)
        self._show_bottom=False
        self.getViewBox().setMouseMode(pg.ViewBox.PanMode)
        self.getViewBox().disableAutoRange()
        self._preview_cache=TracePreviewCache()
        self.profile=None
        self.pair=None
        self.processing=None
        self.display_geometry=None
        self._surface_view=None
        self._instrument_viewport=None
        self._overview=None
        self._levels=(0.,1.)
        self._busy=False
        self.frame=None
        self._timer=QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._render)
        self.getViewBox().sigRangeChanged.connect(self._schedule)
        self._base_notice=""
        self.notice=None
        self.value_notice=None
        self._base_levels=(0.,1.)
        from .palettes import RSD_DEFAULT
        self._palette=RSD_DEFAULT
        self._palette_inverse=False
        self.set_palette(RSD_DEFAULT)
        self._brightness=0.
        self._contrast=1.
        self.seismic_display=SeismicDisplay()
        self._display_states={}
        self._radar_states={}
        self.radar_display = RadarDisplay()
        self._reference_bottom=None
        self._distance=None
        self._distance_note=""
        self._catalog=None
        self._axis_signature=None
        self._level_sample=None
        self._auto_contrast_sample=None
        self.getAxis("right").setPen(pg.mkPen("#bfc5cc"))
        self.getAxis("right").setTextPen(pg.mkPen("#e3e7eb"))
        self.getPlotItem().hideAxis("right")
        self.scene().sigMouseMoved.connect(self._cursor)
        self.measure_notice=None
        from .qt_measure import MeasurementTool
        self.measurement=MeasurementTool(self)
        from .qt_picking import PickingTool
        self.picking_tool=PickingTool(self)
        self.annotation_tool=None

    def show_recorded_bottom(self,checked):
        self._show_bottom=bool(checked)
        p,g=self.profile,self.display_geometry
        self.bottom_curve.clear()
        if checked and self.pair is not None:
            a,b=self.pair.bottoms(); y=np.arange(len(a),dtype=float)
            self.bottom_curve.setData(np.r_[a,np.nan,b],np.r_[y,np.nan,y],connect="finite")
        elif checked and p is not None and p.ping_depth is not None and g.side and g.x.label=="Slant range (m)":
            d=p.ping_depth
            x=np.where((d.bottom>=d.start)&(d.bottom<=d.end),d.bottom,np.nan)
            y=g.y.origin+g.y.step*np.arange(g.y.count)
            self.bottom_curve.setData(-x if g.port else x,y,connect="finite")
        elif checked and p is not None and p.ping_depth is not None and g.y.label=="Acoustic range (m)":
            d=p.ping_depth
            y=np.where((d.bottom>=d.start)&(d.bottom<=d.end),d.bottom,np.nan)
            x=g.x.origin+g.x.step*np.arange(g.x.count)
            self.bottom_curve.setData(x,y,connect="finite")

    def _cursor(self,point):
        vb=self.getViewBox()
        if not vb.sceneBoundingRect().contains(point):
            self.trace_hovered.emit(None)
            if self.value_notice is not None:self.value_notice.setText("");self.value_notice.setToolTip("")
            return
        p=vb.mapSceneToView(point)
        surface=self._surface_view
        from .map_model import trace_at_cursor
        if surface is not None:
            trace=surface.trace_at(p.x(),p.y(),self.frame) if self.frame is not None else None
            self.trace_hovered.emit(None if trace is None else (self.profile, trace))
        else:
            self.trace_hovered.emit(trace_at_cursor(self.display_geometry,p.x(),p.y(),self.pair,self.profile))
        if self.value_notice is None:return
        native=self.pair.point(p.x(),p.y()) if self.pair is not None else None
        profile=native[0] if native is not None else self.profile
        if surface is not None:
            v=surface.native_value(p.x(),p.y(),self.frame) if self.frame is not None else None
        elif self.pair is not None:
            v=native[1:] if native is not None else None
        else:
            v=native_value(profile,self.display_geometry,p.x(),p.y())
        if v is None:
            self.sample_inspected.emit(None,0,0)
            self.value_notice.setText("");self.value_notice.setToolTip(""); return
        j,i,raw,bottom=v
        if profile.modality not in (Modality.SEISMICS,Modality.GPR,Modality.AIRBORNE):
            self.sample_inspected.emit(profile,j,i)
        extra="" if bottom is None else f" | Recorded bottom: {bottom:.2f} m"
        if self.pair is not None:extra+=(" | Port" if profile is self.pair.port else " | Starboard")
        if profile.modality is Modality.SEISMICS:
            msg=cursor_text(profile,self.display_geometry,j,i,raw,self.seismic_display,self._reference_bottom,self._distance)
            self.value_notice.setText(msg)
            self.value_notice.setToolTip(msg)
        elif profile.modality is Modality.AIRBORNE:
            t = profile.sample_axes[0].values[i]
            msg = f"Trace {profile.record_ids[j]} | Sample {i+1} | Instrument time {t:g} ns | Raw: {raw:.9g}"
            if surface is not None:
                msg += f" | Surface-relative TWT {surface.relative_time(j, t):g} ns"
            self.value_notice.setText(msg)
            self.value_notice.setToolTip(msg)
        elif profile.modality is Modality.GPR:
            t = profile.sample_axes[0].values[i]
            msg = f"Trace {profile.record_ids[j]} | Sample {i+1} | {self.radar_display.cursor(t)} | Raw: {int(raw)}"
            if self._distance is not None:
                msg += f" | {self._distance[j]:.2f} m along track"
            self.value_notice.setText(msg)
            self.value_notice.setToolTip(msg)
        elif profile.amplitude_unit==RAW3:
            # Legacy sample index does not correspond to a 3-byte group index.
            value=display_counts(profile,np.asarray(i),j).item()
            self.value_notice.setText(f"Ping {j+1} | Legacy word {i+1}: {value} (provisional)"+extra)
        else: self.value_notice.setText(f"Ping {j+1} | Native sample {i+1} | Raw: {raw}"+extra)

    def leaveEvent(self,event):
        self.trace_hovered.emit(None)
        if getattr(self,"value_notice",None) is not None:self.value_notice.setText("");self.value_notice.setToolTip("")
        super().leaveEvent(event)

    def set_palette(self,name,inverse=None):
        from .palettes import palette
        inverse=self._palette_inverse if inverse is None else bool(inverse)
        self.image.setLookupTable(palette(name,inverse))
        self._palette=name
        self._palette_inverse=inverse

    def set_display_adjustment(self,brightness=0.,contrast=1.):
        from .palettes import adjusted_levels
        self._levels=adjusted_levels(self._base_levels,0. if self.profile is not None and self.profile.modality is Modality.SEISMICS and self.seismic_display.symmetric else brightness,contrast)
        self._brightness,self._contrast=brightness,contrast
        if self.profile is not None: self._render()

    def _schedule(self,*args):
        if not self._busy and self.profile is not None:
            # Keep valid coverage while the next cropped detail is pending.
            bounds = self.getViewBox().viewRect()
            if self.frame is None or not QRectF(*self.frame.rect).normalized().contains(bounds):
                if self._overview is None:
                    self._overview = self._frame_for()
                if self.frame is not self._overview and self._overview is not None:
                    self.frame = self._overview
                    self._paint(self.frame)
            if not self._timer.isActive():
                self._timer.start()

    def _frame_for(self, viewport=None):
        if self._surface_view is not None:
            return self._surface_view.render(viewport,processing=self.processing,
                                             preview_cache=self._preview_cache)
        if self.pair is not None:
            return self.pair.frame(viewport, processing=self.processing)
        return render_frame(self.profile, self.display_geometry, viewport,
                            processing=self.processing, preview_cache=self._preview_cache)

    def _render(self):
        if self.profile is None or self._busy:
            return
        self._draw_viewport()

    def _draw_viewport(self):
        ranges=self.getViewBox().viewRange()
        self.frame=self._frame_for(ranges)
        if self.frame is None:
            self.image.clear()
        else:
            self._paint(self.frame)
        self._update_axes()
        if self.notice is not None:
            suffix=" | Reduced-resolution viewport preview" if self.frame and self.frame.reduced else ""
            reference=" | Surface-relative display" if self.airborne_surface_active else ""
            coverage = ""
            if self._surface_view is not None:
                if not self._surface_view.has_picks:
                    coverage = " | No surface picks in this profile"
                elif self.frame is not None and self.frame.reduced and not np.isfinite(self.frame.data).any():
                    coverage = " | Surface picks exist, but this preview shows no valid samples"
            self.notice.setText(self._base_notice+reference+suffix+coverage)

    def _paint(self,frame):
        data=-frame.data if self.profile.modality is Modality.SEISMICS and self.seismic_display.reverse_polarity else frame.data
        self.image.setImage(data,autoLevels=False,levels=self._levels)
        self.image.setRect(QRectF(*frame.rect))

    def set_seismic_display(self,config):
        self.measurement.clear()
        self.seismic_display=config
        if self.profile is not None and self.profile.modality is Modality.SEISMICS:
            self._reference_bottom=bottom_values(self._catalog,config)
            self._recalculate_levels()
            self._render()

    def set_catalog(self,catalog):
        if catalog is self._catalog:return
        self._catalog=catalog
        if self.seismic_display.bottom_id is not None:self.measurement.clear()
        self._reference_bottom=bottom_values(catalog,self.seismic_display)
        self._update_axes()

    def _recalculate_levels(self):
        from .palettes import adjusted_levels
        if self._level_sample is None:return
        seis=self.profile.modality is Modality.SEISMICS
        if self.profile is not None and self.profile.modality in (Modality.GPR,Modality.AIRBORNE):
            values = self._level_sample[np.isfinite(self._level_sample)]
            limit = float(np.percentile(np.abs(values),99)) if values.size else 0.
            if limit == 0 and values.size:
                limit = float(np.max(np.abs(values)))
            self._base_levels = (-limit,limit) if limit else (-1.,1.)
        else:
            self._base_levels=seismic_levels(self._level_sample,self.seismic_display) if seis else levels(self._level_sample)
        self._levels=adjusted_levels(self._base_levels,0. if seis and self.seismic_display.symmetric else self._brightness,self._contrast)

    def set_radar_display(self,settings):
        if self.profile is None or self.profile.modality is not Modality.GPR or not isinstance(settings,RadarDisplay):
            raise ValueError("GPR profile and display settings required.")
        self._radar_states[self.profile.source] = self.radar_display = settings
        self._update_axes()

    def _radar_axes(self,p,g,right,bottom):
        cfg = self.radar_display
        if self._axis_signature == (p.source,cfg):
            return
        self._axis_signature = (p.source,cfg)
        left = self.getAxis("left")
        if cfg.zero_ns is None:
            left.mapping(lambda v:v)
            left.setLabel("Instrument time (ns)")
        else:
            left.mapping(cfg.corrected)
            left.setLabel(f"Corrected TWT (ns) | t0={cfg.zero_ns:g} ns")
        if cfg.velocity is None:
            right.mapping(None)
            self.getPlotItem().hideAxis("right")
        else:
            right.mapping(cfg.depth)
            right.setLabel(f"Depth est. (m) | v={cfg.velocity:g} m/ns | offset={cfg.offset_m:g} m")
            self.getPlotItem().showAxis("right")
        distance = self._distance
        if cfg.distance and distance is not None:
            positions = np.arange(len(distance))
            bottom.mapping(lambda v:np.interp((v-g.x.origin)/g.x.step,positions,distance,left=np.nan,right=np.nan))
            bottom.setLabel(f"GPS distance (m) — trace-spaced | {distance[-1]:.2f} m total")
        else:
            bottom.mapping(lambda v: (v-g.x.origin)/g.x.step+1)
            bottom.setLabel("Trace position (1-based)")
        bottom.setToolTip(self._distance_note)

    def _update_axes(self):
        p,g=self.profile,self.display_geometry
        right,bottom=self.getAxis("right"),self.getAxis("bottom")
        if p is not None and p.modality is Modality.GPR and g is not None:
            self._radar_axes(p,g,right,bottom)
            return
        factor=time_factor(g)
        if p is None or p.modality is not Modality.SEISMICS or factor is None:
            if self._axis_signature is not None:
                self.getPlotItem().hideAxis("right")
                right.mapping(None);bottom.mapping(None)
                self._axis_signature=None
            return
        cfg=self.seismic_display
        # Right-axis reference follows the middle visible trace. Local cursor
        # depth instead uses its own trace. Missing picks are never filled.
        j=int(np.clip(round((np.mean(self.getViewBox().viewRange()[0])-g.x.origin)/g.x.step),0,p.shape[1]-1))
        b=None if self._reference_bottom is None else self._reference_bottom[j]
        signature=(p.source,cfg,j if cfg.bottom_id is not None else None,float(b) if b is not None and np.isfinite(b) else None)
        if signature==self._axis_signature:return
        self._axis_signature=signature
        right.mapping(lambda v:cfg.depth(v*factor,b))
        if cfg.bottom_id is None:
            label=f"Depth est. (m) with v={cfg.water_velocity:g} m/s"
        else:
            label=(f"Depth est. (m) | water {cfg.water_velocity:g} m/s | "
                   f"sediment {cfg.sediment_velocity:g} m/s | trace {j+1}")
        right.setLabel(label)
        self.getPlotItem().showAxis("right")
        if cfg.distance_labels and self._distance is not None:
            bottom.mapping(lambda v:np.interp((v-g.x.origin)/g.x.step,np.arange(len(self._distance)),self._distance,left=np.nan,right=np.nan))
            bottom.setLabel("Distance (m) — trace-spaced")
        else:
            bottom.mapping(lambda v:(v-g.x.origin)/g.x.step+1)
            bottom.setLabel("Trace number")
        bottom.setToolTip(self._distance_note)

    def clear_display_memory(self):
        self._display_states.clear()
        self._radar_states.clear()

    @property
    def airborne_surface_active(self):
        return self._surface_view is not None

    def instrument_viewport(self):
        """Return the viewport in effect before entering surface-relative mode."""
        if self._instrument_viewport is not None:
            return self._instrument_viewport
        return tuple(tuple(axis) for axis in self.getViewBox().viewRange())

    def set_airborne_surface_reference(self, reference):
        """Show the explicit per-trace surface reference, or restore instrument time."""
        current = self._surface_view.reference if self.airborne_surface_active else None
        if reference is current:
            return
        surface = None if reference is None else AirborneSurfaceView(self.profile, reference)
        g = geometry(self.profile) if surface is None else surface.geometry
        instrument = self.instrument_viewport()
        viewport = instrument if surface is None else (instrument[0], g.y.bounds)
        previous_surface = self._surface_view
        previous_instrument = self._instrument_viewport
        previous_geometry = self.display_geometry
        previous_viewport = self.getViewBox().viewRange()
        previous_frame, previous_overview = self.frame, self._overview
        previous_image, previous_transform = self.image.image, self.image.transform()
        previous_notice = self.notice.text() if self.notice is not None else None
        timer_active = self._timer.isActive()
        self._timer.stop()
        previous_busy = self._busy
        self._busy = True
        try:
            self._surface_view = surface
            self._instrument_viewport = instrument if surface is not None else None
            self.display_geometry = g
            self.frame = self._overview = None
            self.setLabel("left", g.y.label)
            self._set_limits(g)
            self._set_range(viewport)
            self._draw_viewport()
        except Exception:
            self._surface_view = previous_surface
            self._instrument_viewport = previous_instrument
            self.display_geometry = previous_geometry
            self.frame, self._overview = previous_frame, previous_overview
            self.setLabel("left", previous_geometry.y.label)
            self._set_limits(previous_geometry)
            self._set_range(previous_viewport)
            # Painting may have changed the image before raising.
            if previous_image is None:
                self.image.clear()
            else:
                self.image.setImage(previous_image, autoLevels=False, levels=self._levels)
            self.image.setTransform(previous_transform)
            if self.notice is not None:
                self.notice.setText(previous_notice)
            if timer_active:
                self._timer.start()
            raise
        finally:
            self._busy = previous_busy
        self.measurement.clear()
        self.picking_tool.clear()
        self.trace_hovered.emit(None)
        if self.value_notice is not None:
            self.value_notice.clear()
            self.value_notice.setToolTip("")

    def set_profile(self,p,label="",viewport=None,processing=None,pair=None):
        self._timer.stop()
        self.profile_reset.emit()
        self.trace_hovered.emit(None)
        self.measurement.clear()
        self.picking_tool.clear()
        if self.annotation_tool:self.annotation_tool.clear()
        if self.profile is not None:
            self._display_states[(self.profile.source,self.pair is not None)]=(self._palette,self._palette_inverse,self._brightness,self._contrast,self.seismic_display,self._auto_contrast_sample)
        self._busy=True
        try:
            self.profile=p
            self._surface_view=None
            self._instrument_viewport=None
            self._overview=None
            self.getAxis("left").mapping(None)
            self.getAxis("bottom").setToolTip("")
            self.radar_display = self._radar_states.get(p.source,RadarDisplay()) if p else RadarDisplay()
            if self._axis_signature is not None:
                self.getPlotItem().hideAxis("right")
                self.getAxis("right").mapping(None)
                self.getAxis("bottom").mapping(None)
                self._axis_signature=None
            self._catalog=None
            self._reference_bottom=None
            self._distance_source=None
            self._distance=None
            self._level_sample=None
            self._auto_contrast_sample=None
            self._distance_note=""
            if p is not None:
                from .palettes import SEISMIC_DEFAULT,RSD_DEFAULT,RADAR_DEFAULT
                radar = p.modality in (Modality.GPR,Modality.AIRBORNE)
                default=RADAR_DEFAULT if radar else SEISMIC_DEFAULT if p.modality is Modality.SEISMICS else RSD_DEFAULT
                name,inv,self._brightness,self._contrast,self.seismic_display,self._auto_contrast_sample=self._display_states.get((p.source,pair is not None),(default,radar,0.,1.,SeismicDisplay(),None))
                self.set_palette(name,inv)
                if p.modality in (Modality.SEISMICS,Modality.GPR):
                    self._distance,self._distance_note=cumulative_distance(p)
                    self._distance_source=(p,p.coordinates.crs if p.coordinates else None)
            self.pair=pair
            if self._preview_cache.profile is not p or self._preview_cache.stack != processing:
                self._preview_cache.clear()
            self.processing=processing
            self.frame=None
            self.display_geometry=None if p is None else (pair.geometry if pair is not None else geometry(p))
            self.show_recorded_bottom(self._show_bottom)
            if self.value_notice is not None:self.value_notice.setText("");self.value_notice.setToolTip("")
            if p is None:
                self.image.clear()
                self.setLabel("bottom","")
                self.setLabel("left","")
                self._update_axes()
                self._base_notice="No decoded profile. Inspection does not import channels."
                if self.notice is not None:self.notice.setToolTip("")
                return
            g=self.display_geometry
            self.getViewBox().invertY(not g.side)
            self.getViewBox().invertX(False)
            self.setLabel("bottom",g.x.label)
            self.setLabel("left",g.y.label)
            if p.modality is Modality.AIRBORNE:
                dt = p.sample_axes[0].values[1]-p.sample_axes[0].values[0]
                label += f" | {p.shape[1]} traces × {p.shape[0]} samples | {dt:g} ns"
                if p.coordinates is None:
                    label += " | No GPS attached"
                if p.trace_headers is not None:
                    from echodzpro.readers.radar_reflex import trace_geometry
                    headers = np.frombuffer(p.trace_headers,dtype="u1").reshape(-1,154)
                    if np.any(trace_geometry(headers)["delay_ns"] != 0):
                        label += " | Per-trace time shifts not applied"
            self._base_notice=label + (" | Legacy 16-bit view (3-byte layout unvalidated)" if p.amplitude_unit==RAW3 else "") + (" | Sample index (no valid range)" if p.ping_depth is not None and g.y.label=="Sample index" else "")
            if self.notice is not None:
                self.notice.setToolTip(label+" | Amplitude: "+p.amplitude_unit+
                                       " | "+" ".join(g.notes))
            if pair is not None:
                if pair.aligned:
                    self._base_notice += f" | {pair.aligned} pairs aligned within 4 ms"
                if np.any(pair.rows < 0):
                    self._base_notice+=" | Unmatched pings retained; blank opposite side"
                if any(q.amplitude_unit==RAW3 for q in pair.profiles) and p.amplitude_unit!=RAW3:
                    self._base_notice+=" | Legacy 16-bit view (3-byte layout unvalidated)"
            original=pair.frame() if pair is not None else render_frame(p,g)
            self._level_sample=original.data if self._auto_contrast_sample is None else self._auto_contrast_sample
            self._recalculate_levels()
            initial=pair.frame(processing=processing) if pair is not None else (original if not self.processing or not self.processing.layers else render_frame(p,g,processing=self.processing,preview_cache=self._preview_cache))
            self._overview = initial
            self._paint(initial)
            self._set_limits(g)
            self._set_range(g.bounds if viewport is None else navigate(g,viewport))
        finally:
            self._busy=False
            if p is None and self.notice is not None:
                self.notice.setText(self._base_notice)
        if p is not None:
            self._render()

    def auto_contrast(self):
        if self.frame is not None:
            flat=self.frame.data.ravel()
            self._auto_contrast_sample=flat[::max(1,int(np.ceil(flat.size/65536)))].copy()
            self._level_sample=self._auto_contrast_sample
            self._brightness,self._contrast=0.,1.
            self._recalculate_levels()
            self._render()

    def set_processing(self,processing):
        if self.processing != processing:
            self._preview_cache.clear()
        self._overview = None
        self.processing=processing
        if self.profile is not None:
            self._render()

    def _set_range(self,ranges):
        self.getViewBox().setRange(xRange=ranges[0],yRange=ranges[1],
                                   padding=0,disableAutoRange=True)

    def _set_limits(self, g):
        (xl,xh),(yl,yh)=g.bounds
        self.getViewBox().setLimits(xMin=xl,xMax=xh,yMin=yl,yMax=yh,
                                    minXRange=g.x.step,minYRange=g.y.step,
                                    maxXRange=xh-xl,maxYRange=yh-yl)

    def reset_view(self):
        if self.display_geometry is not None:
            self._set_range(self.display_geometry.bounds)
            self._render()

    def move(self,pan=(0.,0.),zoom=(1.,1.)):
        if self.display_geometry is not None:
            self._set_range(navigate(self.display_geometry,self.getViewBox().viewRange(),pan=pan,zoom=zoom))

    def wheelEvent(self,event):
        modifiers=event.modifiers()
        ctrl=Qt.KeyboardModifier.ControlModifier
        shift=Qt.KeyboardModifier.ShiftModifier
        if self.display_geometry is None or modifiers not in (ctrl,shift):
            return super().wheelEvent(event)
        # Windows may send Shift+wheel as a horizontal wheel delta.
        delta=event.angleDelta()
        ticks=(delta.y() or delta.x())/120
        if not ticks:
            pixels=event.pixelDelta()
            ticks=(pixels.y() or pixels.x())/120
        event.accept()
        if not ticks:return
        axis=0 if modifiers==ctrl else 1
        box=self.getViewBox()
        point=box.mapSceneToView(self.mapToScene(event.position().toPoint()))
        current=box.viewRange()
        lo,hi=current[axis]
        fraction=np.clip(((point.x(),point.y())[axis]-lo)/(hi-lo),0,1)
        zoom=[1.,1.]
        zoom[axis]=1.25**float(np.clip(ticks,-20,20))
        proposed=navigate(self.display_geometry,current,zoom=zoom)
        width=proposed[axis][1]-proposed[axis][0]
        pan=[0.,0.]
        pan[axis]=(fraction-.5)*(1-width/(hi-lo))
        self._set_range(navigate(self.display_geometry,current,pan=pan,zoom=zoom))

    def keyPressEvent(self,event):
        key=event.key()
        if key in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and self.picking_tool.accept():
            event.accept(); return
        if key==Qt.Key.Key_Escape:
            if self.annotation_tool and self.annotation_tool.mode is not None:
                self.annotation_tool.clear();self.annotation_tool.refresh();event.accept();return
            if self.picking_tool.mode is not None:
                self.picking_tool.clear(); self.picking_tool.say("Picking cancelled.")
                event.accept(); return
            self.measurement.clear()
            self.measurement.say("Measurement cleared.")
            event.accept(); return
        if self.display_geometry is not None and event.modifiers()==Qt.KeyboardModifier.NoModifier:
            sy=1 if self.display_geometry.side else -1
            moves={Qt.Key.Key_Left:(-.15,0),Qt.Key.Key_Right:(.15,0),
                   Qt.Key.Key_Up:(0,.15*sy),Qt.Key.Key_Down:(0,-.15*sy)}
            if key in moves:
                self.move(pan=moves[key])
                event.accept()
                return
        super().keyPressEvent(event)

    def mousePressEvent(self,event):
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        if self.annotation_tool and self.annotation_tool.press(event):event.accept();return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self.annotation_tool and self.annotation_tool.move(event):event.accept();return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        if self.annotation_tool and self.annotation_tool.release(event):event.accept();return
        super().mouseReleaseEvent(event)

    def stop(self):
        self._timer.stop()
        self.profile_reset.emit()
        self.trace_hovered.emit(None)
        self.measurement.clear()
        self.picking_tool.clear()
