"""Interactive, non-destructive waveform-similarity preview for seismic traces."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QPainterPath
from PySide6.QtWidgets import (QApplication, QAbstractSpinBox, QLineEdit, QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QGraphicsPathItem, QHBoxLayout,
                               QLabel, QProgressBar, QPushButton, QVBoxLayout)

from echodzpro.readers.io import CancellationToken, Cancelled


class _SimilarityWorker(QThread):
    progress = Signal(int, int)

    def __init__(self, compute, examples, threshold, parent):
        super().__init__(parent)
        self.compute, self.examples, self.threshold = compute, examples, threshold
        self.token = CancellationToken()
        self.result = self.error = None

    def run(self):
        try:
            self.result = self.compute(self.examples, self.threshold, self.token,
                                       lambda done, total: self.progress.emit(int(done), int(total)))
            self.token.check()
        except Exception as exc:
            self.error = exc


class SimilarTracesDialog(QDialog):
    """Select multiple native traces and preview the records a callback marks.

    ``compute(examples, threshold, token, progress)`` returns an object whose
    ``records`` are native record IDs. Selection never modifies the profile.
    A threshold of ``None`` requests manual-only selection of the examples.
    The caller commits ``selection`` only after ``exec()`` returns Accepted.
    ``is_current`` guards against a changed 2D project while the dialog is open.
    The provided frame must be a bounded, full-track seismic preview.
    """
    def __init__(self, profile, frame, compute, parent=None, *, is_current=None):
        super().__init__(parent)
        if not callable(compute) or (is_current is not None and not callable(is_current)):
            raise TypeError('Expected a similarity callback and optional freshness check.')
        image = np.asarray(frame.data)
        if image.ndim != 2 or not image.size or len(frame.rect) != 4:
            raise ValueError('A nonempty seismic preview is required.')
        self.profile, self.frame, self.compute = profile, frame, compute
        self.is_current = is_current or (lambda: True)
        self.examples = []
        self._undo_examples, self._redo_examples = [], []
        self.selection = None
        self._worker = None
        self._close_pending = False
        self._detect_timer=QTimer(self)
        self._detect_timer.setSingleShot(True)
        self._detect_timer.setInterval(350)
        self._detect_timer.timeout.connect(self._start)
        self.setWindowTitle('Remove Trace By — Waveform Similarity')
        self.resize(1000, 690)
        self.setWindowModality(Qt.WindowModality.ApplicationModal)

        layout = QVBoxLayout(self)
        hint = QLabel('Click traces to add or remove examples; Ctrl+Z / Ctrl+Shift+Z undo or redo. Drag to pan; use the wheel to zoom. '
                      'Cyan lines mark examples and yellow marks matching traces.' +
                      (' The full-track image is a reduced-resolution preview; '
                       'clicks select native trace positions.' if frame.reduced else ''))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        self.plot = pg.PlotWidget(background='k')
        self.plot.setObjectName('similarTracesPreview')
        self.plot.setLabel('bottom', 'Trace position (1-based)')
        self._plot_y0, self._plot_height = 0., float(profile.shape[0])
        y_label = 'Sample position'
        axis = next((a for a in profile.sample_axes if str(a.kind) == 'two_way_time'), None)
        if axis is not None and axis.unit in ('s', 'ms', 'us', 'ns'):
            values = np.asarray(axis.values, dtype=float)
            if len(values) > 1 and np.isfinite(values).all():
                delta = float(values[1] - values[0])
                if delta > 0 and np.allclose(np.diff(values), delta, rtol=1e-8, atol=1e-12):
                    factor = {'s': 1000., 'ms': 1., 'us': .001, 'ns': .000001}[axis.unit]
                    self._plot_y0 = (float(values[0]) - delta / 2) * factor
                    self._plot_height = profile.shape[0] * delta * factor
                    y_label = 'TWT (ms)'
        self.plot.setLabel('left', y_label)
        self.plot.getViewBox().invertY(True)
        self.plot.setMenuEnabled(False)
        self.image = pg.ImageItem(axisOrder='row-major')
        # Bound contrast estimation independently of acquisition size.
        sample = image.ravel()[::max(1, image.size // 100000)]
        finite = sample[np.isfinite(sample)]
        if finite.size:
            lo, hi = np.percentile(finite, [1, 99])
            if lo >= hi:
                lo, hi = float(lo) - 0.5, float(hi) + 0.5
        else:
            lo, hi = 0., 1.
        self.image.setImage(image, levels=(lo, hi), autoLevels=False)
        # Image X is always native trace position, regardless of the main
        # plot's current distance/time axis or preview resolution.
        self.image.setRect(QRectF(.5, self._plot_y0, profile.shape[1], self._plot_height))
        self.plot.addItem(self.image)
        self.overlay = QGraphicsPathItem()
        self.overlay.setPen(pg.mkPen(None))
        self.overlay.setBrush(pg.mkBrush(255, 225, 0, 85))
        self.overlay.setZValue(2)
        self.plot.addItem(self.overlay, ignoreBounds=True)
        self.example_lines = pg.PlotDataItem(pen=pg.mkPen('#00e6ff', width=2), connect='finite')
        self.example_lines.setZValue(3)
        self.plot.addItem(self.example_lines, ignoreBounds=True)
        self.plot.scene().sigMouseClicked.connect(self._clicked)
        layout.addWidget(self.plot, 1)

        form = QFormLayout()
        self.auto_match = QCheckBox('Automatically match similar waveforms')
        self.auto_match.setObjectName('similarityAutoMatch')
        self.auto_match.setChecked(True)
        self.auto_match.toggled.connect(self._mode_changed)
        form.addRow('Detection mode', self.auto_match)
        self.threshold = QDoubleSpinBox()
        self.threshold.setObjectName('similarityThreshold')
        self.threshold.setRange(0., 1.)
        self.threshold.setDecimals(2)
        self.threshold.setSingleStep(.01)
        self.threshold.setValue(.80)
        self.threshold.valueChanged.connect(self._invalidate)
        form.addRow('Minimum correlation (0–1)', self.threshold)
        layout.addLayout(form)
        row = QHBoxLayout()
        self.detect = QPushButton('Detect similar traces')
        self.detect.setObjectName('detectSimilarTraces')
        self.detect.clicked.connect(self._start)
        self.clear = QPushButton('Clear examples')
        self.clear.clicked.connect(self._clear)
        row.addWidget(self.detect)
        row.addWidget(self.clear)
        row.addStretch(1)
        layout.addLayout(row)
        self.status = QLabel('Select at least one example and choose Detect similar traces.')
        self.status.setWordWrap(True)
        self.status.setObjectName('similarTracesStatus')
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel)
        self.apply_button = self.buttons.button(QDialogButtonBox.StandardButton.Apply)
        self.apply_button.setText('Use selection')
        self.apply_button.setEnabled(False)
        self.buttons.clicked.connect(self._button_clicked)
        layout.addWidget(self.buttons)
        self.detect.setEnabled(False)
        self.clear.setEnabled(False)

    def _clicked(self, event):
        if self._worker is not None or event.button() != Qt.MouseButton.LeftButton:
            return
        point = event.scenePos()
        if not self.plot.getViewBox().sceneBoundingRect().contains(point):
            return
        x = self.plot.getViewBox().mapSceneToView(point).x()
        index = int(np.floor(x - .5))
        if 0 <= index < self.profile.shape[1]:
            self._toggle_example(index)

    def _toggle_example(self, index):
        if self._worker is not None or not isinstance(index, int) or not 0 <= index < self.profile.shape[1]:
            return
        if index not in self.examples and self.auto_match.isChecked() and not np.any(self.profile.valid_mask[:, index]):
            self.status.setText('That trace has no valid samples and cannot be an example.')
            return
        if index in self.examples:
            self._remember_examples()
            self.examples.remove(index)
        elif len(self.examples) < 32:
            self._remember_examples()
            self.examples.append(index)
            self.examples.sort()
        else:
            self.status.setText('At most 32 example traces can be selected.')
            return
        self._draw_examples()
        self._invalidate()

    def _draw_examples(self):
        xs, ys = [], []
        for position in self.examples:
            xs.extend((position + 1., position + 1., np.nan))
            ys.extend((self._plot_y0, self._plot_y0 + self._plot_height, np.nan))
        self.example_lines.setData(xs, ys, connect='finite')

    def _clear(self):
        if self._worker is None:
            if self.examples:self._remember_examples()
            self.examples.clear()
            self._draw_examples()
            self._invalidate()

    def _mode_changed(self, enabled):
        self.threshold.setEnabled(enabled)
        self.detect.setText('Detect similar traces' if enabled else 'Mark examples')
        self._invalidate()

    def _invalidate(self, *args):
        self._detect_timer.stop()
        self.selection = None
        self.overlay.setPath(QPainterPath())
        self.detect.setEnabled(bool(self.examples) and self._worker is None)
        self.clear.setEnabled(bool(self.examples) and self._worker is None)
        self.apply_button.setEnabled(False)
        self.status.setText(f'{len(self.examples)} example(s). Preparing preview…' if self.examples else 'Select at least one example.')
        if self.examples and self._worker is None:self._detect_timer.start()

    def _start(self):
        self._detect_timer.stop()
        if self._worker is not None or not self.examples:
            return
        if not self.is_current():
            self.status.setText('The profile changed. Close this dialog and reopen it.')
            return
        self.selection = None
        self.apply_button.setEnabled(False)
        self.detect.setEnabled(False)
        self.clear.setEnabled(False)
        self.threshold.setEnabled(False)
        self.auto_match.setEnabled(False)
        self.progress.setRange(0, 0)
        self.progress.show()
        self.status.setText('Detecting similar traces…')
        threshold = self.threshold.value() if self.auto_match.isChecked() else None
        self._worker = _SimilarityWorker(self.compute, tuple(self.examples), threshold, self)
        self._worker.progress.connect(self._progress)
        self._worker.finished.connect(self._finished)
        self._worker.start()

    def _progress(self, done, total):
        if total > 0:
            self.progress.setRange(0, 100)
            self.progress.setValue(max(0, min(100, round(100 * done / total))))

    def _finished(self):
        worker = self._worker
        self._worker = None
        self.progress.hide()
        self.auto_match.setEnabled(True)
        self.threshold.setEnabled(self.auto_match.isChecked())
        self.detect.setEnabled(bool(self.examples))
        self.clear.setEnabled(bool(self.examples))
        if self._close_pending:
            worker.deleteLater()
            super().reject()
            return
        if worker.error is not None:
            self.status.setText('Detection cancelled.' if isinstance(worker.error, Cancelled)
                                else f'Detection failed: {worker.error}')
            worker.deleteLater()
            return
        if not self.is_current():
            self.status.setText('The profile changed. Close this dialog and reopen it.')
            worker.deleteLater()
            return
        try:
            ids = tuple(worker.result.records)
            if not ids or len(ids) != len(set(ids)) or len(ids) > self.profile.shape[1]:
                raise ValueError('Invalid matching record IDs.')
            mask = np.isin(self.profile.record_ids, ids)
            if int(mask.sum()) != len(ids):
                raise ValueError('The selection contains records from another profile.')
            if not all(mask[i] for i in self.examples):
                raise ValueError('The selection must include every example trace.')
            self.selection = worker.result
            self._draw_matches(mask)
            count = int(mask.sum())
            if count == self.profile.shape[1]:
                self.status.setText(f'{count} matching traces. All traces would be selected; choose stricter settings.')
            else:
                self.apply_button.setEnabled(True)
                self.status.setText(f'{count} matching trace(s). Review the highlighted preview before proceeding.')
        except (TypeError, AttributeError, ValueError) as exc:
            self.selection = None
            self.status.setText(f'Invalid selection: {exc}')
        worker.deleteLater()

    def _draw_matches(self, mask):
        # Draw contiguous selected runs rather than a graphics item per trace.
        padded = np.r_[False, mask, False]
        edges = np.flatnonzero(padded[1:] != padded[:-1]).reshape(-1, 2)
        path = QPainterPath()
        for start, stop in edges[:3000]:
            path.addRect(QRectF(start + .5, self._plot_y0, stop - start, self._plot_height))
        self.overlay.setPath(path)
        if len(edges) > 3000:
            self.status.setToolTip('Preview highlights the first 3000 matching runs; all matches are retained.')
        else:
            self.status.setToolTip('')

    def _button_clicked(self, button):
        role = self.buttons.standardButton(button)
        if role == QDialogButtonBox.StandardButton.Apply:
            if self.selection is not None and self.apply_button.isEnabled() and self.is_current():
                self.accept()
            elif not self.is_current():
                self.selection = None
                self.status.setText('The profile changed. Close this dialog and reopen it.')
                self.apply_button.setEnabled(False)
        elif role == QDialogButtonBox.StandardButton.Cancel:
            self.reject()

    def reject(self):
        self._detect_timer.stop()
        if self._worker is not None:
            self._close_pending = True
            self._worker.token.cancel()
            self.status.setText('Cancelling…')
            self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setEnabled(False)
            return
        self.selection = None
        super().reject()

    def _remember_examples(self):
        self._undo_examples.append(tuple(self.examples))
        self._undo_examples=self._undo_examples[-100:]
        self._redo_examples.clear()

    def keyPressEvent(self,event):
        focus=QApplication.focusWidget()
        editing=isinstance(focus,(QLineEdit,QAbstractSpinBox)) or isinstance(getattr(focus,'parentWidget',lambda:None)(),QAbstractSpinBox)
        if (self._worker is None and not editing and event.key()==Qt.Key.Key_Z
                and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            redo=bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            source,target=(self._redo_examples,self._undo_examples) if redo else (self._undo_examples,self._redo_examples)
            if source:
                target.append(tuple(self.examples));self.examples=list(source.pop())
                self._draw_examples();self._invalidate()
            event.accept();return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        if self._worker is not None:
            self.reject()
            event.ignore()
        else:
            self.selection = None
            super().closeEvent(event)
