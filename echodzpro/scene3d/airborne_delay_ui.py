"""Explicit interpretation of airborne radar trace timing for 3D display."""
from dataclasses import dataclass

from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QLabel,
                               QLineEdit, QRadioButton, QVBoxLayout)


@dataclass(frozen=True, slots=True)
class AirborneDelaySelection:
    mode: str
    provenance: str


class AirborneDelayDialog(QDialog):
    """Collect a display hypothesis; no topographic correction is inferred."""
    def __init__(self, parent=None, *, has_reflex_headers=False):
        super().__init__(parent)
        self.setWindowTitle('Airborne radar timing')
        self.selection=None
        layout=QVBoxLayout(self)
        description=QLabel('Choose how to position samples on the vertical time axis. '
            'The meaning of a ReflexW delay must be verified independently. '
            'Neither option establishes topographic correction, surface elevation, or physical depth.')
        description.setWordWrap(True);layout.addWidget(description)
        self.stored=QRadioButton('Stored instrument time axis (provisional)')
        self.add_delay=QRadioButton('Add each ReflexW trace-header delay')
        self.add_delay.setEnabled(has_reflex_headers)
        self.stored.setChecked(True)
        self.group=QButtonGroup(self);self.group.addButton(self.stored);self.group.addButton(self.add_delay)
        layout.addWidget(self.stored);layout.addWidget(self.add_delay)
        self.provenance=QLineEdit();self.provenance.setPlaceholderText('Source for delay interpretation (required when adding delay)')
        self.provenance.setEnabled(False);layout.addWidget(self.provenance)
        self.add_delay.toggled.connect(self.provenance.setEnabled)
        self.error=QLabel();self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def accept(self):
        if self.add_delay.isChecked():
            provenance=self.provenance.text().strip()
            if not provenance:
                self.error.setText('Provide the source supporting this delay interpretation.')
                return
            self.selection=AirborneDelaySelection('add_header_delay',provenance)
        else:
            self.selection=AirborneDelaySelection('stored_axis','Provisional stored instrument time; no topographic interpretation')
        super().accept()

    def reject(self):
        self.selection=None
        super().reject()
