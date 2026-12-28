"""Seismic migration configuration and cancellable local velocity scan."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF, Qt
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QLineEdit, QComboBox, QCheckBox, QDialogButtonBox,
    QLabel, QPushButton, QProgressDialog, QVBoxLayout, QSpinBox,
)
from echodzpro import migration as m
from .qt_filter_form import ApplyScope


def configure(panel, op, previous, *, scope=None, publish=None):
    if op in m.GPR_OPERATIONS:
        return configure_gpr(panel, op, previous, scope=scope, publish=publish)
    dialog = QDialog(panel.window)
    from .qt_filter_trace_range import install_filter_cursor_monitor
    install_filter_cursor_monitor(dialog,panel.window)
    signed=op in m.SIGNED_OPERATIONS
    dialog.setWindowTitle('Kirchhoff migration' if op==m.SIGNED_KIRCHHOFF else 'Diffraction sum' if op==m.SIGNED_STACK else str(op))
    form = QFormLayout(dialog)
    profile = panel.profile()
    values = previous[:8] if previous is not None else ("", "", "", 0, 0, 0, 0, 0)
    epsg=0
    if signed:
        from pyproj import CRS
        reference=panel.window.track_plot.source_reference(profile)
        if previous is not None:epsg=int(previous[8])
        elif reference:
            epsg=CRS.from_user_input(reference).to_epsg(min_confidence=100) or 0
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
    if signed:
        note=(f"Coordinate reference: {CRS.from_epsg(epsg).name}." if epsg else
              "No coordinate reference: verified nominal spacing is required when navigation is absent.")
        form.addRow(QLabel(note+" Samples before time zero are excluded from migration."))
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
    targets = ApplyScope(*scope, dialog) if scope else None
    if targets is not None:
        form.addRow(targets)
    error = QLabel()
    error.setWordWrap(True)
    form.addRow(error)
    buttons = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Close)
    from .qt_filter_info import filter_footer
    footer = filter_footer(buttons, op, lambda: tuple(
        f.currentIndex() if i == 3 else int(f.isChecked()) if i == 6 else float(f.text())
        for i, f in enumerate(fields)
    ))
    form.addRow(footer)
    buttons.rejected.connect(dialog.reject)

    def submit(scan):
        try:
            params = tuple(f.currentIndex() if i==3 else int(f.isChecked()) if i==6
                           else float(f.text()) for i,f in enumerate(fields))
            if signed:params=(*params,epsg)
            ids = targets.selected() if targets is not None and not scan else None
            from .qt_filter_trace_range import TraceRangeSelection
            if ids is None or isinstance(ids,TraceRangeSelection) or targets.current in ids:
                m.geometry(profile, params,signed=signed)
            if scan:
                candidates = ([float(x) for x in speeds.text().split(",")]
                              if speeds.text().strip() else [params[0]])
                if not 1 <= len(candidates) <= 12:
                    raise ValueError("Preview supports 1 to 12 velocities.")
                show_scan(dialog,panel,op,params,center.value(),candidates)
            elif targets is not None:
                publish(params, ids)
                error.clear()
            else:
                dialog.params = params
                dialog.accept()
        except (ValueError, RuntimeError, OverflowError) as exc:
            error.setText(str(exc))
    preview.clicked.connect(lambda: submit(True))
    apply = buttons.button(QDialogButtonBox.Apply)
    apply.setDefault(True)
    apply.clicked.connect(lambda: submit(False))
    try:
        return dialog.params if dialog.exec() else None
    finally:
        dialog.deleteLater()


def configure_gpr(panel, op, previous, *, scope=None, publish=None):
    dialog = QDialog(panel.window)
    from .qt_filter_trace_range import install_filter_cursor_monitor
    install_filter_cursor_monitor(dialog,panel.window)
    dialog.setWindowTitle(str(op))
    form = QFormLayout(dialog)
    profile = panel.profile()
    epsg = 0
    coords = profile.coordinates
    if previous is None and coords is not None and (coords.x_unit, coords.y_unit) == ("deg", "deg"):
        from pyproj import CRS
        reference = panel.window.track_plot.source_reference(profile)
        if reference is not None:
            crs = CRS.from_user_input(reference)
            epsg = (crs.to_epsg(min_confidence=100) or 0) if crs.is_geographic else 0
    labels = m.PARAMS[op]
    values = previous if previous is not None else ("", "", "", "", "", "", epsg) + ((0, 0) if op == m.GPR_KIRCHHOFF else ())
    fields = []
    for i, (label, value) in enumerate(zip(labels, values, strict=True)):
        if i == 6:
            from .coordinate_settings import named_crs_options
            field = QComboBox()
            field.addItem("Native metric coordinates / unassigned", 0)
            for name, code in named_crs_options("geographic", include_unassigned=False):
                if code and code.startswith("EPSG:"):
                    field.addItem(name, int(code.split(":", 1)[1]))
            field.setCurrentIndex(max(0, field.findData(int(value))))
            label = "Geographic coordinate system"
        else:
            field = QCheckBox() if op == m.GPR_KIRCHHOFF and i == 8 else QLineEdit(str(value))
        if isinstance(field,QLineEdit):field.setObjectName(f'gprMigrationParameter_{i}')
        if isinstance(field, QCheckBox):
            field.setChecked(bool(value))
        fields.append(field)
        form.addRow(label, field)
    fields[1].setPlaceholderText("Use 0 only for calibrated time zero")
    fields[2].setPlaceholderText("Use 0 only when zero-offset is justified")
    fields[5].setPlaceholderText("0 uses the calibrated track")
    if op == m.GPR_KIRCHHOFF:
        fields[7].setPlaceholderText("0 uses the fixed aperture")
    confirmed = QCheckBox("Confirm a locally straight, flat line and constant EM velocity")
    form.addRow(confirmed)
    targets = ApplyScope(*scope, dialog) if scope else None
    shared = None
    if targets is not None:
        form.addRow(targets)
        shared = QCheckBox("Confirm time zero, antenna spacing and acquisition geometry for all selected profiles")
        form.addRow(shared)
    error = QLabel()
    error.setWordWrap(True)
    form.addRow(error)
    buttons = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Close)
    from .qt_filter_info import filter_footer
    def read():
        return tuple(field.currentData() if isinstance(field, QComboBox) else int(field.isChecked()) if isinstance(field, QCheckBox) else
                     float(field.text().strip().replace(",", ".")) for field in fields)
    form.addRow(filter_footer(buttons, op, read))
    apply = buttons.button(QDialogButtonBox.Apply)
    apply.setDefault(True)
    apply.setEnabled(False)
    confirmed.toggled.connect(apply.setEnabled)
    def submit():
        try:
            params = read()
            ids = targets.selected() if targets is not None else None
            from .qt_filter_trace_range import TraceRangeSelection
            if ids is not None and not isinstance(ids,TraceRangeSelection) and ids != (targets.current,) and not shared.isChecked():
                raise ValueError("Confirm the acquisition parameters for all selected profiles.")
            if ids is None or isinstance(ids,TraceRangeSelection) or targets.current in ids:
                m.gpr_geometry(panel.profile(), params)
            if targets is not None:
                publish(params, ids)
                error.clear()
                return
        except (ValueError, RuntimeError) as exc:
            error.setText(str(exc))
            return
        dialog.params = params
        dialog.accept()
    apply.clicked.connect(submit)
    buttons.rejected.connect(dialog.reject)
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
    _,_,dt,t0 = m.geometry(profile,params,signed=op in m.SIGNED_OPERATIONS)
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
