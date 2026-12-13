"""Explicit airborne geometry reference and nadir calculator."""
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLineEdit,
                               QLabel, QMessageBox, QPushButton, QVBoxLayout)
import math
from echodzpro.airborne_geometry import AirReference, surface_relative_time


def configure(parent, current=None):
    dialog=QDialog(parent)
    dialog.setWindowTitle("Airborne reference")
    layout=QVBoxLayout(dialog)
    explanation=QLabel("Nadir approximation with coincident antennas. Enter a verified time zero "
                       "and vertical reference. The calculator does not change the profile.")
    explanation.setWordWrap(True)
    layout.addWidget(explanation)
    form=QFormLayout()
    layout.addLayout(form)
    fields={}
    for key,label in (("zero","Time zero (ns)"),("speed","Air velocity (m/ns)"),
                      ("datum","Aircraft elevation reference"),
                      ("surface","Surface reflection time (ns)"),
                      ("target","Target reflection time (ns, optional)"),
                      ("aircraft","Aircraft elevation (m, optional)")):
        fields[key]=QLineEdit(dialog)
        form.addRow(label,fields[key])
    if current is not None:
        fields["zero"].setText(str(current.time_zero_ns))
        fields["speed"].setText(str(current.air_velocity_m_per_ns))
        fields["datum"].setText(current.vertical_reference)
    result=QLabel("")
    result.setWordWrap(True)
    layout.addWidget(result)
    for field in fields.values():
        field.textChanged.connect(result.clear)

    def reference():
        return AirReference(float(fields["zero"].text()),float(fields["speed"].text()),
                            fields["datum"].text().strip())

    def calculate():
        try:
            ref=reference()
            surface=float(fields["surface"].text())
            if not math.isfinite(surface) or surface < ref.time_zero_ns:
                raise ValueError("Surface time must be at or after time zero.")
            lines=[f"Air two-way time: {surface-ref.time_zero_ns:g} ns"]
            if fields["target"].text().strip():
                t=float(fields["target"].text())
                if not math.isfinite(t) or t < surface:
                    raise ValueError("Target time must be at or after surface time.")
                lines.append(f"Time below surface: {float(surface_relative_time(t,surface)):g} ns")
            if fields["aircraft"].text().strip():
                altitude=float(fields["aircraft"].text())
                elevation=float(ref.surface_elevation(altitude,surface))
                if not math.isfinite(elevation):
                    raise ValueError("Aircraft elevation and times must be finite.")
                lines.append(f"Estimated surface elevation: {elevation:g} m ({ref.vertical_reference})")
            result.setText("\n".join(lines))
        except (ValueError,TypeError) as exc:
            QMessageBox.warning(dialog,"Invalid airborne reference",str(exc))

    button=QPushButton("Calculate")
    button.clicked.connect(calculate)
    layout.addWidget(button)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                             QDialogButtonBox.StandardButton.Cancel)
    if current is not None:
        remove=buttons.addButton("Remove reference",QDialogButtonBox.ButtonRole.DestructiveRole)
        def clear():
            dialog.reference=None
            dialog.accept()
        remove.clicked.connect(clear)
    layout.addWidget(buttons)
    def save():
        try:
            dialog.reference=reference()
        except (ValueError,TypeError) as exc:
            QMessageBox.warning(dialog,"Invalid airborne reference",str(exc))
            return
        dialog.accept()
    buttons.accepted.connect(save)
    buttons.rejected.connect(dialog.reject)
    return (True,dialog.reference) if dialog.exec() == QDialog.DialogCode.Accepted else (False,None)
