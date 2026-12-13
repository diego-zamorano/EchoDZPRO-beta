"""Confirm radar acquisition geometry in one dialog."""
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
                                QLabel, QLineEdit, QPushButton)


def acquisition_settings(parent,path):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Ground radar acquisition")
    form = QFormLayout(dialog)
    form.addRow(QLabel(path.name))
    samples = QLineEdit()
    interval = QLineEdit()
    from collections import Counter
    from echodzpro.readers.gpr_txt import _HEADER, _HEX
    with path.open("rb") as f:
        head = f.read(512*1024)
    lengths = Counter()
    for header in _HEADER.finditer(head):
        payload = _HEX.match(head,header.end())
        if payload and payload.end()<len(head) and len(payload[0])%8==0:
            lengths[len(payload[0])//8] += 1
    if lengths:
        samples.setText(str(lengths.most_common(1)[0][0]))
    if samples.text()=="1024":
        interval.setText("12.5")
    preset = QPushButton("Use Cipreses 2024 settings")
    def apply_preset():
        samples.setText("1024")
        interval.setText("12.5")
    preset.clicked.connect(apply_preset)
    form.addRow(preset)
    form.addRow("Samples per trace",samples)
    form.addRow("Sample interval (ns)",interval)
    form.addRow(QLabel("GPS defaults to WGS 84. Change it in Settings."))
    form.addRow(QLabel("Embedded GPS only. Missing samples remain NoData."))
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    values = {}
    def validate():
        values.clear()
        try:
            n = int(samples.text())
            dt = float(interval.text().replace(",","."))
            if 2 <= n <= 1000000 and 0 < dt <= 1e9:
                values.update(samples=n,dt_ns=dt)
        except ValueError:
            pass
        buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(values))
    samples.textChanged.connect(validate)
    interval.textChanged.connect(validate)
    validate()
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    if dialog.exec() == QDialog.DialogCode.Accepted and values:
        return dict(values,gps_crs=None)


def display_settings(parent,current):
    from .radar_display import RadarDisplay
    dialog = QDialog(parent)
    dialog.setWindowTitle("GPR display settings")
    form = QFormLayout(dialog)
    form.addRow(QLabel("Display only • current profile • current session"))
    length = parent.plot._distance
    if length is not None:
        form.addRow(QLabel(f"Embedded GPS • horizontal path {length[-1]:.2f} m • external CSV not used"))
    else:
        form.addRow(QLabel("Distance unavailable. Check the embedded GPS and its reference."))
    distance = QCheckBox("Show cumulative distance when available")
    distance.setChecked(current.distance)
    form.addRow(distance)
    edits = []
    for title,value in (("Time zero (ns)",current.zero_ns),
                        ("Velocity (m/ns)",current.velocity),
                        ("Antenna separation (m)",current.offset_m)):
        entry = QLineEdit("" if value is None else str(value).removesuffix(".0"))
        edits.append(entry)
        form.addRow(title,entry)
    edits[0].setPlaceholderText("Blank = instrument time")
    edits[1].setPlaceholderText("Blank = hide depth")
    form.addRow(QLabel("Depth assumes a flat reflector in one medium.\n"
                       "Use the system delay as time zero. Zero separation assumes coincident antennas."))
    error = QLabel()
    error.setStyleSheet("color: #b33426")
    form.addRow(error)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel |
                              QDialogButtonBox.StandardButton.Reset)
    selected = []
    def accept():
        try:
            values = [float(e.text().strip().replace(",",".")) if e.text().strip() else None for e in edits]
            selected.append(RadarDisplay(*values,distance=distance.isChecked()))
        except ValueError as exc:
            error.setText(str(exc))
            return
        dialog.accept()
    def reset():
        edits[0].clear()
        edits[1].clear()
        edits[2].setText("0")
        distance.setChecked(True)
        error.clear()
    buttons.button(QDialogButtonBox.StandardButton.Reset).clicked.connect(reset)
    buttons.accepted.connect(accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return selected[0]


def compute_radar(window,profile,recipe):
    """Validate the full result off the GUI thread before publishing a layer."""
    from PySide6.QtCore import QEventLoop, Qt
    from PySide6.QtWidgets import QProgressDialog
    from echodzpro.filters1d import sample_rate
    from .qt_export import ExportWorker

    def job(token,progress):
        return recipe.evaluate(profile.amplitudes,profile.valid_mask,fs=sample_rate(profile),
                               records=profile.record_ids,check=token.check,progress=progress)

    dialog = QProgressDialog("Processing ground radar...", "Cancel", 0, 100, window)
    dialog.setWindowTitle("GPR processing")
    dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
    dialog.setAutoClose(False)
    dialog.setAutoReset(False)
    dialog.setMinimumDuration(250)
    worker = ExportWorker(job,dialog)
    loop = QEventLoop()
    worker.progress.connect(dialog.setValue)
    dialog.canceled.connect(worker.token.cancel)
    worker.finished.connect(loop.quit)
    dialog.setValue(0)
    try:
        worker.start()
        loop.exec()
        worker.wait()
        worker.token.check()
        if worker.error is not None:
            raise worker.error
        return worker.result
    finally:
        worker.token.cancel()
        worker.wait()
        dialog.reset()
        dialog.deleteLater()
