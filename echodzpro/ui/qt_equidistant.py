"""Parameter dialog for the geometry-changing equidistant-trace operation."""
import math

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QVBoxLayout)

from .qt_filter_form import CompactNumber
from .qt_filter_info import bulb_icon


HELP_TEXT = (
    'Create a new profile sampled along the measured navigation. The original '
    'profile is unchanged. The currently visible processing is incorporated '
    'into the resulting samples; its editable layer stack is not transferred. '
    'Pickings are remapped where supported. Annotations and waypoints are not '
    'transferred.\n\n'
    'Nearest trace selects original amplitudes without interpolating them. The '
    'actual GPS positions are approximately, not exactly, equally spaced.\n\n'
    'Linear interpolation estimates samples between neighbouring traces. It '
    'changes amplitudes and may alter relative amplitude, noise and reflectors. '
    'Missing samples are not invented.\n\n'
    'Navigation is processed as separate continuous segments. Missing GPS '
    'remains NoData; the operation does not bridge gaps or infer a path through '
    'them. The number of blank traces is estimated using a straight line between '
    'the fixes bordering each gap; this is not the measured vessel path. '
    'Adjacent GPS fixes farther apart than the maximum GPS gap are also '
    'separated by NoData. The default is 50 m; choose a suitable value for '
    'the acquisition, especially for airborne surveys. Spacing is measured '
    'from the first valid GPS fix. A short gap is represented by at least one '
    'extra blank trace, and gaps at either end remain unlocated. The final fix '
    'is included only if reached by the requested grid. '
    'An unambiguous coordinate reference is required.\n\n'
    'Seismic output uses Float32; radar output uses Float64. Nearest seismic '
    'samples must be representable exactly; interpolated seismic samples are '
    'rounded to Float32. Keep the accompanying metadata and picking files. '
    'Other SEG-Y readers may display missing samples as zero.'
)


class EquidistantDialog(QDialog):
    """Collect a positive metric spacing and an explicit sampling method.

    The owning controller is responsible for computation, cancellation,
    publishing, and project persistence after the dialog is accepted.
    """
    def __init__(self, parent=None, *, suggested_spacing=1.0):
        super().__init__(parent)
        self.setObjectName('equidistantTraceParameters')
        self.setWindowTitle('Make equidistant traces')
        self.setMinimumWidth(430)
        self.settings=None
        layout=QVBoxLayout(self)
        notice=QLabel('Create a new profile from the visible processing. The original data '
                      'are unchanged; the editable layer stack, annotations and waypoints '
                      'are not transferred. Pickings are remapped where supported. '
                      'GPS gaps remain NoData.')
        notice.setWordWrap(True)
        layout.addWidget(notice)
        form=QFormLayout()
        layout.addLayout(form)
        self.spacing=CompactNumber()
        self.spacing.setObjectName('equidistantSpacing')
        self.spacing.setAccessibleName('Trace spacing in metres')
        self.spacing.setDecimals(6)
        self.spacing.setRange(.000001,1e7)
        self.spacing.setSuffix(' m')
        try:
            suggested=float(suggested_spacing)
        except (TypeError,ValueError,OverflowError):
            suggested=1.
        self.spacing.setValue(suggested if math.isfinite(suggested) and suggested>0 else 1.)
        form.addRow('Trace spacing',self.spacing)
        self.method=QComboBox()
        self.method.setObjectName('equidistantMethod')
        self.method.addItem('Nearest original trace','nearest')
        self.method.addItem('Linear interpolation','linear')
        self.method.setToolTip('Nearest preserves measured samples; linear interpolation estimates new amplitudes.')
        form.addRow('Method',self.method)
        self.max_gap=CompactNumber()
        self.max_gap.setObjectName('equidistantMaxGpsGap')
        self.max_gap.setAccessibleName('Maximum GPS gap in metres')
        self.max_gap.setDecimals(6)
        self.max_gap.setRange(.000001,1e7)
        self.max_gap.setValue(50.)
        self.max_gap.setSuffix(' m')
        self.max_gap.setToolTip('Larger jumps become NoData. Check this limit for airborne acquisitions.')
        form.addRow('Maximum GPS gap',self.max_gap)
        self.error=QLabel()
        self.error.setObjectName('equidistantError')
        self.error.setStyleSheet('color:#ba452c')
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        footer=QHBoxLayout()
        self.info=QPushButton('Info')
        self.info.setObjectName('equidistantInfo')
        self.info.setIcon(bulb_icon())
        self.info.clicked.connect(self.show_info)
        footer.addWidget(self.info)
        footer.addStretch(1)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Apply|QDialogButtonBox.StandardButton.Cancel)
        apply=self.buttons.button(QDialogButtonBox.StandardButton.Apply)
        apply.setStyleSheet('QPushButton:enabled {background:#e4f3e7; border:1px solid #8ab796; padding:4px 12px;}')
        cancel=self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel.setStyleSheet('QPushButton:enabled {background:#f9e6e6; border:1px solid #ba8888; padding:4px 12px;}')
        apply.clicked.connect(self._apply)
        self.buttons.rejected.connect(self.reject)
        footer.addWidget(self.buttons)
        layout.addLayout(footer)

    def show_info(self):
        QMessageBox.information(self,'Make equidistant traces',HELP_TEXT)

    def _apply(self):
        value=float(self.spacing.value())
        max_gap=float(self.max_gap.value())
        method=self.method.currentData()
        if not math.isfinite(value) or value<=0 or not math.isfinite(max_gap) or max_gap<=0 or method not in ('nearest','linear'):
            self.error.setText('Choose a positive spacing, a sampling method and a positive GPS gap limit.')
            self.error.show()
            return
        self.settings={'spacing_m':value,'method':method,'max_gap_m':max_gap}
        self.error.hide()
        self.accept()
