"""Thin Qt adapter for the tested viewport model."""
from dataclasses import replace
import pyqtgraph as pg
from PySide6.QtCore import QElapsedTimer, QEvent, Qt, QTimer, QRectF, QRect, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QLabel, QToolTip, QInputDialog, QMessageBox, QRubberBand, QGraphicsRectItem
from .aspect_ratio import profile_ratio, paired_distance
from .airborne_surface_render import AirborneSurfaceView
from .radar_display import RadarDisplay
from .sidevu import RAW3, display_counts
from .viewer import TracePreviewCache
from .viewer import DistanceAxis, DisplayAxis, geometry, render_frame, levels, navigate, native_value
import numpy as np
from echodzpro.domain import Modality
from echodzpro.distances import display_distance_with_gaps
from .seismic_display import SeismicDisplay, seismic_levels, cumulative_distance, bottom_values, cursor_text, time_factor

class RatioLabel(QLabel):
    clicked = Signal()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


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
    PAN_HOLD_MS = 220
    trace_hovered=Signal(object)
    sample_inspected=Signal(object, int, int)
    profile_reset=Signal()
    horizontal_axis_changed=Signal()
    intensity_selected=Signal(float, float)
    def __init__(self, parent=None):
        super().__init__(parent=parent,background="k",axisItems={k:MappedAxis(k) for k in ("bottom","right","left")})
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self._pan_timer = QElapsedTimer()
        self._pan_start = self._pan_last = None
        self._panning = False
        self._intensity_selecting = False
        self._intensity_origin = None
        self._intensity_rubber = QRubberBand(QRubberBand.Shape.Rectangle, self.viewport())
        self.profile_reset.connect(self.cancel_intensity_selection)
        self.profile_reset.connect(self._finish_pan)
        for axis in ("left","bottom"):
            self.getAxis(axis).setPen(pg.mkPen("#bfc5cc"))
            self.getAxis(axis).setTextPen(pg.mkPen("#e3e7eb"))
        # ImageItem renders NaNs transparently. A black backing within the
        # image footprint keeps NoData black even on a light plot background.
        self._nodata_background=QGraphicsRectItem()
        self._nodata_background.setPen(pg.mkPen(None))
        self._nodata_background.setBrush(pg.mkBrush('k'))
        self._nodata_background.setZValue(-1)
        self._nodata_background.hide()
        self.addItem(self._nodata_background,ignoreBounds=True)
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
        self._margin_zoom=[False,False]
        self._boundary_clicks=[0,0]
        self._prefer_distance_axis = False
        self._horizontal_axis_signature = None
        self._surface_view=None
        self._instrument_viewport=None
        self._overview=None
        self._levels=(0.,1.)
        self._busy=False
        self.frame=None
        self._viewport_worker=None
        self._viewport_pending=False
        self._viewport_closing=False
        self._viewport_waiters=[]
        self._timer=QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(24)
        self._timer.timeout.connect(self._render)
        self._window_contrast_timer=QTimer(self)
        self._window_contrast_timer.setSingleShot(True)
        self._window_contrast_timer.setInterval(200)
        self._window_contrast_timer.timeout.connect(self._update_window_contrast)
        self.getViewBox().sigRangeChanged.connect(self._schedule)
        self.getViewBox().sigRangeChanged.connect(self._reset_boundary_clicks)
        self._base_notice=""
        self.notice=None
        self.value_notice=None
        self._base_levels=(0.,1.)
        from .palettes import RSD_DEFAULT
        self._palette=RSD_DEFAULT
        self._palette_inverse=False
        self._palette_locked=False
        self._locked_adjustment=None
        self.set_palette(RSD_DEFAULT)
        self._brightness=0.
        self._contrast=1.
        self.seismic_display=SeismicDisplay()
        self._display_states={}
        self._radar_states={}
        self.radar_display = RadarDisplay()
        self._reference_bottom=None
        self._distance=None
        self._initial_rsd_ratio_pending=False
        self._axis_distance=None
        self._axis_distance_note=""
        self._distance_note=""
        self._catalog=None
        self._axis_signature=None
        self._level_sample=None
        self._auto_contrast_sample=None
        self._auto_contrast_enabled=True
        # Existing-layer edits keep the display scale fixed for comparison;
        # this does not change the user's auto-contrast preferences.
        self._preserve_next_processing_contrast=False
        self._hold_processing_contrast=False
        self._held_processing_view_range=None
        self._window_contrast_enabled=False
        self._window_contrast_clip=5
        self._window_fixed_base=None
        self.ratio_label = RatioLabel(self.viewport())
        self.ratio_label.setObjectName("profileRatio")
        self.ratio_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.ratio_label.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ratio_label.clicked.connect(self._edit_ratio)
        self.ratio_label.setStyleSheet("background: #151a20; color: #f7f8fa; "
                                      "border: 1px solid #80909f; border-radius: 4px; padding: 4px 8px;")
        self.ratio_label.hide()
        view = self.getViewBox()
        view.sigRangeChanged.connect(self._update_ratio)
        view.sigResized.connect(self._update_ratio)
        self.getAxis("right").setPen(pg.mkPen("#bfc5cc"))
        self.getAxis("right").setTextPen(pg.mkPen("#e3e7eb"))
        self.getPlotItem().hideAxis("right")
        self.scene().sigMouseMoved.connect(self._cursor)
        self.measure_notice=None
        from .qt_measure import MeasurementTool
        self.measurement=MeasurementTool(self)
        from .qt_picking import PickingTool
        self.picking_tool=PickingTool(self)
        self._smart_single_click=None
        self._smart_click_timer=QTimer(self)
        self._smart_click_timer.setSingleShot(True)
        self._smart_click_timer.timeout.connect(self._apply_smart_single_click)
        self.profile_reset.connect(self._cancel_smart_single_click)
        self._ignore_picking_double_release=False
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
            x=g.x.trace_coordinate(np.arange(g.x.count))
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
        if self._palette_locked:return
        from .palettes import palette
        inverse=self._palette_inverse if inverse is None else bool(inverse)
        self.image.setLookupTable(palette(name,inverse))
        self._palette=name
        self._palette_inverse=inverse

    def set_display_adjustment(self,brightness=0.,contrast=1.):
        if self._palette_locked:return
        from .palettes import adjusted_levels
        self._levels=adjusted_levels(self._base_levels,brightness,contrast)
        self._brightness,self._contrast=brightness,contrast
        if self.profile is not None: self._render()

    def set_palette_locked(self, locked):
        locked=bool(locked)
        if locked == self._palette_locked:
            return
        if locked:
            self.cancel_intensity_selection()
            self._window_contrast_timer.stop()
            self._locked_adjustment=(self._brightness,self._contrast)
            self._palette_locked=True
        else:
            self._palette_locked=False
            self._locked_adjustment=None
            self._queue_window_contrast()

    def begin_intensity_selection(self):
        if self._palette_locked or self.profile is None or self.profile.modality is not Modality.SIDEVU:
            return
        self.when_viewport_ready(self._begin_intensity_selection_ready,
                                 lambda error: self.notice.setText(str(error)) if self.notice is not None else None)

    def _begin_intensity_selection_ready(self):
        if self._palette_locked or self.profile is None or self.profile.modality is not Modality.SIDEVU:
            return
        self._intensity_selecting = True
        self._intensity_origin = None
        self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        if self.notice is not None:
            self.notice.setText("Drag a rectangle to select the palette intensity range; Esc cancels.")

    def cancel_intensity_selection(self):
        if not self._intensity_selecting:
            return
        self._intensity_selecting = False
        self._intensity_origin = None
        self._intensity_rubber.hide()
        self.viewport().unsetCursor()

    def _finish_intensity_selection(self, position):
        start = self._intensity_origin
        self.cancel_intensity_selection()
        if start is None or self.frame is None:
            return
        box = self.getViewBox()
        a = box.mapSceneToView(self.mapToScene(start))
        b = box.mapSceneToView(self.mapToScene(position))
        x0, y0, width, height = self.frame.rect
        data = self.frame.data
        if not width or not height:
            return
        xs = sorted(((a.x()-x0)/width*data.shape[1], (b.x()-x0)/width*data.shape[1]))
        ys = sorted(((a.y()-y0)/height*data.shape[0], (b.y()-y0)/height*data.shape[0]))
        x1,x2 = np.clip([int(np.floor(xs[0])), int(np.ceil(xs[1]))],0,data.shape[1])
        y1,y2 = np.clip([int(np.floor(ys[0])), int(np.ceil(ys[1]))],0,data.shape[0])
        if x1 == x2 or y1 == y2:
            return
        values = data[y1:y2,x1:x2]
        values = values[np.isfinite(values)]
        if not values.size or float(values.min()) >= float(values.max()):
            if self.notice is not None:self.notice.setText("Selected area has no usable intensity range.")
            return
        self.intensity_selected.emit(float(values.min()), float(values.max()))
        if self.notice is not None:
            self.notice.setText("Palette range set from selected viewport samples.")

    def _schedule(self,*args):
        if not self._busy and self.profile is not None:
            if self._hold_processing_contrast and self._window_contrast_enabled and self._held_processing_view_range is not None:
                current=self.getViewBox().viewRange()
                if not np.allclose(current,self._held_processing_view_range,rtol=1e-12,atol=1e-12):
                    self._hold_processing_contrast=False
                    self._held_processing_view_range=None
            self._invalidate_viewport()
            self._queue_window_contrast()
            # Keep valid coverage while the next cropped detail is pending.
            bounds = self.getViewBox().viewRect()
            if self.frame is None or not QRectF(*self.frame.rect).normalized().contains(bounds):
                if self._overview is None and not self._use_async_viewport():
                    self._overview = self._frame_for()
                if self.frame is not self._overview and self._overview is not None:
                    self.frame = self._overview
                    self._paint(self.frame)
            if not self._timer.isActive():
                self._timer.start()

    def _queue_window_contrast(self):
        if not self._palette_locked and not self._hold_processing_contrast and self._window_contrast_enabled and self.profile is not None:
            self._window_contrast_timer.start()

    def set_window_contrast(self, enabled):
        if self._palette_locked:return
        enabled = bool(enabled)
        if enabled == self._window_contrast_enabled:
            return
        self._window_contrast_timer.stop()
        if enabled:
            self._hold_processing_contrast=False
            self._held_processing_view_range=None
        if enabled:
            self._window_fixed_base = self._base_levels
            self._window_contrast_enabled = True
            self._queue_window_contrast()
        else:
            self._window_contrast_enabled = False
            if self._window_fixed_base is not None:
                from .palettes import adjusted_levels
                self._base_levels = self._window_fixed_base
                self._levels = adjusted_levels(self._base_levels,self._brightness,self._contrast)
                self.image.setLevels(self._levels)
            self._window_fixed_base = None

    def set_window_contrast_clip(self, value):
        if self._palette_locked:return
        if isinstance(value, bool) or not isinstance(value, (int,np.integer)) or not 0 <= value <= 25:
            raise ValueError("Shadow clipping must be 0–25 percent.")
        self._window_contrast_clip = int(value)
        self._hold_processing_contrast=False
        self._held_processing_view_range=None
        self._queue_window_contrast()

    def flush_window_contrast(self):
        """Apply current visible levels before capturing a viewport snapshot."""
        if self.profile is None:
            return
        self._window_contrast_timer.stop()
        if self._timer.isActive() and not self._viewport_pending:
            self._timer.stop()
            self._render()
        if self._timer.isActive() or self._viewport_pending:
            raise RuntimeError('Viewport rendering is still in progress.')
        if self.frame is None:
            raise RuntimeError('No rendered viewport is available.')
        if not self._window_contrast_enabled:
            return
        self._update_window_contrast()

    def _update_window_contrast(self):
        from shiboken6 import isValid
        if not isValid(self.image) or self._palette_locked or self._hold_processing_contrast:
            return
        if not self._window_contrast_enabled or self.profile is None:
            return
        if self._timer.isActive() or self._busy or self._viewport_pending or self._panning or self._pan_start is not None:
            self._queue_window_contrast()
            return
        if self.frame is None:
            return
        data = self.frame.data.ravel()
        data = data[::max(1, int(np.ceil(data.size / 65536)))]
        values = data[np.isfinite(data)]
        if not values.size:
            return
        if self.profile.modality is Modality.SEISMICS:
            base = seismic_levels(values,self.seismic_display)
        elif self.profile.modality in (Modality.GPR, Modality.AIRBORNE):
            limit = float(np.percentile(np.abs(values),99))
            if not limit:
                limit = float(np.max(np.abs(values))) or 1.
            base = (-limit,limit)
        else:
            lo,hi = map(float,np.percentile(values,[self._window_contrast_clip,99.5]))
            base = (lo,hi) if lo < hi else levels(values)
        from .palettes import adjusted_levels
        self._base_levels = base
        self._levels = adjusted_levels(base,self._brightness,self._contrast)
        self.image.setLevels(self._levels)

    def _frame_for(self, viewport=None):
        if self._surface_view is not None:
            return self._surface_view.render(viewport,processing=self.processing,
                                             preview_cache=self._preview_cache,
                                             horizontal_axis=self.display_geometry.x)
        if self.pair is not None:
            return self.pair.frame(viewport, processing=self.processing)
        return render_frame(self.profile, self.display_geometry, viewport,
                            processing=self.processing, preview_cache=self._preview_cache,
                            stable_bins=True)

    def when_viewport_ready(self, callback, on_error):
        """Run an action after the current view finishes without a second render."""
        if self.profile is None:
            on_error(RuntimeError('No profile is available.'))
            return
        self._viewport_waiters.append((callback, on_error))
        try:
            if self._timer.isActive():
                self._timer.stop()
                self._render()
            elif self.frame is None and not self._viewport_pending:
                self._render()
            if not self._viewport_pending:
                self._finish_viewport_waiters()
        except Exception as error:
            self._fail_viewport_waiters(error)

    def _finish_viewport_waiters(self):
        if (not self._viewport_waiters or self._timer.isActive() or self._viewport_pending
                or self._panning or self._pan_start is not None):
            return
        if self.frame is None:
            self._fail_viewport_waiters(RuntimeError('No rendered viewport is available.'))
            return
        if self._window_contrast_enabled:
            self._window_contrast_timer.stop()
            self._update_window_contrast()
        waiters, self._viewport_waiters = self._viewport_waiters, []
        for callback, on_error in waiters:
            try:
                callback()
            except Exception as error:
                on_error(error)

    def _fail_viewport_waiters(self, error):
        waiters, self._viewport_waiters = self._viewport_waiters, []
        for _, on_error in waiters:
            on_error(error)

    def _cancel_viewport_waiters(self):
        if self._viewport_waiters:
            from echodzpro.readers.io import Cancelled
            self._fail_viewport_waiters(Cancelled('Capture cancelled because the profile or processing changed.'))

    def _use_async_viewport(self):
        return (not self._viewport_closing and not self._busy and self.pair is None and self._surface_view is None
                and self.processing is not None and self.processing.spatial_grid)

    def _invalidate_viewport(self):
        if self._viewport_worker is not None:
            self._viewport_worker.invalidate()
        self._viewport_pending=False

    def _on_viewport_completed(self, generation, frame):
        if self._viewport_worker is None or generation != self._viewport_worker.generation:
            return
        self._viewport_pending=False
        self._display_frame(frame)
        self._queue_window_contrast()
        if self._viewport_waiters:
            self._finish_viewport_waiters()

    def _on_viewport_failed(self, generation, error):
        if self._viewport_worker is None or generation != self._viewport_worker.generation:
            return
        self._viewport_pending=False
        self.frame=None
        self.image.clear()
        self._nodata_background.hide()
        if self.notice is not None:
            self.notice.setText('Viewport processing failed: ' + str(error))
        self._fail_viewport_waiters(error)

    def shutdown_viewport_worker(self, timeout=0):
        self._viewport_closing=True
        self._viewport_waiters.clear()
        if self._viewport_worker is None:
            return True
        self._viewport_pending=False
        return self._viewport_worker.close(timeout)

    def _render(self):
        if self.profile is None or self._busy:
            return
        self._draw_viewport()

    def _draw_viewport(self):
        ranges=self.getViewBox().viewRange()
        if self._use_async_viewport():
            if self._viewport_worker is None:
                from .viewport_worker import ViewportWorker
                worker=self._viewport_worker=ViewportWorker()
                worker.completed.connect(self._on_viewport_completed)
                worker.failed.connect(self._on_viewport_failed)
                self.destroyed.connect(lambda *_: worker.close(0))
            self._viewport_pending=True
            self._viewport_worker.request(self.profile, self.display_geometry, ranges, self.processing)
            return
        self._invalidate_viewport()
        self._display_frame(self._frame_for(ranges))
        self._finish_viewport_waiters()

    def _display_frame(self, frame):
        self.frame=frame
        if self.frame is None:
            self.image.clear()
            self._nodata_background.hide()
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
            self.notice.setText((self._base_notice+reference+suffix+coverage).lstrip(" |"))

    def _paint(self,frame):
        data=-frame.data if self.profile.modality is Modality.SEISMICS and self.seismic_display.reverse_polarity else frame.data
        self._nodata_background.setRect(QRectF(*frame.rect))
        self._nodata_background.show()
        self.image.setImage(data,autoLevels=False,levels=self._levels)
        self.image.setRect(QRectF(*frame.rect))

    def set_seismic_display(self,config):
        self.measurement.clear()
        self.seismic_display=config
        if self.profile is not None and self.profile.modality is Modality.SEISMICS:
            self._reference_bottom=bottom_values(self._catalog,config)
            self.measurement.recalculate()
            self._recalculate_levels()
            if self._window_contrast_enabled:
                self._window_fixed_base=self._base_levels
            self._render()
            self._queue_window_contrast()

    def set_catalog(self,catalog):
        if catalog is self._catalog:return
        self._catalog=catalog
        if self.seismic_display.bottom_id is not None:self.measurement.clear()
        self._reference_bottom=bottom_values(catalog,self.seismic_display)
        self.measurement.recalculate()
        self._update_axes()

    def _recalculate_levels(self):
        if self._palette_locked:return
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
        self._levels=adjusted_levels(self._base_levels,self._brightness,self._contrast)

    def set_radar_display(self,settings):
        if self.profile is None or self.profile.modality not in (Modality.GPR, Modality.AIRBORNE) or not isinstance(settings,RadarDisplay):
            raise ValueError("Radar profile and display settings required.")
        self._radar_states[self.profile.source] = self.radar_display = settings
        self._update_axes()

    def _radar_axes(self,p,g,right,bottom):
        cfg = self.radar_display
        signature = (p.source, cfg, g.y.label)
        if self._axis_signature == signature:
            return
        self._axis_signature = signature
        left = self.getAxis("left")
        airborne = p.modality is Modality.AIRBORNE
        if airborne:
            left.mapping(None)
            left.setLabel(g.y.label)
        elif cfg.zero_ns is None:
            left.mapping(lambda v:v)
            left.setLabel("Instrument time (ns)")
        else:
            left.mapping(cfg.corrected)
            left.setLabel(f"Corrected TWT (ns) | t0={cfg.zero_ns:g} ns")
        if cfg.velocity is None or g.y.label not in ("TWT (ns)", "Surface-relative TWT (ns)"):
            right.mapping(None)
            self.getPlotItem().hideAxis("right")
        elif not airborne and cfg.zero_ns is not None:
            right.mapping(cfg.depth)
            right.setLabel(f"Depth est. (m) | v={cfg.velocity:g} m/ns | offset={cfg.offset_m:g} m")
            self.getPlotItem().showAxis("right")
        else:
            origin = "surface-relative" if g.y.label == "Surface-relative TWT (ns)" else "instrument time"
            right.mapping(cfg.equivalent_distance)
            right.setLabel(f"Ice equivalent (m) | v={cfg.velocity:g} m/ns | {origin}")
            self.getPlotItem().showAxis("right")
    def _update_axes(self):
        self._update_ratio()
        p,g=self.profile,self.display_geometry
        right,bottom=self.getAxis("right"),self.getAxis("bottom")
        signature = (id(g.x), self._axis_distance_note) if self.can_change_horizontal_axis else None
        if signature != self._horizontal_axis_signature:
            self._horizontal_axis_signature = signature
            if signature is None:
                bottom.mapping(None)
                return
            bottom.mapping(None if self.distance_axis else lambda v: g.x.position(v) + 1)
            bottom.setLabel(("Distance (m)" if self._distance is not None else "Distance (m) — GPS gaps are lower bounds")
                            if self.distance_axis else
                            "Trace position (1-based)" if p.modality is Modality.GPR else "Trace number")
            bottom.setToolTip(" ".join(v for v in (self._axis_distance_note, g.x.note if self.distance_axis else "") if v))
        if p is not None and p.modality in (Modality.GPR, Modality.AIRBORNE) and g is not None:
            self._radar_axes(p,g,right,bottom)
            return
        factor=time_factor(g)
        if p is None or p.modality is not Modality.SEISMICS or factor is None:
            if self._axis_signature is not None:
                self.getPlotItem().hideAxis("right")
                right.mapping(None)
                self._axis_signature=None
            return
        cfg=self.seismic_display
        # Right-axis reference follows the middle visible trace. Local cursor
        # depth instead uses its own trace. Missing picks are never filled.
        j=int(np.clip(round(float(g.x.position(np.mean(self.getViewBox().viewRange()[0])))),0,p.shape[1]-1))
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
    @property
    def distance_axis(self):
        return self.display_geometry is not None and isinstance(self.display_geometry.x, DistanceAxis)

    @property
    def can_change_horizontal_axis(self):
        return self.display_geometry is not None and not self.display_geometry.side

    @property
    def can_use_distance_axis(self):
        return (self.can_change_horizontal_axis and
                self._axis_distance is not None and len(self._axis_distance) > 1 and
                bool(self._axis_distance[-1] > self._axis_distance[0]))

    @staticmethod
    def _trace_number_geometry(g):
        return replace(g, x=DisplayAxis(g.x.count, 0., 1., "Trace number"))

    @staticmethod
    def _convert_visible_x(bounds, old, new):
        low, high = new.coordinate(old.position(bounds))
        # Margins carry no GPS values: retain their fraction of the full
        # display span instead of extrapolating unmeasured coordinates.
        old_lo,old_hi=old.bounds
        new_lo,new_hi=new.bounds
        if bounds[0] < old_lo:
            low=new_lo+(bounds[0]-old_lo)*(new_hi-new_lo)/(old_hi-old_lo)
        if bounds[1] > old_hi:
            high=new_hi+(bounds[1]-old_hi)*(new_hi-new_lo)/(old_hi-old_lo)
        if np.isclose(bounds[0], old.bounds[0], rtol=1e-10, atol=1e-10):
            low = new.bounds[0]
        if np.isclose(bounds[1], old.bounds[1], rtol=1e-10, atol=1e-10):
            high = new.bounds[1]
        if high <= low:
            low, high = new.bounds
        return low, high

    def set_distance_axis(self, enabled):
        self._prefer_distance_axis = bool(enabled)
        enabled = self._prefer_distance_axis and self.can_use_distance_axis
        if not self.can_change_horizontal_axis or enabled == self.distance_axis:
            self.horizontal_axis_changed.emit()
            return
        old = self.display_geometry
        new = replace(old, x=DistanceAxis(self._axis_distance)) if enabled else self._trace_number_geometry(old)
        self.measurement.clear()
        if self.annotation_tool:
            self.annotation_tool.clear()
        x, y = self.getViewBox().viewRange()
        self.display_geometry = new
        self.measurement.sync_completed()
        self.frame = self._overview = None
        self._axis_signature = None
        self._set_limits(new)
        self._set_range(navigate(new, (self._convert_visible_x(x, old.x, new.x), y),
                                 allow_margins=tuple(self._margin_zoom)))
        self.show_recorded_bottom(self._show_bottom)
        self._update_axes()
        self.picking_tool.reposition()
        if self.annotation_tool:
            self.annotation_tool.refresh()
        self._render()
        self.horizontal_axis_changed.emit()

    def update_track_distance(self, distance, note):
        self._remember_track_distance(distance, note)
        if self.pair is not None:
            crs = self._distance_source[1] if self._distance_source is not None else None
            self._pair_distance = paired_distance(self.pair, crs)
            if self._pair_distance is None and distance is not None:
                k = self.pair.side_index(self.profile)
                native = self.pair.rows[:, k]
                if np.all(native >= 0):
                    self._pair_distance = np.asarray(distance)[native]
        if self._initial_rsd_ratio_pending:
            current=self._ratio_for(self.getViewBox().viewRange())
            if current is not None:
                self._initial_rsd_ratio_pending=False
                self._set_ratio_target(2.,current)
                profile=self.profile
                ranges=tuple(map(tuple,self.getViewBox().viewRange()))
                QTimer.singleShot(200,lambda: self._settle_initial_ratio(profile,ranges))
        self._update_ratio()
        self._axis_signature = None
        if self.distance_axis and self.can_use_distance_axis:
            # A CRS change can change the distance calibration without changing the profile.
            self.set_distance_axis(False)
            self.set_distance_axis(True)
        else:
            self.set_distance_axis(self._prefer_distance_axis)
        self._update_axes()

    def _settle_initial_ratio(self, profile, previous_ranges):
        from shiboken6 import isValid
        if not isValid(self) or self.profile is not profile:
            return
        current_ranges=tuple(map(tuple,self.getViewBox().viewRange()))
        if not np.allclose(current_ranges,previous_ranges,rtol=1e-7,atol=1e-7):
            return
        ratio=self._ratio_for(current_ranges)
        if ratio is not None:self._set_ratio_target(2.,ratio)

    def _remember_track_distance(self, distance, note):
        self._distance, self._distance_note = distance, note
        self._axis_distance, self._axis_distance_note = distance, note
        coordinates = self.profile.coordinates if self.profile is not None else None
        if distance is None and coordinates is not None and not coordinates.horizontal_valid.all():
            crs = self._distance_source[1] if self._distance_source is not None else None
            self._axis_distance, self._axis_distance_note = display_distance_with_gaps(self.profile, crs)

    def _ratio_for(self, ranges):
        view = self.getViewBox()
        bounds = view.sceneBoundingRect()
        distance = self._pair_distance if self.pair is not None else self._distance
        if distance is None and self.pair is None:
            distance=self._axis_distance
        return profile_ratio(self.profile.modality, self.display_geometry,
                             ranges, (bounds.width(), bounds.height()), distance,
                             seismic=self.seismic_display, radar=self.radar_display,
                             bottom=self._reference_bottom)

    def _edit_ratio(self):
        if self.profile is None:
            return
        current = self._ratio_for(self.getViewBox().viewRange())
        if current is None:
            QMessageBox.information(self, "V.E", self.ratio_label.accessibleDescription())
            return
        target, accepted = QInputDialog.getDouble(self, "V.E", "Vertical exaggeration (×):",
                                                  current, .01, 1000., 3)
        if not accepted:
            return
        best_ratio = self._set_ratio_target(target, current)
        if abs(best_ratio / target - 1.) > .01:
            QMessageBox.information(self, "V.E", f"The profile limits allow approximately {best_ratio:.2f}× in this view.")

    def _set_ratio_target(self, target, current):
        geometry = self.display_geometry
        ranges = tuple(map(tuple, self.getViewBox().viewRange()))
        best, best_ratio = ranges, current
        # Prefer vertical zoom. If it reaches an edge, horizontal zoom can
        # still achieve the requested exaggeration without changing the data.
        for axis in (1, 0):
            for _ in range(16):
                if abs(best_ratio / target - 1.) < .001:
                    break
                zoom = (1., target / best_ratio) if axis == 1 else (best_ratio / target, 1.)
                candidate = navigate(geometry, best, zoom=zoom, allow_margins=tuple(self._margin_zoom))
                ratio = self._ratio_for(candidate)
                if ratio is None or abs(ratio / target - 1.) >= abs(best_ratio / target - 1.) - 1e-9:
                    break
                best, best_ratio = candidate, ratio
        self._set_range(best)
        return best_ratio

    def _update_ratio(self, *_):
        if self.profile is None:
            self.ratio_label.hide()
            return
        view = self.getViewBox()
        bounds = view.sceneBoundingRect()
        ratio = self._ratio_for(view.viewRange())
        if ratio is None:
            value = "N/A"
            if self.display_geometry is not None and self.display_geometry.side:
                description = "A complete calibrated along-track distance and slant-range scale are required."
            elif self._distance is None:
                description = "A calibrated along-track distance is required."
            else:
                description = "A valid depth scale and nonzero along-track distance are required."
        elif .01 <= ratio < 1000:
            value = f"{ratio:.2f}".rstrip("0").rstrip(".") + "×"
        else:
            value = f"{ratio:.2g}×"
        if ratio is not None:
            description = "Vertical pixels per metre divided by horizontal pixels per metre. Click to set the ratio."
            if self.pair is None and self._distance is None and self._axis_distance is not None:
                value='≈'+value
                description += ' Approximate: the horizontal scale uses adjacent measured GPS fixes in the visible interval; missing GPS is not reconstructed.'
            if self.display_geometry.side:
                description += " Horizontal metres are slant range, not corrected ground range."
            if self.profile.modality is Modality.AIRBORNE or (self.profile.modality is Modality.GPR and self.radar_display.zero_ns is None):
                description += " The vertical scale uses ice-equivalent distance from the displayed time origin."
        self.ratio_label.setAccessibleDescription(description)
        self.ratio_label.setToolTip(description)
        text = f"V.E<br><b>{value}</b>"
        if self.ratio_label.text() != text:
            self.ratio_label.setText(text)
            self.ratio_label.setAccessibleName(f"V.E {value}")
            self.ratio_label.adjustSize()
        corner = self.mapFromScene(bounds.bottomRight())
        self.ratio_label.move(max(0, corner.x() - self.ratio_label.width() - 8),
                              max(0, corner.y() - self.ratio_label.height() - 8))
        self.ratio_label.show()
        self.ratio_label.raise_()

    def viewportEvent(self, event):
        if event.type() == QEvent.Type.Leave and hasattr(self, "picking_tool"):
            self.picking_tool.eraser_cursor.hide()
        if event.type() == QEvent.Type.ToolTip:
            label = getattr(self, "ratio_label", None)
            if label is not None and label.isVisible() and label.geometry().contains(event.pos()):
                QToolTip.showText(event.globalPos(), label.accessibleDescription(), label)
                return True
        return super().viewportEvent(event)

    def clear_display_memory(self):
        self._display_states.clear()
        self._radar_states.clear()
        self.measurement.clear_session()

    @property
    def native_display_geometry(self):
        if self.can_change_horizontal_axis:
            return geometry(self.profile)
        return self.display_geometry

    def canonical_annotation(self, point):
        if not self.can_change_horizontal_axis:
            return point
        x, y = point
        return float(self.native_display_geometry.x.coordinate(self.display_geometry.x.position(x))), y

    def displayed_annotation(self, point):
        if not self.can_change_horizontal_axis:
            return point
        x, y = point
        position = self.native_display_geometry.x.position(x)
        axis = self.display_geometry.x
        row = int(np.clip(np.floor(position + .5), 0, axis.count - 1))
        return (float(axis.coordinate(position)) if axis.trace_has_position(row) else np.nan), y

    @property
    def airborne_surface_active(self):
        return self._surface_view is not None

    def instrument_viewport(self):
        """Return the viewport in effect before entering surface-relative mode."""
        if self._instrument_viewport is not None:
            return self._instrument_viewport
        x, y = self.getViewBox().viewRange()
        if self.can_change_horizontal_axis:
            x = self._convert_visible_x(x, self.display_geometry.x, self.native_display_geometry.x)
        return tuple(x), tuple(y)

    def set_airborne_surface_reference(self, reference):
        """Show the explicit per-trace surface reference, or restore instrument time."""
        current = self._surface_view.reference if self.airborne_surface_active else None
        if reference is current:
            return
        surface = None if reference is None else AirborneSurfaceView(self.profile, reference)
        g = geometry(self.profile) if surface is None else surface.geometry
        instrument = self.instrument_viewport()
        reference_axis = geometry(self.profile).x
        g = replace(g, x=self.display_geometry.x)
        x = self._convert_visible_x(instrument[0], reference_axis, g.x)
        viewport = x, instrument[1] if surface is None else g.y.bounds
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
                self._nodata_background.hide()
            else:
                self.image.setImage(previous_image, autoLevels=False, levels=self._levels)
                if previous_frame is not None:
                    self._nodata_background.setRect(QRectF(*previous_frame.rect))
                    self._nodata_background.show()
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
        self._hold_processing_contrast=False
        self._held_processing_view_range=None
        self._preserve_next_processing_contrast=False
        if (self.profile is None or p is None or self.profile.source != p.source
                or (self.pair is None) != (pair is None)):
            self._margin_zoom=[False,False]
            self._boundary_clicks=[0,0]
        self._cancel_viewport_waiters()
        self._invalidate_viewport()
        self._timer.stop()
        self._window_contrast_timer.stop()
        self.profile_reset.emit()
        self.trace_hovered.emit(None)
        self.measurement.clear()
        self.picking_tool.clear()
        if self.annotation_tool:self.annotation_tool.clear()
        if self.profile is not None:
            self._display_states[(self.profile.source,self.pair is not None)]=(self._palette,self._palette_inverse,self._brightness,self._contrast,self.seismic_display,self._auto_contrast_sample,self._window_contrast_enabled,self._window_contrast_clip)
        self._busy=True
        self._initial_rsd_ratio_pending = bool(p is not None and viewport is None and p.modality in (Modality.TRADITIONAL,Modality.CLEARVU,Modality.SIDEVU))
        try:
            self.profile=p
            self._surface_view=None
            self._instrument_viewport=None
            self._horizontal_axis_signature=None
            self.getAxis("bottom").mapping(None)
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
            self._pair_distance=None
            self._axis_distance=None
            self._axis_distance_note=""
            self._level_sample=None
            self._auto_contrast_sample=None
            self._window_contrast_enabled=False
            self._window_contrast_clip=5
            self._window_fixed_base=None
            self._distance_note=""
            if p is not None:
                from .palettes import SEISMIC_DEFAULT,RSD_DEFAULT,RADAR_DEFAULT
                radar = p.modality in (Modality.GPR,Modality.AIRBORNE)
                default=RADAR_DEFAULT if radar else SEISMIC_DEFAULT if p.modality is Modality.SEISMICS else RSD_DEFAULT
                name,inv,self._brightness,self._contrast,self.seismic_display,self._auto_contrast_sample,self._window_contrast_enabled,self._window_contrast_clip=self._display_states.get((p.source,pair is not None),(default,radar,0.,1.,SeismicDisplay(),None,p.modality is Modality.SIDEVU and self._auto_contrast_enabled,5))
                self._window_contrast_enabled = self._window_contrast_enabled and self._auto_contrast_enabled
                if self._palette_locked:
                    self._brightness,self._contrast=self._locked_adjustment
                self.set_palette(name,inv)
                self._distance_source=(p,p.coordinates.crs if p.coordinates else None)
                self._remember_track_distance(*cumulative_distance(p))
            self.pair=pair
            if pair is not None:
                self._pair_distance = paired_distance(pair, self._distance_source[1])
                if self._pair_distance is None and self._distance is not None:
                    native = pair.rows[:, pair.side_index(p)]
                    if np.all(native >= 0):
                        self._pair_distance = np.asarray(self._distance)[native]
            if self._preview_cache.profile is not p or self._preview_cache.stack != processing:
                self._preview_cache.clear()
            self.processing=processing
            self.frame=None
            self.display_geometry=None if p is None else (pair.geometry if pair is not None else geometry(p))
            if self.can_change_horizontal_axis:
                native_x = self.display_geometry.x
                self.display_geometry = self._trace_number_geometry(self.display_geometry)
                if self._prefer_distance_axis and self.can_use_distance_axis:
                    self.display_geometry = replace(self.display_geometry, x=DistanceAxis(self._axis_distance))
                if viewport is not None:
                    viewport = (self._convert_visible_x(viewport[0], native_x, self.display_geometry.x), viewport[1])
            self.measurement.sync_completed()
            self.show_recorded_bottom(self._show_bottom)
            if self.value_notice is not None:self.value_notice.setText("");self.value_notice.setToolTip("")
            if p is None:
                self.image.clear()
                self._nodata_background.hide()
                self.setLabel("bottom","")
                self.setLabel("left","")
                self._update_axes()
                self._base_notice="No decoded profile. Inspection does not import channels."
                if self.notice is not None:self.notice.setToolTip("")
                self.horizontal_axis_changed.emit()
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
            initial=pair.frame(processing=processing) if pair is not None else render_frame(p,g,processing=self.processing,preview_cache=self._preview_cache,stable_bins=True)
            self._level_sample=initial.data if self._auto_contrast_sample is None else self._auto_contrast_sample
            self._recalculate_levels()
            if self._window_contrast_enabled:
                self._window_fixed_base=self._base_levels
            self._overview = initial
            self.frame = initial
            self._paint(initial)
            if viewport is not None:
                for axis,(lo,hi) in enumerate(g.bounds):
                    a,b=viewport[axis]
                    if np.isfinite([a,b]).all() and b-a > (hi-lo)*(1+1e-9):
                        self._margin_zoom[axis]=True
            self._set_limits(g)
            self._set_range(g.bounds if viewport is None else navigate(g,viewport,allow_margins=tuple(self._margin_zoom)))
            if viewport is None and p.modality in (Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU):
                current = self._ratio_for(self.getViewBox().viewRange())
                if current is not None:
                    self._initial_rsd_ratio_pending=False
                    self._set_ratio_target(2., current)
        finally:
            self._busy=False
            if p is None and self.notice is not None:
                self.notice.setText(self._base_notice.lstrip(" |"))
        if p is not None:
            self._render()
            self._queue_window_contrast()
        self.horizontal_axis_changed.emit()

    def auto_contrast(self):
        if self._palette_locked:return
        self._hold_processing_contrast=False
        self._held_processing_view_range=None
        if self.frame is not None:
            flat=self.frame.data.ravel()
            self._auto_contrast_sample=flat[::max(1,int(np.ceil(flat.size/65536)))].copy()
            self._level_sample=self._auto_contrast_sample
            self._recalculate_levels()
            if self._window_contrast_enabled:
                self._window_fixed_base=self._base_levels
            self._render()
            self._queue_window_contrast()

    def set_processing(self,processing):
        if self.processing != processing:
            self._cancel_viewport_waiters()
        self._invalidate_viewport()
        changed = self.processing != processing
        if changed:
            self._hold_processing_contrast=bool(self._preserve_next_processing_contrast)
            self._held_processing_view_range=tuple(tuple(r) for r in self.getViewBox().viewRange()) if self._hold_processing_contrast else None
            if self._hold_processing_contrast:self._window_contrast_timer.stop()
            if self.picking_tool.mode == "smart":
                self.picking_tool.clear()
            self._preview_cache.clear()
        self._overview = None
        self.processing=processing
        if self.profile is not None:
            if changed and self._use_async_viewport():
                self.frame=None
                self.image.clear()
                self._nodata_background.hide()
            if changed and self._auto_contrast_enabled and not self._hold_processing_contrast:
                frame = self._frame_for(self.getViewBox().viewRange())
                if frame is not None:
                    self._auto_contrast_sample = None
                    self._level_sample = frame.data
                    self._recalculate_levels()
                    if self._window_contrast_enabled:
                        self._window_fixed_base=self._base_levels
                    if self._use_async_viewport():
                        self._display_frame(frame)
            self._render()
            self._queue_window_contrast()

    def _set_range(self,ranges):
        self.getViewBox().setRange(xRange=ranges[0],yRange=ranges[1],
                                   padding=0,disableAutoRange=True)

    def _set_limits(self, g):
        (xl,xh),(yl,yh)=g.bounds
        xs,ys=xh-xl,yh-yl
        xm,ym=(7.5*xs if self._margin_zoom[0] else 0),(7.5*ys if self._margin_zoom[1] else 0)
        self.getViewBox().setLimits(xMin=xl-xm,xMax=xh+xm,yMin=yl-ym,yMax=yh+ym,
                                    minXRange=g.x.step,minYRange=g.y.step,
                                    maxXRange=16*xs if xm else xs,maxYRange=16*ys if ym else ys)

    def reset_view(self):
        if self.display_geometry is not None:
            self._margin_zoom=[False,False]
            self._boundary_clicks=[0,0]
            self._set_limits(self.display_geometry)
            self._set_range(self.display_geometry.bounds)
            self._render()

    def at_full_extent(self, axis):
        if self.display_geometry is None:
            return False
        lo,hi=self.display_geometry.bounds[axis]
        a,b=self.getViewBox().viewRange()[axis]
        return b-a >= (hi-lo)*(1-1e-9)

    def _reset_boundary_clicks(self, *_):
        if self.display_geometry is not None:
            for axis in (0,1):
                if not self._margin_zoom[axis] and not self.at_full_extent(axis):
                    self._boundary_clicks[axis]=0

    def shrink_screen_axis(self, axis):
        """Two presses at the full-data boundary unlock optional margins."""
        if self.display_geometry is None or axis not in (0,1):
            return
        if not self.at_full_extent(axis):
            self._boundary_clicks[axis]=0
        elif not self._margin_zoom[axis]:
            self._boundary_clicks[axis]+=1
            if self._boundary_clicks[axis] < 2:
                return
            self._margin_zoom[axis]=True
            self._set_limits(self.display_geometry)
        zoom=(.8,1.) if axis==0 else (1.,.8)
        self.move(zoom=zoom)

    def move(self,pan=(0.,0.),zoom=(1.,1.)):
        if self.display_geometry is not None:
            self._set_range(navigate(self.display_geometry,self.getViewBox().viewRange(),pan=pan,zoom=zoom,allow_margins=tuple(self._margin_zoom)))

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
        proposed=navigate(self.display_geometry,current,zoom=zoom,allow_margins=tuple(self._margin_zoom))
        width=proposed[axis][1]-proposed[axis][0]
        pan=[0.,0.]
        pan[axis]=(fraction-.5)*(1-width/(hi-lo))
        self._set_range(navigate(self.display_geometry,current,pan=pan,zoom=zoom,allow_margins=tuple(self._margin_zoom)))

    def keyPressEvent(self,event):
        key=event.key()
        if (self.picking_tool.mode == "gap" and not event.modifiers() &
                (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier)):
            if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
                self.picking_tool.resize_eraser(5)
                event.accept(); return
            if key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore):
                self.picking_tool.resize_eraser(-5)
                event.accept(); return
        if key in (Qt.Key.Key_Return,Qt.Key.Key_Enter):
            self._apply_smart_single_click()
        if key in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and self.picking_tool.accept():
            event.accept(); return
        if key==Qt.Key.Key_Escape:
            if self._intensity_selecting:
                self.cancel_intensity_selection();event.accept();return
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
        if event.button()==Qt.MouseButton.LeftButton:
            self._ignore_picking_double_release=False
            # A separate click, as opposed to Qt's double-click event,
            # commits any pending single-click edit first.
            self._apply_smart_single_click()
            if self.picking_tool.mode=='smart' and self.picking_tool.busy:
                event.accept();return
        if self._intensity_selecting and event.button() == Qt.MouseButton.LeftButton:
            pos=event.position().toPoint()
            if self.getViewBox().sceneBoundingRect().contains(self.mapToScene(pos)):
                self._intensity_origin=pos
                self._intensity_rubber.setGeometry(QRect(pos,pos));self._intensity_rubber.show()
            event.accept();return
        if (self.picking_tool.mode == "gap" and event.button() == Qt.MouseButton.LeftButton
                and self.picking_tool.begin_erase(event.position().toPoint())):
            event.accept();return
        if self.annotation_tool and self.annotation_tool.press(event):event.accept();return
        if self.measurement.begin_drag(event):event.accept();return
        position = event.position().toPoint()
        if (event.button() == Qt.MouseButton.LeftButton and self.display_geometry is not None
                and self.getViewBox().sceneBoundingRect().contains(self.mapToScene(position))):
            self._pan_start = self._pan_last = position
            self._pan_timer.start()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self.picking_tool.mode == "gap":
            position=event.position().toPoint()
            if self.picking_tool._erase_last is not None and event.buttons() & Qt.MouseButton.LeftButton:
                self.picking_tool.move_erase(position)
                event.accept();return
            self.picking_tool.eraser_hover(position)
        if self._intensity_selecting and self._intensity_origin is not None:
            self._intensity_rubber.setGeometry(QRect(self._intensity_origin,event.position().toPoint()).normalized())
            event.accept();return
        if self.measurement.move_drag(event):event.accept();return
        if self._pan_start is not None and event.buttons() & Qt.MouseButton.LeftButton:
            position = event.position().toPoint()
            if (not self._panning and self._pan_timer.elapsed() >= self.PAN_HOLD_MS
                    and (position - self._pan_start).manhattanLength() >= QApplication.startDragDistance()):
                self._panning = True
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            if self._panning:
                view = self.getViewBox()
                previous = view.mapSceneToView(self.mapToScene(self._pan_last))
                current = view.mapSceneToView(self.mapToScene(position))
                delta = previous - current
                ranges = view.viewRange()
                self._set_range(tuple((lo + shift, hi + shift)
                                      for (lo, hi), shift in zip(ranges, (delta.x(), delta.y()))))
                self._pan_last = position
            event.accept()
            return
        if self.annotation_tool and self.annotation_tool.move(event):event.accept();return
        self._update_picking_cursor(event.position().toPoint())
        self.measurement.hover(event)
        super().mouseMoveEvent(event)

    def _update_picking_cursor(self, position):
        if self.picking_tool.mode not in ('manual','smart') or self._panning:
            return
        scene=self.mapToScene(position)
        view=self.getViewBox()
        valid=False
        if (self.viewport().rect().contains(position) and view.sceneBoundingRect().contains(scene)
                and self.profile is not None and self.display_geometry is not None):
            point=view.mapSceneToView(scene)
            try:
                sample=native_value(self.profile,self.display_geometry,point.x(),point.y())
                if sample is not None:
                    from echodzpro.picking.unified import native_pick
                    native_pick(self.profile,*sample[:2])
                    valid=True
            except (ValueError,TypeError,IndexError,RuntimeError):
                pass
        if valid:self.viewport().setCursor(Qt.CursorShape.CrossCursor)
        else:self.viewport().unsetCursor()

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self._ignore_picking_double_release:
            self._ignore_picking_double_release=False
            self._finish_pan();event.accept();return
        if (event.button()==Qt.MouseButton.LeftButton and self.picking_tool.mode=='smart'
                and self.picking_tool.busy):
            self._finish_pan();event.accept();return
        if self._intensity_selecting and event.button() == Qt.MouseButton.LeftButton:
            self._finish_intensity_selection(event.position().toPoint());event.accept();return
        if (self.picking_tool.mode == "gap" and self.picking_tool._erase_last is not None
                and event.button() == Qt.MouseButton.LeftButton):
            self.picking_tool.end_erase(event.position().toPoint())
            event.accept();return
        if self.measurement.end_drag(event):event.accept();return
        if self._pan_start is not None and event.button() == Qt.MouseButton.LeftButton:
            position, panning = self._pan_start, self._panning
            self._finish_pan()
            if not panning:
                view = self.getViewBox()
                point = view.mapSceneToView(self.mapToScene(position))
                if self.picking_tool.mode is not None:
                    if self.picking_tool.mode=='smart' and self.picking_tool.pending is not None:
                        self._smart_single_click=(point.x(),point.y(),self.picking_tool.context,self.picking_tool.pending,self.profile)
                        self._smart_click_timer.start(QApplication.doubleClickInterval())
                    else:self.picking_tool.select(point.x(), point.y())
                elif self.measurement.mode is not None:
                    self.measurement.select(point.x(), point.y())
            event.accept()
            return
        if self.annotation_tool and self.annotation_tool.release(event):event.accept();return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self,event):
        tool=self.picking_tool
        position=event.position().toPoint()
        if (event.button()==Qt.MouseButton.LeftButton and tool.mode in ('manual','smart')
                and self.getViewBox().sceneBoundingRect().contains(self.mapToScene(position))):
            self._cancel_smart_single_click()
            self._finish_pan()
            self._ignore_picking_double_release=True
            if not tool.busy:
                if tool.mode=='manual' or tool.pending is None:
                    point=self.getViewBox().mapSceneToView(self.mapToScene(position))
                    tool.select(point.x(),point.y())
                tool.accept()
            event.accept();return
        super().mouseDoubleClickEvent(event)

    def _cancel_smart_single_click(self):
        self._smart_click_timer.stop()
        self._smart_single_click=None

    def _apply_smart_single_click(self):
        pending=self._smart_single_click
        self._cancel_smart_single_click()
        if pending is None:return
        x,y,context,preview,profile=pending
        tool=self.picking_tool
        if (tool.mode=='smart' and not tool.busy and tool.pending is preview and self.profile is profile
                and tool.context is not None and context is not None and tool.context[:2]==context[:2]):
            tool.select(x,y)

    def _finish_pan(self):
        self._pan_start = self._pan_last = None
        was_panning = self._panning
        if was_panning:
            self.viewport().unsetCursor()
        self._panning = False
        if was_panning:
            self._update_picking_cursor(self.viewport().mapFromGlobal(QCursor.pos()))
            self._queue_window_contrast()
        self._finish_viewport_waiters()

    def stop(self):
        self._timer.stop()
        self._window_contrast_timer.stop()
        self.profile_reset.emit()
        self.trace_hovered.emit(None)
        self.measurement.clear()
        self.measurement.clear_session()
        self.picking_tool.stop()
