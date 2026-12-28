"""Explicit interpretation required before aligning radar and terrain."""
from dataclasses import dataclass
from PySide6.QtWidgets import (QCheckBox,QDialog,QDialogButtonBox,QFormLayout,
                               QLabel,QLineEdit,QVBoxLayout)


@dataclass(frozen=True,slots=True)
class TerrainCurtainReference:
    datum: str
    provenance: str


class TerrainCurtainDialog(QDialog):
    def __init__(self,parent=None,*,terrain_datum=''):
        super().__init__(parent);self.reference=None
        self.setWindowTitle('Align airborne surface to DEM')
        layout=QVBoxLayout(self)
        notice=QLabel('This visual estimate assumes the picked radar surface corresponds to the DEM surface. '
            'The DEM is not a measured radar reflector. Known DEM gaps remain empty; heights between '
            'preview traces are interpolated. No vertical datum conversion is performed.')
        notice.setWordWrap(True);layout.addWidget(notice)
        form=QFormLayout();self.datum=QLineEdit(terrain_datum)
        if terrain_datum:self.datum.setReadOnly(True)
        self.provenance=QLineEdit();self.provenance.setPlaceholderText('Evidence for the datum and surface correspondence')
        form.addRow('DEM vertical datum',self.datum);form.addRow('Interpretation source',self.provenance);layout.addLayout(form)
        self.confirm=QCheckBox('I confirm the DEM surface and radar surface reference are compatible for this display.')
        layout.addWidget(self.confirm);self.error=QLabel('');self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def accept(self):
        datum=self.datum.text().strip();source=self.provenance.text().strip()
        if (not datum or datum.casefold() in ('unknown','none','relative','unassigned','unknown vertical datum')
                or not source or not self.confirm.isChecked()):
            self.error.setText('Specify a known datum, document the interpretation and confirm the surface correspondence.')
            return
        if len(datum)>256 or len(source)>1024:
            self.error.setText('Reference text is too long.');return
        self.reference=TerrainCurtainReference(datum,source);super().accept()
