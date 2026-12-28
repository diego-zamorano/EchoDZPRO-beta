"""Explicit water-level entry without inferring shorelines or datums."""
from PySide6.QtWidgets import (QCheckBox,QDialog,QDialogButtonBox,QFormLayout,QLabel,QLineEdit,QVBoxLayout)
from .geometry import SceneError
from .water_level import water_level


class WaterLevelDialog(QDialog):
    def __init__(self,parent=None,*,has_terrain=False,terrain_datum=''):
        super().__init__(parent);self.level=None;self.setWindowTitle('Water level reference')
        layout=QVBoxLayout(self)
        notice=QLabel('This draws a horizontal reference plane around the profiles, not a shoreline or a measured water surface. '
                      'Document its elevation, datum, source and time. No datum conversion is performed.')
        notice.setWordWrap(True);layout.addWidget(notice)
        form=QFormLayout();self.elevation=QLineEdit();self.elevation.setPlaceholderText('Required; metres')
        self.datum=QLineEdit();self.provenance=QLineEdit();self.provenance.setPlaceholderText('Measurement source and time')
        self.terrain_datum=QLineEdit(terrain_datum);self.terrain_datum.setEnabled(False)
        if terrain_datum:self.terrain_datum.setReadOnly(True)
        form.addRow('Water elevation (m)',self.elevation);form.addRow('Water vertical datum',self.datum)
        form.addRow('Source and time',self.provenance);form.addRow('DEM vertical datum',self.terrain_datum)
        layout.addLayout(form)
        self.with_terrain=QCheckBox('Show with the loaded DEM using the same verified vertical datum')
        self.with_terrain.setEnabled(has_terrain);self.with_terrain.toggled.connect(self.terrain_datum.setEnabled)
        layout.addWidget(self.with_terrain);self.error=QLabel('');self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def accept(self):
        try:
            self.level=water_level(self.elevation.text(),self.datum.text(),self.provenance.text(),
                terrain_datum=self.terrain_datum.text() if self.with_terrain.isChecked() else None)
        except SceneError as exc:self.error.setText(str(exc));return
        super().accept()
