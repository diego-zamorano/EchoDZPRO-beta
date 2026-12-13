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
    gps = QCheckBox("Embedded latitude and longitude use WGS 84")
    preset = QPushButton("Use Cipreses 2024 settings")
    def apply_preset():
        samples.setText("1024")
        interval.setText("12.5")
        gps.setChecked(True)
    preset.clicked.connect(apply_preset)
    form.addRow(preset)
    form.addRow("Samples per trace",samples)
    form.addRow("Sample interval (ns)",interval)
    form.addRow(gps)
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
        return dict(values,gps_crs="EPSG:4326" if gps.isChecked() else None)
