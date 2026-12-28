"""Documented, per-recording placement of a relative recorded-bottom line."""
from PySide6.QtWidgets import (QDialog,QDialogButtonBox,QFormLayout,QLabel,
                               QLineEdit,QVBoxLayout)
from .geometry import SceneError
from .recorded_bottom import place_recorded_bottom_line


class RecordedBottomPlacementDialog(QDialog):
    def __init__(self,line,profile_name,*,terrain_datum='',parent=None):
        super().__init__(parent)
        self.setWindowTitle('Place recorded RSD bottom')
        self.line=line;self.placed=None
        layout=QVBoxLayout(self)
        notice=QLabel('Recording: '+str(profile_name)+'\n'
            'Enter a documented transducer elevation for this recording. One constant height is used for the entire profile; '
            'platform movement and draft are not estimated. The transducer and terrain datums must match; no conversion is performed.')
        notice.setWordWrap(True);layout.addWidget(notice)
        form=QFormLayout();self.elevation=QLineEdit();self.transducer_datum=QLineEdit()
        self.terrain_datum=QLineEdit(terrain_datum);self.source=QLineEdit()
        self.elevation.setObjectName('recordedBottomElevation')
        self.transducer_datum.setObjectName('recordedBottomDatum')
        self.terrain_datum.setObjectName('recordedBottomTerrainDatum')
        self.source.setObjectName('recordedBottomPlacementSource')
        if terrain_datum:self.terrain_datum.setReadOnly(True)
        form.addRow('Transducer elevation (m)',self.elevation)
        form.addRow('Transducer vertical datum',self.transducer_datum)
        form.addRow('Terrain vertical datum',self.terrain_datum)
        form.addRow('Elevation and datum source',self.source)
        layout.addLayout(form);self.error=QLabel();self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def accept(self):
        try:
            result=place_recorded_bottom_line(self.line,transducer_elevation_m=self.elevation.text(),
                transducer_datum=self.transducer_datum.text(),terrain_datum=self.terrain_datum.text(),
                provenance=self.source.text())
        except (SceneError,ValueError,TypeError) as exc:
            self.error.setText(str(exc));return
        self.placed=result
        super().accept()
