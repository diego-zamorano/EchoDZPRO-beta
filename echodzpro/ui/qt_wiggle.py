"""Non-modal trace wiggle inspector using the current visible processing."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, Qt, QThread, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QSpinBox,
                               QVBoxLayout)
from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.domain import Modality
from .viewer import geometry, sample_grid, TracePreviewCache


def trace_samples(profile, stack, trace, *, token=None):
    """Return the same calibrated display-grid samples as the main viewer.

    Coordinates on variable-range sonars are sampled on the display range grid.
    Missing samples remain NaN. Trace is a zero-based position, not a record ID.
    """
    token = token or CancellationToken()
    if not 0 <= trace < profile.shape[1]:
        raise ValueError('Trace number is outside the profile.')
    from echodzpro import migration
    from echodzpro.processing import Operation
    if stack is not None:
        stack.validate_profile(profile)
        if any(layer.visible and (layer.operation in migration.PARAMS or layer.operation is Operation.AIRBORNE_MIGRATION) for layer in stack.layers):
            raise ValueError('Wiggle for live migration is unavailable. Export the migrated layer first.')
        if stack.radar_grid and np.prod(profile.shape) > 8_000_000:
            raise ValueError('Visible radar processing exceeds the wiggle memory budget. Export the processed layer first.')
    g = geometry(profile)
    axis = g.x if g.side else g.y
    if axis.count > 200_000:
        raise ValueError('The native display grid exceeds the wiggle memory budget.')
    si = np.arange(axis.count,dtype=np.intp)
    values = sample_grid(profile,g,si,np.array([trace],dtype=np.intp),processing=stack,
                         preview_cache=TracePreviewCache(max_bytes=64*1024**2),check=token.check)[:,0]
    token.check()
    y=axis.origin+si*axis.step
    if g.port:
        # Make the acoustic coordinate positive and increasing for a native ping.
        y=-y[::-1]; values=values[::-1]
    return np.asarray(values), y, axis.label


class WiggleWorker(QThread):
    def __init__(self,profile,stack,trace,parent):
        super().__init__(parent); self.profile=profile; self.stack=stack; self.trace=trace
        self.token=CancellationToken(); self.result=None; self.error=None
    def run(self):
        try: self.result=trace_samples(self.profile,self.stack,self.trace,token=self.token)
        except Exception as exc: self.error=exc


class WiggleDialog(QDialog):
    """Trace selector and live mouse-following, without changing the profile."""
    def __init__(self,window):
        super().__init__(window,Qt.WindowType.Tool)
        self.window=window; self.worker=None; self.pending=None; self._closing=False
        self.profile=window.session.active.profile
        self._active_profile=self.profile; self._requested_stack=None
        window.installEventFilter(self)
        self.setWindowTitle('Trace Wiggle'); self.resize(540,650)
        layout=QVBoxLayout(self); controls=QHBoxLayout()
        self.trace=QSpinBox(); self.trace.setRange(1,self.profile.shape[1]); self.trace.setValue(1)
        self.follow=QCheckBox('Follow mouse'); self.follow.setChecked(False)
        controls.addWidget(QLabel('Trace number:')); controls.addWidget(self.trace); controls.addWidget(self.follow); controls.addStretch()
        layout.addLayout(controls)
        ranges=QHBoxLayout(); ranges.addWidget(QLabel('Vertical range:'))
        self.range_mode=QComboBox(); self.range_mode.addItems(['Full trace','Match profile zoom'])
        ranges.addWidget(self.range_mode); ranges.addStretch(); layout.addLayout(ranges)
        self.graph=pg.PlotWidget(background='w'); self.graph.showGrid(x=True,y=True,alpha=.22)
        self.graph.setLabel('bottom','Amplitude (source units)'); self.graph.getViewBox().invertY(True)
        self._wiggle_values=None; self._wiggle_coordinates=None
        self.graph.getViewBox().sigYRangeChanged.connect(self._fit_amplitude)
        self.marker=pg.InfiniteLine(angle=0, movable=False, pen=pg.mkPen('#d12a28',width=2))
        self.graph.addItem(self.marker,ignoreBounds=True); self.marker.hide()
        self.marker_info=QLabel('Cursor: outside profile'); layout.addWidget(self.marker_info)
        self._marker_position=None
        layout.addWidget(self.graph,1)
        self.info=QLabel('Visible processing; gaps remain blank. Select a trace or enable Follow mouse.')
        self.info.setWordWrap(True); layout.addWidget(self.info)
        self.timer=QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(160); self.timer.timeout.connect(self._launch)
        self.trace.valueChanged.connect(self._number_changed)
        window.plot.trace_hovered.connect(self._hovered)
        self.range_mode.currentIndexChanged.connect(self._range_mode_changed)
        window.plot.getViewBox().sigRangeChanged.connect(self._profile_range_changed)
        self.cursor_proxy=pg.SignalProxy(window.plot.scene().sigMouseMoved,rateLimit=40,slot=self._cursor_from_scene)
        self.sync_timer=QTimer(self); self.sync_timer.setInterval(500); self.sync_timer.timeout.connect(self._sync_profile)
        self.sync_timer.start()
        self._request(self.profile,0)

    def _active_entry(self, profile):
        session=self.window.session
        for entry in session.entries:
            if entry.profile is profile: return entry
        return session.active if session.active is not None and session.active.profile is profile else None

    def _sync_profile(self):
        active=self.window.session.active
        if active is None:
            self.info.setText('No active profile.'); self.graph.clear(); return
        if active.profile is not self._active_profile:
            self._active_profile=active.profile; self.profile=active.profile
            self.trace.blockSignals(True); self.trace.setRange(1,self.profile.shape[1]); self.trace.setValue(1); self.trace.blockSignals(False)
            self._request(self.profile,0); return
        entry=self._active_entry(self.profile)
        if entry is not None and entry.processing is not self._requested_stack:
            self._request(self.profile,self.trace.value()-1)

    def _number_changed(self,value):
        if self.window.session.active is None: return
        p=self.window.session.active.profile
        self.profile=p
        if self.range_mode.currentIndex()==1:self._sync_visible_range()
        self._request(p,value-1)

    def _hovered(self,hit):
        if not self.isVisible() or not self.follow.isChecked() or hit is None:return
        profile,j=hit
        if not 0<=j<profile.shape[1]:return
        entry=self._active_entry(profile)
        if profile is self.profile and j+1==self.trace.value() and entry is not None and entry.processing is self._requested_stack:
            return
        self.profile=profile
        self.trace.blockSignals(True); self.trace.setRange(1,profile.shape[1]); self.trace.setValue(j+1); self.trace.blockSignals(False)
        if self.range_mode.currentIndex()==1:self._sync_visible_range()
        self._request(profile,j)

    def _sample_coordinate(self, value, trace):
        """Convert the main plot's sample coordinate to this trace's wiggle axis."""
        plot=self.window.plot
        surface=getattr(plot,'_surface_view',None)
        if surface is not None:
            if self.profile is not plot.profile: return None
            offset=surface.relative_time(trace,0.)
            return float(value-offset) if np.isfinite(offset) else None
        g=plot.display_geometry
        if g is None: return None
        return abs(float(value)) if g.side else float(value)

    def _cursor_from_scene(self,event):
        plot=self.window.plot; vb=plot.getViewBox(); point=event[0]
        if not self.isVisible() or not vb.sceneBoundingRect().contains(point) or plot.display_geometry is None:
            self._set_marker(None); return
        xy=vb.mapSceneToView(point)
        from .map_model import trace_at_cursor
        hit=trace_at_cursor(plot.display_geometry,xy.x(),xy.y(),plot.pair,plot.profile)
        if hit is None or hit[0] is not self.profile:
            self._set_marker(None); return
        axis_value=xy.x() if plot.display_geometry.side else xy.y()
        self._set_marker(self._sample_coordinate(axis_value,hit[1]))

    def _set_marker(self,value):
        if value is None or not np.isfinite(value):
            self._marker_position=None; self.marker.hide(); self.marker_info.setText('Cursor: outside profile'); return
        self._marker_position=float(value); self.marker.setValue(value); self.marker.show()
        self.marker_info.setText(f'Cursor: {value:.6g} ({self.graph.plotItem.getAxis("left").labelText})')

    def _range_mode_changed(self,index):
        if index==0:
            self.graph.getViewBox().enableAutoRange(axis='y',enable=True)
            self._fit_amplitude()
        else:
            self._sync_visible_range()

    def _profile_range_changed(self,*_):
        if self.range_mode.currentIndex()==1: self._sync_visible_range()

    def _sync_visible_range(self):
        plot=self.window.plot; g=plot.display_geometry
        if g is None: return
        x,y=plot.getViewBox().viewRange()
        if g.side:
            port=geometry(self.profile).port
            low,high=sorted(x)
            low,high=(low,min(high,0.)) if port else (max(low,0.),high)
            if low>=high: return
            limits=sorted((abs(low),abs(high)))
        else:
            trace=self.trace.value()-1
            limits=[self._sample_coordinate(value,trace) for value in y]
            if any(value is None for value in limits): return
            limits.sort()
        if np.isfinite(limits).all() and limits[0]<limits[1]:
            self.graph.setYRange(*limits,padding=0)

    def _fit_amplitude(self,*_):
        """Fit only the horizontal display range; never rescale the samples."""
        if self._wiggle_values is None:return
        values=self._wiggle_values; coordinates=self._wiggle_coordinates
        valid=np.isfinite(values)&np.isfinite(coordinates)
        if self.range_mode.currentIndex()==1:
            lo,hi=sorted(self.graph.getViewBox().viewRange()[1])
            valid &= (coordinates>=lo)&(coordinates<=hi)
        if not np.any(valid):return
        low=float(np.min(values[valid])); high=float(np.max(values[valid]))
        if low==high:
            margin=max(1.,abs(low)*.05)
        else:
            margin=(high-low)*.03
        if np.isfinite([low-margin,high+margin]).all():
            self.graph.setXRange(low-margin,high+margin,padding=0)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'graph'):self._fit_amplitude()

    def _request(self,profile,j):
        entry=self._active_entry(profile)
        if entry is None:
            self.info.setText('The profile is no longer in the project.'); return
        self._requested_stack=entry.processing
        self.pending=(profile,entry.processing,j)
        if self.worker is not None and self.worker.isRunning():
            self.worker.token.cancel()
        self.timer.start()

    def _launch(self):
        if self._closing or self.pending is None:return
        if self.worker is not None:
            self.timer.start(); return
        profile,stack,j=self.pending; self.pending=None
        self.worker=WiggleWorker(profile,stack,j,self)
        self.worker.finished.connect(self._finished)
        self.info.setText('Calculating visible trace…')
        self.worker.start()

    def _finished(self):
        worker=self.worker; self.worker=None
        if self._closing:
            worker.deleteLater(); self.close(); return
        if self.pending is not None:
            worker.deleteLater(); self.timer.start(0); return
        if worker.error:
            if not isinstance(worker.error,Cancelled):self.info.setText(str(worker.error))
        elif worker.result is not None:
            values,y,label=worker.result
            self._wiggle_values=np.asarray(values); self._wiggle_coordinates=np.asarray(y)
            self.graph.clear(); self.graph.setLabel('left',label)
            self.graph.plot(values,y,pen=pg.mkPen('#1266a8',width=1.4),connect='finite')
            self.graph.addItem(self.marker,ignoreBounds=True)
            self._set_marker(self._marker_position)
            if self.range_mode.currentIndex()==1:self._sync_visible_range()
            self._fit_amplitude()
            unit=worker.profile.amplitude_unit
            self.graph.setLabel('bottom',f'Amplitude ({unit})')
            count=int(np.isfinite(values).sum())
            self.info.setText(f'Trace {worker.trace+1} | {count:,} valid display samples | Visible processing; gaps remain blank.')
        worker.deleteLater()

    def eventFilter(self, watched, event):
        if watched is self.window and event.type()==QEvent.Type.Close and self.worker is not None and self.worker.isRunning():
            self._closing=True; self.worker.token.cancel(); event.ignore(); return True
        return super().eventFilter(watched,event)

    def closeEvent(self,event):
        self.timer.stop(); self.sync_timer.stop(); self.pending=None
        if self.worker is not None and self.worker.isRunning():
            self._closing=True; self.worker.token.cancel(); event.ignore(); return
        self.window.removeEventFilter(self)
        try:self.window.plot.trace_hovered.disconnect(self._hovered)
        except (RuntimeError,TypeError):pass
        try:self.window.plot.getViewBox().sigRangeChanged.disconnect(self._profile_range_changed)
        except (RuntimeError,TypeError):pass
        self.cursor_proxy.disconnect()
        super().closeEvent(event)


def show_wiggle(window):
    if window.session.active is None: return
    dialog=getattr(window,'_wiggle_dialog',None)
    if dialog is None or not dialog.isVisible():
        dialog=WiggleDialog(window); window._wiggle_dialog=dialog
    dialog.show(); dialog.raise_(); dialog.activateWindow()
