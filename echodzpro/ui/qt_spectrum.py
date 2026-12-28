"""Nonmodal spectrum inspector with optional interactive profile ROI."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QEvent, QRect, Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel,
    QProgressBar, QPushButton, QRubberBand, QSpinBox, QVBoxLayout)
from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.spectrum import analyse

class SpectrumWorker(QThread):
    progress = Signal(int)
    def __init__(self, profile, stack, samples, traces, trace_mask, parent):
        super().__init__(parent)
        self.profile,self.stack,self.samples,self.traces=profile,stack,samples,traces
        self.trace_mask=trace_mask
        self.token=CancellationToken(); self.result=None; self.error=None
    def run(self):
        try:
            self.result=analyse(self.profile,self.stack,samples=self.samples,traces=self.traces,
                trace_mask=self.trace_mask,token=self.token,progress=lambda done,total:self.progress.emit(int(100*done/total)))
        except Exception as exc:
            self.error=exc

class SpectrumDialog(QDialog):
    def __init__(self,window):
        super().__init__(window)
        self.window=window
        window.installEventFilter(self)
        self.profile=window.session.active.profile
        self.stack=window.session.active.processing
        self.profile_plot=window.plot
        self.setWindowTitle('Frequency Spectrum')

        self.resize(760,500)
        self.worker=None; self.roi=None; self.last_result=None; self.last_context=None
        self._drawing=False; self._draw_origin=None; self._pending_live=False; self._revision=0
        self._old_cursor=None; self._cursor_was_set=False
        self._selection_timer=QTimer(self); self._selection_timer.setSingleShot(True)
        self._selection_timer.setInterval(250); self._selection_timer.timeout.connect(self._run_live)
        self._sync_timer=QTimer(self); self._sync_timer.setInterval(500)
        self._sync_timer.timeout.connect(self._sync_context); self._sync_timer.start()
        self._rubber=QRubberBand(QRubberBand.Shape.Rectangle,self.profile_plot.viewport())
        layout=QVBoxLayout(self); top=QHBoxLayout()
        self.scope=QComboBox(); self.scope.addItems(['Full profile','Current viewport','Selection','Single trace'])
        self.source=QComboBox(); self.source.addItems(['Visible processing','Original'])
        self.trace_number=QSpinBox(); self.trace_number.setRange(1,self.profile.shape[1]); self.trace_number.setPrefix('Trace '); self.trace_number.hide()
        self.log_scale=QCheckBox('Log intensity'); self.log_scale.setToolTip('Logarithmic power spectral density; zero values are omitted.')
        self.draw_button=QPushButton('Draw selection'); self.draw_button.hide()
        self.run_button=QPushButton('Calculate'); self.cancel=QPushButton('Cancel'); self.cancel.setEnabled(False)
        for widget in (QLabel('Range:'),self.scope,self.trace_number,self.draw_button,QLabel('Data:'),self.source,self.log_scale,self.run_button,self.cancel): top.addWidget(widget)
        layout.addLayout(top)
        self.graph=pg.PlotWidget(background='w'); self.graph.showGrid(x=True,y=True,alpha=.25)
        self.graph.setLabel('left','Power spectral density (source units²/Hz)')
        layout.addWidget(self.graph,1)
        from .qt_spectrum_controls import SpectrumControls
        self.controls=SpectrumControls(self,layout)
        self.cursor_info=QLabel('Move over the graph to inspect frequency and power.')
        layout.addWidget(self.cursor_info)
        self._cursor_proxy=pg.SignalProxy(self.graph.scene().sigMouseMoved,rateLimit=25,slot=self._graph_hover)
        self.info=QLabel('Hann windows, 50% overlap; incomplete windows excluded. Selection: drag the rectangle on the profile.')
        self.info.setWordWrap(True); layout.addWidget(self.info)
        self.progress=QProgressBar(); self.progress.setRange(0,100); layout.addWidget(self.progress)
        self.scope.currentIndexChanged.connect(self._scope_changed)
        self.source.currentIndexChanged.connect(self._source_changed)
        self.trace_number.valueChanged.connect(self._trace_changed)
        self.draw_button.clicked.connect(self._start_drawing)
        self.run_button.clicked.connect(self.calculate); self.cancel.clicked.connect(self._cancel)

    def _invalidate_result(self):
        self.last_result=None; self.last_context=None
        self.controls.update_result(None)

    def _sync_context(self):
        if not self.isVisible() or self.last_result is None:return
        active=self.window.session.active
        if active is None or active.profile is not self.profile:
            self._invalidate_result(); self.graph.clear()
            self.info.setText('The active profile changed. Close and reopen the spectrum window.'); return
        if self.controls.result_stack is not None and active.processing is not self.controls.result_stack:
            if self.scope.currentIndex()==2 and self.roi is not None:self._queue_live()
            else:
                self._invalidate_result(); self.graph.clear()
                self.info.setText('Visible processing changed. Calculate the spectrum again.')

    def _graph_hover(self, event):
        point=event[0]
        if not self.graph.plotItem.vb.sceneBoundingRect().contains(point):
            return
        value=self.graph.plotItem.vb.mapSceneToView(point)
        power=10**value.y() if self.log_scale.isChecked() else value.y()
        if np.isfinite(power):
            self.cursor_info.setText(f'Frequency: {value.x():.6g}    PSD: {power:.6g}')

    def _scope_changed(self):
        self._invalidate_result()
        self._revision+=1; self._pending_live=False; self._selection_timer.stop()
        if self.worker is not None and self.worker.isRunning():self.worker.token.cancel()
        self._stop_drawing()
        self.trace_number.setVisible(self.scope.currentIndex()==3)
        self.draw_button.setVisible(self.scope.currentIndex()==2)
        if self.roi is not None:
            self.profile_plot.removeItem(self.roi); self.roi=None
        if self.scope.currentIndex()==2:
            self._start_drawing()

    def _source_changed(self):
        if self.scope.currentIndex()==2 and self.roi is not None:
            self._queue_live()
        else:
            self._invalidate_result(); self._revision+=1
            if self.worker is not None and self.worker.isRunning():self.worker.token.cancel()

    def _trace_changed(self,*_):
        if self.scope.currentIndex()==3:
            self._invalidate_result(); self._revision+=1
            if self.worker is not None and self.worker.isRunning():self.worker.token.cancel()

    def _start_drawing(self):
        if self.scope.currentIndex()!=2:return
        self._stop_drawing()
        self._drawing=True
        viewport=self.profile_plot.viewport()
        self._cursor_was_set=viewport.testAttribute(Qt.WidgetAttribute.WA_SetCursor)
        self._old_cursor=viewport.cursor()
        viewport.installEventFilter(self)
        viewport.setCursor(Qt.CursorShape.CrossCursor)
        self.info.setText('Drag a rectangle directly on the profile. Move its corners to update the spectrum.')

    def _stop_drawing(self):
        was_drawing=self._drawing
        self._drawing=False; self._draw_origin=None; self._rubber.hide()
        viewport=self.profile_plot.viewport()
        viewport.removeEventFilter(self)
        if was_drawing:
            if self._cursor_was_set:viewport.setCursor(self._old_cursor)
            else:viewport.unsetCursor()
        self._old_cursor=None; self._cursor_was_set=False

    def _set_selection(self,first,last):
        """Create a four-corner editable rectangle in profile data coordinates."""
        x0,x1=sorted((first.x(),last.x())); y0,y1=sorted((first.y(),last.y()))
        if x0==x1 or y0==y1:return
        if self.roi is not None:self.profile_plot.removeItem(self.roi)
        self.roi=pg.RectROI([x0,y0],[x1-x0,y1-y0],pen=pg.mkPen('#00d8ff',width=2),removable=False)
        # RectROI includes the upper-right handle; add the other three.
        for position,center in (([0,0],[1,1]),([1,0],[0,1]),([0,1],[1,0])):
            self.roi.addScaleHandle(position,center)
        self.roi.setZValue(1000); self.profile_plot.addItem(self.roi)
        self.roi.sigRegionChanged.connect(self._queue_live)
        self._queue_live()

    def _queue_live(self,*_):
        if self.scope.currentIndex()!=2 or self.roi is None:return
        self._revision+=1; self._invalidate_result(); self._pending_live=True
        if self.worker is not None and self.worker.isRunning():self.worker.token.cancel()
        self.info.setText('Selection changed; calculating spectrum...')
        self._selection_timer.start()

    def _run_live(self):
        if not self._pending_live or self.scope.currentIndex()!=2:return
        if self.worker is not None:return
        self._pending_live=False; self.calculate()

    def _bounds(self):
        if self.scope.currentIndex()==0:
            return (0,self.profile.shape[0]),(0,self.profile.shape[1])
        if self.scope.currentIndex()==3:
            j=self.trace_number.value()-1
            return (0,self.profile.shape[0]),(j,j+1)
        if getattr(self.profile_plot,'_surface_view',None) is not None:
            raise ValueError('Viewport/selection spectrum is unavailable in surface-relative time. Switch to instrument time first.')
        if self.scope.currentIndex()==1:
            x,y=self.profile_plot.getViewBox().viewRange()
        else:
            if self.roi is None:raise ValueError('Draw a selection on the profile first.')
            pos,size=self.roi.pos(),self.roi.size()
            x=sorted((float(pos.x()),float(pos.x()+size.x())))
            y=sorted((float(pos.y()),float(pos.y()+size.y())))
        g=self.profile_plot.display_geometry
        tx=g.x.window(tuple(x)); sy=g.y.window(tuple(y))
        if tx is None or sy is None: raise ValueError('The selected area is outside the profile.')
        return sy,tx

    def calculate(self):
        if self.worker is not None:
            self._revision+=1; self._pending_live=True
            self.worker.token.cancel(); return
        if self.window.session.active is None or self.window.session.active.profile is not self.profile:
            self.info.setText('The active profile changed. Close and reopen the spectrum window.')
            return
        try:
            samples,traces=self._bounds()
            stack=self.window.session.active.processing if self.source.currentIndex()==0 else None
            from .viewer import DistanceAxis
            axis=self.profile_plot.display_geometry.x
            trace_mask=None
            if self.scope.currentIndex() in (1,2) and isinstance(axis,DistanceAxis):
                trace_mask=axis.valid.copy()
                trace_mask[axis.last_fix+1:]=False
            self.worker=SpectrumWorker(self.profile,stack,samples,traces,trace_mask,self)
            self.worker.revision=self._revision
            self.worker.context={
                'file':str(getattr(self.window.session.active,'path','')),
                'source_stream':self.profile.source.stream,
                'source_sha256':self.profile.source.sha256,
                'scope':self.scope.currentText(),
                'data':self.source.currentText(),
                'samples':tuple(samples), 'traces':tuple(traces),
                'trace_mask_applied':trace_mask is not None,
            }
            self._invalidate_result()
            self.worker.progress.connect(self.progress.setValue)
            self.worker.finished.connect(self._finished)
            self.run_button.setEnabled(False); self.cancel.setEnabled(True)
            self.progress.setValue(0); self.info.setText('Calculating spectrum...')
            self.worker.start()
        except Exception as exc: self.info.setText(str(exc))

    def _cancel(self):
        self._revision+=1; self._pending_live=False; self._selection_timer.stop()
        if self.worker is not None and self.worker.isRunning():
            self.worker.token.cancel(); self.cancel.setEnabled(False)
            self.info.setText('Cancelling...')

    def _finished(self):
        worker=self.worker
        self.worker=None
        self.run_button.setEnabled(True); self.cancel.setEnabled(False)
        active=self.window.session.active
        stale=(worker.revision!=self._revision or active is None or active.profile is not worker.profile
               or (worker.stack is not None and active.processing is not worker.stack))
        if stale and self._pending_live and self.scope.currentIndex()==2:
            self._selection_timer.start(0)
        elif stale:
            if isinstance(worker.error,Cancelled):self.info.setText('Cancelled.')
            else:self.info.setText('Result discarded because the profile or settings changed.')
        elif worker.error:
            self.info.setText('Cancelled.' if isinstance(worker.error,Cancelled) else str(worker.error))
        elif worker.result:
            r=worker.result
            self.last_result=r; self.last_context=worker.context
            self.graph.clear(); self.graph.setLabel('bottom',f'Frequency ({r.unit})')
            self.graph.plot(r.frequency,r.power,pen=pg.mkPen('#1266a8',width=2))
            self.controls.result_stack=worker.stack
            self.controls.update_result(r)
            self.info.setText(f'{r.traces} traces; {r.windows} valid windows, {r.rejected} excluded; '
                              f'{r.nfft} samples/window. Hann, 50% overlap; mean removed. '
                              'PSD per Hz in source units; not calibrated reflectivity.')
        worker.deleteLater()

    def eventFilter(self, watched, event):
        if watched is self.profile_plot.viewport() and self._drawing:
            kind=event.type(); button=Qt.MouseButton.LeftButton
            if kind==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Escape:
                self._stop_drawing()
                self.info.setText('Selection drawing cancelled.')
                return True
            if kind==QEvent.Type.MouseButtonPress and event.button()==button:
                pos=event.position().toPoint()
                scene=self.profile_plot.mapToScene(pos)
                if not self.profile_plot.getViewBox().sceneBoundingRect().contains(scene):return True
                self._draw_origin=pos; self._rubber.setGeometry(QRect(pos,pos)); self._rubber.show()
                return True
            if kind==QEvent.Type.MouseMove and self._draw_origin is not None:
                self._rubber.setGeometry(QRect(self._draw_origin,event.position().toPoint()).normalized())
                return True
            if kind==QEvent.Type.MouseButtonRelease and event.button()==button and self._draw_origin is not None:
                origin=self._draw_origin; end=event.position().toPoint()
                if abs(origin.x()-end.x())<3 or abs(origin.y()-end.y())<3:
                    self._rubber.hide(); self._draw_origin=None; return True
                vb=self.profile_plot.getViewBox()
                first=vb.mapSceneToView(self.profile_plot.mapToScene(origin))
                last=vb.mapSceneToView(self.profile_plot.mapToScene(end))
                self._stop_drawing(); self._set_selection(first,last); return True
        if watched is self.window and event.type()==QEvent.Type.Close and self.worker is not None and self.worker.isRunning():
            self._cancel()
            event.ignore()
            return True
        return super().eventFilter(watched,event)

    def closeEvent(self,event):
        self._pending_live=False; self._selection_timer.stop(); self._stop_drawing()
        if self.worker is not None and self.worker.isRunning():
            self._cancel(); event.ignore(); return
        if self.roi is not None:
            self.profile_plot.removeItem(self.roi); self.roi=None
        super().closeEvent(event)

def show_spectrum(window):
    dialog=getattr(window,'_spectrum_dialog',None)
    if dialog is None:
        dialog=SpectrumDialog(window)
        window._spectrum_dialog=dialog
    elif not dialog.isVisible():
        dialog.profile=window.session.active.profile
        dialog.trace_number.setRange(1,dialog.profile.shape[1])
        dialog.graph.clear()
        dialog._scope_changed()
    dialog.show(); dialog.raise_(); dialog.activateWindow()


