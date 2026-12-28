"""Dialog for a scene-only vertical displacement of a single layer."""
from PySide6.QtWidgets import QDialog,QDialogButtonBox,QFormLayout,QLabel,QLineEdit,QPushButton,QVBoxLayout

from .geometry import SceneError
from .vertical_offset import VerticalDisplayOffset


class VerticalOffsetDialog(QDialog):
    def __init__(self, layer_key, current_offset_m=0., parent=None):
        super().__init__(parent)
        current=VerticalDisplayOffset(layer_key,current_offset_m)
        self.setWindowTitle('Change vertical position')
        self._layer_key=layer_key
        self.offset=None
        layout=QVBoxLayout(self)
        notice=QLabel('Move this layer visually relative to its native placement. '
            'This offset does not establish an elevation or datum. Measurements '
            'between independently positioned layers require a verified common reference.')
        notice.setWordWrap(True);layout.addWidget(notice)
        form=QFormLayout();self.input=QLineEdit(f'{current.offset_m:g}')
        self.input.setObjectName('verticalOffsetMeters3D')
        form.addRow('Display offset (m)',self.input);layout.addLayout(form)
        reset=QPushButton('Reset offset');reset.setObjectName('resetVerticalOffset3D')
        reset.clicked.connect(lambda:self.input.setText('0'));layout.addWidget(reset)
        self.error=QLabel();self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def accept(self):
        self.offset=None
        try:offset=VerticalDisplayOffset(self._layer_key,self.input.text())
        except SceneError as exc:
            self.error.setText(str(exc));return
        self.offset=offset
        super().accept()

    def reject(self):
        self.offset=None
        super().reject()
