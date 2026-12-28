"""Read-only information and bounded raw-amplitude distribution for a profile."""
from dataclasses import asdict, is_dataclass
from pathlib import Path
import math
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QSplitter, QTextEdit, QVBoxLayout
from echodzpro.filters1d import sample_rate
from .session import modality_label

_MAX_POINTS = 262144


def sample_intensities(profile, limit=_MAX_POINTS):
    """Return a uniformly sampled, bounded 2-D grid of valid raw values.

    The distribution is explicitly an estimate when the profile exceeds limit.
    Never substitute for scientific processing and never invent NoData values.
    """
    if limit < 1:
        raise ValueError('Sampling limit must be positive.')
    ns, nt = profile.shape
    stride = max(1, int(math.ceil(math.sqrt(ns * nt / limit))))
    while math.ceil(ns / stride) * math.ceil(nt / stride) > limit:
        stride += 1
    rows = np.arange(0, ns, stride, dtype=np.intp)
    cols = np.arange(0, nt, stride, dtype=np.intp)
    values = np.asarray(profile.amplitudes[np.ix_(rows, cols)], dtype=np.float64)
    valid = profile.valid_mask[np.ix_(rows, cols)] & np.isfinite(values)
    return values[valid], values.size, stride


def _span(values):
    a = np.asarray(values)
    a = a[np.isfinite(a)]
    if not a.size:
        return 'unavailable'
    return f'{np.min(a):.8g} to {np.max(a):.8g}'


def describe_entry(entry, *, channel_frequency='', settings=None):
    """Format only metadata available in the profile and session, not raw headers."""
    p = entry.profile
    path = Path(entry.path)
    lines = [f'File: {path.name}', f'Path: {path}', f'Modality: {modality_label(p.modality)}',
             f'Source stream: {p.source.stream}', f'Source SHA-256: {p.source.sha256}',
             f'Traces: {p.shape[1]:,}', f'Samples per trace (grid): {p.shape[0]:,}',
             f'Original sample type: {p.amplitudes.dtype}', f'Amplitude units: {p.amplitude_unit}']
    try:
        lines.append(f'File size: {path.stat().st_size:,} bytes')
    except OSError:
        lines.append('File size: unavailable')
    if channel_frequency:
        lines.append(f'Channel frequency: {channel_frequency}')
    try:
        rate = sample_rate(p)
        lines.extend((f'Sampling frequency: {rate:.8g} Hz', f'Sample interval: {1/rate:.8g} s',
                      f'Nyquist frequency: {rate/2:.8g} Hz'))
    except ValueError:
        lines.append('Sampling frequency: unavailable for this data or time axis')
    for title, axes in (('Sample axis', p.sample_axes), ('Trace axis', p.trace_axes)):
        for axis in axes:
            lines.append(f'{title}: {axis.kind} [{axis.unit}], {_span(axis.values)}'
                         + (f'; reference: {axis.reference}' if axis.reference else ''))
    c = p.coordinates
    if c is None:
        lines.append('Coordinates: unavailable')
    else:
        valid = np.isfinite(c.x) & np.isfinite(c.y)
        lines.extend((f'Coordinate reference: {c.crs or "not specified"}',
                      f'Located traces: {int(valid.sum()):,} / {p.shape[1]:,}',
                      f'X [{c.x_unit}]: {_span(c.x)}', f'Y [{c.y_unit}]: {_span(c.y)}'))
        if c.z is not None:
            lines.append(f'Z [{c.z_unit}]: {_span(c.z)}; vertical reference: {c.vertical_reference or "not specified"}')
    if p.ping_depth is not None:
        lines.append(f'Ping range start [m]: {_span(p.ping_depth.start)}')
        lines.append(f'Ping range end [m]: {_span(p.ping_depth.end)}')
        lines.append(f'Recorded bottom [m]: {_span(p.ping_depth.bottom)}')
    if p.segy_delays_ms is not None:
        lines.append(f'SEG-Y per-trace delay [ms]: {_span(p.segy_delays_ms)}')
        lines.append(f'SEG-Y native samples per trace: {p.segy_native_samples}')
    if p.companion_sha256:
        lines.append(f'Companion SHA-256: {p.companion_sha256}')
    if p.navigation_sha256:
        lines.append(f'Navigation SHA-256: {p.navigation_sha256}')
    lines.append('\nDisplay settings (session; not necessarily recorded in file):')
    if settings is None:
        lines.append('Unavailable')
    elif is_dataclass(settings):
        for key, value in asdict(settings).items():
            lines.append(f'{key}: {value}')
    else:
        lines.append(str(settings))
    lines.append('\nProcessing layers (session):')
    if not entry.processing.layers:
        lines.append('Original; no filters')
    for layer in entry.processing.layers:
        # Frozen horizon objects may contain an array per trace; do not dump those arrays.
        value = layer.value if isinstance(layer.value, (int, float, tuple)) else '[configured geometry]'
        lines.append(f'{layer.operation}: {value} ({"visible" if layer.visible else "hidden"})')
    lines.append('\nOnly metadata decoded by EchoDZPRO is listed; unparsed file headers are not shown.')
    return '\n'.join(lines)


class FileInfoDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle('File Info')
        self.resize(900, 650)
        layout = QVBoxLayout(self)
        self.title = QLabel(); self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.title)
        split = QSplitter(Qt.Orientation.Vertical)
        self.details = QTextEdit(); self.details.setReadOnly(True)
        split.addWidget(self.details)
        self.graph = pg.PlotWidget(background='w')
        self.graph.showGrid(x=True, y=True, alpha=.2)
        self.graph.setLabel('bottom', 'Original intensity (native units)')
        self.graph.setLabel('left', 'Sample count')
        split.addWidget(self.graph); split.setStretchFactor(0, 3); split.setStretchFactor(1, 2)
        layout.addWidget(split, 1)
        self.notice = QLabel(); self.notice.setWordWrap(True); layout.addWidget(self.notice)
        controls = QHBoxLayout(); controls.addStretch(1)
        self.refresh_button = QPushButton('Refresh active file'); self.refresh_button.clicked.connect(self.refresh)
        close = QPushButton('Close'); close.clicked.connect(self.close)
        controls.addWidget(self.refresh_button); controls.addWidget(close); layout.addLayout(controls)
        self.refresh()

    def refresh(self):
        entry = self.window.session.active
        self.graph.clear()
        if entry is None:
            self.title.setText('No file selected'); self.details.clear(); self.notice.clear(); return
        profile = entry.profile
        self.title.setText(str(entry.path.name))
        frequency = self.window.session.frequency_label(entry)
        mode = str(profile.modality)
        settings = (self.window.plot.seismic_display if mode == 'Seismics' else
                    self.window.plot.radar_display if mode in ('GPR', 'Airborne radar') else None)
        self.details.setPlainText(describe_entry(entry, channel_frequency=frequency, settings=settings))
        values, examined, stride = sample_intensities(profile)
        if not values.size:
            self.notice.setText('No valid raw samples in the sampled grid.'); return
        hist, bins = np.histogram(values, bins=128)
        centers = (bins[:-1] + bins[1:]) / 2
        self.graph.plot(centers, hist, stepMode=None, pen=pg.mkPen('#1266a8', width=2))
        q = np.percentile(values, [1, 50, 99])
        scope = 'Complete raw profile' if stride == 1 else f'Sampled raw grid (every {stride} samples and traces)'
        self.notice.setText(f'{scope}: {values.size:,} valid of {examined:,} examined. '
                            f'P1 / median / P99: {q[0]:.5g} / {q[1]:.5g} / {q[2]:.5g}. '
                            'Histogram is based on original values, not visible filters; NoData excluded.')


def show_file_info(window):
    dialog = getattr(window, '_file_info_dialog', None)
    if dialog is None:
        dialog = FileInfoDialog(window)
        window._file_info_dialog = dialog
    else:
        dialog.refresh()
    dialog.show(); dialog.raise_(); dialog.activateWindow()
