"""Choose a native-layer Z interval for a derived curtain view."""
import math
from PySide6.QtWidgets import QDialog,QDialogButtonBox,QFormLayout,QLabel,QLineEdit,QVBoxLayout


class CurtainClipDialog(QDialog):
    def __init__(self, z_min, z_max, reference, parent=None):
        super().__init__(parent);self.setWindowTitle('Clip curtain in native Z')
        self.interval=None
        layout=QVBoxLayout(self)
        notice=QLabel('Create a separate display layer. Limits use the native Z of the selected curtain, '
            'in metres before vertical exaggeration or placement. Edge geometry is interpolated; '
            'it is not a new measurement. Select profile is unavailable on the clipped layer; '
            'use the original curtain for trace selection. Other layers and the source remain unchanged.\nReference: '+str(reference))
        notice.setWordWrap(True);layout.addWidget(notice)
        form=QFormLayout();self.low=QLineEdit(f'{z_min:.9g}');self.high=QLineEdit(f'{z_max:.9g}')
        self.low.setObjectName('curtainClipMin');self.high.setObjectName('curtainClipMax')
        form.addRow('Minimum native Z (m)',self.low);form.addRow('Maximum native Z (m)',self.high)
        layout.addLayout(form)
        self.error=QLabel();self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def accept(self):
        try:low,high=float(self.low.text()),float(self.high.text())
        except ValueError:self.error.setText('Enter numeric Z limits.');return
        if not math.isfinite(low) or not math.isfinite(high) or low>=high:
            self.error.setText('Minimum must be finite and smaller than maximum.');return
        self.interval=(low,high);super().accept()
