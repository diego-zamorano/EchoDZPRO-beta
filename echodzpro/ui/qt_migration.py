"""Seismic migration configuration and cancellable local velocity scan."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QLineEdit, QComboBox, QCheckBox, QDialogButtonBox,
    QLabel, QPushButton, QProgressDialog, QVBoxLayout, QSpinBox,
)
from echodzpro import migration as m


def configure(panel, op, previous):
    dialog = QDialog(panel.window)
    dialog.setWindowTitle(str(op))
    form = QFormLayout(dialog)
    profile = panel.profile()
    values = previous or ("", "", "", 0, 0, 0, 0, 0)
    fields = []
    for i, label in enumerate(m.FIELDS):
        if i == 3:
            field = QComboBox()
            field.addItems(["Zero offset","Absolute time","Relative to direct arrival"])
            field.setCurrentIndex(int(values[i]))
        elif i == 6:
            field = QCheckBox()
            field.setChecked(bool(values[i]))
        else:
            field = QLineEdit(str(values[i]))
        fields.append(field)
        form.addRow(label,field)
    if op == m.EXPERIMENTAL:
        for i in (3,4,5,6):
            fields[i].setEnabled(False)
    form.addRow(QLabel("Confirm the geometry and time reference. Amplitudes are normalized.\n"
                       "Isolated stations retain their input. Nominal spacing overrides measured steps."))
    center = QSpinBox()
    center.setRange(0,profile.shape[1]-1)
    center.setValue(profile.shape[1]//2)
    form.addRow("Preview centre (0-based trace)", center)
    speeds = QLineEdit()
    speeds.setPlaceholderText("Optional comma-separated velocities in m/s")
    form.addRow("Preview velocities", speeds)
    preview = QPushButton("Preview / velocity scan")
    preview.setEnabled(previous is None)
    form.addRow(preview)
    error = QLabel()
    error.setWordWrap(True)
    form.addRow(error)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    from .qt_filter_info import info_button
    info_button(buttons,op,lambda:tuple(f.currentIndex() if i==3 else int(f.isChecked()) if i==6
                                        else float(f.text()) for i,f in enumerate(fields)))
    form.addRow(buttons)
    buttons.rejected.connect(dialog.reject)

    def submit(scan):
        try:
            params = tuple(f.currentIndex() if i==3 else int(f.isChecked()) if i==6
                           else float(f.text()) for i,f in enumerate(fields))
            m.geometry(profile, params)
            if scan:
                candidates = ([float(x) for x in speeds.text().split(",")]
                              if speeds.text().strip() else [params[0]])
                if not 1 <= len(candidates) <= 12:
                    raise ValueError("Preview supports 1 to 12 velocities.")
                show_scan(dialog,panel,op,params,center.value(),candidates)
            else:
                dialog.params = params
                dialog.accept()
        except (ValueError, RuntimeError, OverflowError) as exc:
            error.setText(str(exc))
    preview.clicked.connect(lambda: submit(True))
    buttons.accepted.connect(lambda: submit(False))
    try:
        return dialog.params if dialog.exec() else None
    finally:
        dialog.deleteLater()


def show_scan(parent,panel,op,params,center,speeds):
    profile = panel.profile()
    stack = panel.history().current
    ns,nt = profile.shape
    cols = np.arange(max(0,center-48),min(nt,center+49))
    rows = np.linspace(0,ns-1,min(ns,768),dtype=int)
    _,_,dt,t0 = m.geometry(profile,params)
    images = []
    bar = QProgressDialog("Computing migration...", "Cancel", 0, 1000, parent)
    bar.setWindowModality(Qt.WindowModality.WindowModal)
    bar.setAutoReset(False)
    bar.setMinimumDuration(0)
    try:
        for i,v in enumerate(speeds):
            candidate = stack.add(op,(v,*params[1:]))
            candidate.validate_profile(profile)
            def update(fraction):
                bar.setValue(int(1000*(i+fraction)/len(speeds)))
                if bar.wasCanceled():
                    raise InterruptedError
            images.append(m.migrated_grid(candidate,len(stack.layers),profile,rows,cols,update))
    except InterruptedError:
        return
    finally:
        bar.close()
        bar.deleteLater()
    metrics = m.scan_metrics(images)
    window = QDialog(parent)
    window.setWindowTitle("Local migration preview | Full input aperture")
    layout = QVBoxLayout(window)
    layout.addWidget(QLabel("Common-support scores are diagnostics only. Enter your chosen velocity in the layer dialog."))
    selector = QComboBox()
    layout.addWidget(selector)
    plot = pg.PlotWidget()
    plot.invertY()
    plot.setLabel("bottom","Trace position (0-based)")
    plot.setLabel("left","TWT (ms)")
    layout.addWidget(plot)
    image = pg.ImageItem(axisOrder="row-major")
    plot.addItem(image)
    level = max(1.e-20,float(np.nanpercentile(np.abs(images),99)))
    for v,(focus,coherence,entropy,rms) in zip(speeds,metrics):
        selector.addItem(f"{v:g} m/s    Focus {focus:.4g}    Coherence {coherence:.4g}    Entropy {entropy:.4g}    RMS {rms:.4g}")
    def display(k):
        image.setImage(images[k],levels=(-level,level),autoLevels=False)
        dy = 1000*dt*(ns-1)/(len(rows)-1)
        image.setRect(QRectF(cols[0]-.5,t0*1000-dy/2,len(cols),dy*len(rows)))
    selector.currentIndexChanged.connect(display)
    display(0)
    window.resize(900,520)
    window.exec()
    window.deleteLater()
