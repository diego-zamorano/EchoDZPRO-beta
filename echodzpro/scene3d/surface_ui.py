"""Explicit parameters for a display-only interpolated horizon surface."""
from dataclasses import dataclass
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QLabel, QLineEdit, QVBoxLayout)


@dataclass(frozen=True, slots=True)
class SurfaceOptions:
    max_edge_m: float
    provenance: str
    segments: tuple = ()
    group: str = 'Horizons'
    datum: str = ''


class SurfaceDialog(QDialog):
    def __init__(self, parent=None, horizons=()):
        super().__init__(parent)
        self.setWindowTitle('Interpolate horizon surface')
        self.options=None
        layout=QVBoxLayout(self)
        notice=QLabel('Select one horizon from each of at least two different profiles. Triangles interpolate between picks; '
                      'they are not measurements. For a broken horizon select one continuous segment. '
                      'Triangles whose three non-shared points come from one line are excluded. '
                      'Non-consecutive unshared points on the same line are not joined. '
                      'Crossings with conflicting heights and overlapping segments are rejected. '
                      'A maximum edge reduces unsupported spans but cannot detect every gap.')
        if any(h.get('modality')=='Recorded bottom' for h in horizons):
            notice.setText(notice.text()+' Confirm that the selected transducer-relative depths have a common zero and water level; no draft correction is applied.')
        if any(h.get('modality')=='Placed recorded bottom' for h in horizons):
            notice.setText(notice.text()+' Each line uses its own user-declared constant transducer elevation; verify their datum and survey sources.')
        notice.setWordWrap(True);layout.addWidget(notice)
        form=QFormLayout()
        self.edge=QDoubleSpinBox();self.edge.setRange(0,1_000_000);self.edge.setDecimals(2)
        self.edge.setSpecialValueText('Enter a limit');self.edge.setSuffix(' m')
        self.provenance=QLineEdit();self.provenance.setPlaceholderText('Why the selected horizons share a vertical reference')
        form.addRow('Maximum triangle edge',self.edge);form.addRow('Reference source',self.provenance)
        self.segment_selectors=[]
        for horizon in horizons:
            selector=QComboBox();selector.setObjectName('surfaceSegmentSelector')
            segments=horizon['segments']
            if len(segments)>1:selector.addItem('Choose a continuous segment',None)
            for index,(start,end) in enumerate(segments):
                selector.addItem(f'Segment {index+1}: {end-start} points',index)
            label=horizon.get('display_label') or f"P{horizon['horizon_id']}"
            form.addRow(f"{horizon['profile_name']} — {label}",selector)
            self.segment_selectors.append(selector)
        layout.addLayout(form)
        self.confirm=QCheckBox('I confirm these horizons represent the same surface and vertical reference.')
        layout.addWidget(self.confirm)
        self.error=QLabel();self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def accept(self):
        if (self.edge.value()<=0 or not self.provenance.text().strip() or not self.confirm.isChecked()
                or any(selector.currentData() is None for selector in self.segment_selectors)):
            self.error.setText('Enter a positive edge limit, choose continuous segments, document the reference and confirm compatibility.')
            return
        self.options=SurfaceOptions(self.edge.value(),self.provenance.text().strip(),
                                    tuple(selector.currentData() for selector in self.segment_selectors))
        super().accept()
