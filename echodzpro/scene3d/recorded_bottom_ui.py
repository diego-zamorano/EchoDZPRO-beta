"""Explicit source selection and interpretation for relative RSD bottom."""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox,QDialog,QDialogButtonBox,QLabel,QListWidget,
                               QListWidgetItem,QVBoxLayout)
from echodzpro.domain.profile import Modality


class RecordedBottomDialog(QDialog):
    def __init__(self,entries,parent=None):
        super().__init__(parent);self.setWindowTitle('Recorded RSD bottom in 3D');self.selection=()
        self.entries=[e for e in entries if e.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU)
                      and e.profile.ping_depth is not None and np.isfinite(e.profile.ping_depth.bottom).any()]
        layout=QVBoxLayout(self)
        notice=QLabel('Choose one channel per recording. Recorded values may include instrument offsets. '
            'They will be shown as depths below the transducer, in a relative frame; this does not establish '
            'a common water level, draft, vertical datum or verified bathymetry. Missing data remain gaps.')
        notice.setWordWrap(True);layout.addWidget(notice)
        self.list=QListWidget();layout.addWidget(self.list)
        seen=set()
        # Prefer Traditional when multiple channels belong to the same recording.
        ordered=sorted(self.entries,key=lambda e:e.profile.modality is not Modality.TRADITIONAL)
        self.by_id={e.id:e for e in ordered}
        for e in ordered:
            item=QListWidgetItem(f'{e.path.name} — {e.profile.modality}',self.list)
            item.setData(Qt.ItemDataRole.UserRole,e.id);item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
            first=e.profile.source.sha256 not in seen;seen.add(e.profile.source.sha256)
            item.setCheckState(Qt.CheckState.Checked if first else Qt.CheckState.Unchecked)
        self.confirm=QCheckBox('I confirm: recorded depth is below each transducer.')
        layout.addWidget(self.confirm)
        self.error=QLabel();self.error.setWordWrap(True);layout.addWidget(self.error)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def accept(self):
        ids=[self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())
             if self.list.item(i).checkState()==Qt.CheckState.Checked]
        if not ids or not self.confirm.isChecked():
            self.error.setText('Select at least one recording and confirm the depth convention.');return
        sources=[self.by_id[i].profile.source.sha256 for i in ids]
        if len(set(sources))!=len(sources):
            self.error.setText('Select only one channel per recording to avoid duplicate bottom lines.');return
        self.selection=tuple(ids);super().accept()
