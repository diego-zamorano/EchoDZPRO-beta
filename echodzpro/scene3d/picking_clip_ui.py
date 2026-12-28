"""Selection-only dialog for a future display clip by picking.

This dialog does not read or modify a scene, a project, or acquisition data.
The caller owns validation and execution of the returned entry/horizon IDs.
"""
from dataclasses import dataclass

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHeaderView,
                               QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout)


@dataclass(frozen=True, slots=True)
class PickingOption:
    horizon_id: int
    name: str


@dataclass(frozen=True, slots=True)
class PickingClipEntry:
    entry_id: str
    file_name: str
    horizons: tuple[PickingOption, ...]


class PickingClipDialog(QDialog):
    """Collect an explicit horizon per selected file; exclude by default."""
    def __init__(self, entries, parent=None):
        super().__init__(parent)
        items=tuple(entries)
        if len(items)>1000:
            raise ValueError('Too many files for picking selection.')
        ids=set()
        for entry in items:
            if (not isinstance(entry,PickingClipEntry) or not isinstance(entry.entry_id,str)
                    or not entry.entry_id or len(entry.entry_id)>1024 or entry.entry_id in ids
                    or not isinstance(entry.file_name,str) or not entry.file_name
                    or len(entry.file_name)>4096 or not isinstance(entry.horizons,tuple)):
                raise ValueError('Invalid or duplicate file selection identity.')
            ids.add(entry.entry_id);horizon_ids=set()
            for horizon in entry.horizons:
                if (not isinstance(horizon,PickingOption) or type(horizon.horizon_id) is not int
                        or horizon.horizon_id<1 or horizon.horizon_id in horizon_ids
                        or not isinstance(horizon.name,str) or not horizon.name or len(horizon.name)>1024):
                    raise ValueError('Invalid or duplicate picking identity.')
                horizon_ids.add(horizon.horizon_id)
        self.selection=None
        self._entries=items
        self._combos={}
        self.setWindowTitle('Hide above by picking')
        self.resize(700,min(620,210+len(items)*34))
        layout=QVBoxLayout(self)
        explanation=QLabel('Choose a picking for each file to include. Files left as “Do not clip” '
                           'remain unchanged. Missing picking values are not interpolated.')
        explanation.setWordWrap(True);layout.addWidget(explanation)
        self.table=QTableWidget(len(items),2,self)
        self.table.setObjectName('pickingClipTable')
        self.table.setHorizontalHeaderLabels(['File','Picking'])
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for row,entry in enumerate(items):
            name=QTableWidgetItem(entry.file_name);name.setToolTip(entry.file_name)
            self.table.setItem(row,0,name)
            combo=QComboBox(self.table);combo.setObjectName(f'pickingClipChoice_{row}')
            if entry.horizons:
                combo.addItem('Do not clip',None)
                for horizon in entry.horizons:
                    combo.addItem(f'P{horizon.horizon_id} | {horizon.name}',horizon.horizon_id)
            else:
                combo.addItem('No picking available',None);combo.setEnabled(False)
                combo.setToolTip('This file has no eligible picking and will remain unchanged.')
            combo.currentIndexChanged.connect(self._update_summary)
            self.table.setCellWidget(row,1,combo);self._combos[entry.entry_id]=combo
        layout.addWidget(self.table)
        self.summary=QLabel(self);self.summary.setObjectName('pickingClipSummary')
        layout.addWidget(self.summary)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Apply|QDialogButtonBox.StandardButton.Cancel,self)
        self.buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self.accept)
        self.buttons.rejected.connect(self.reject);layout.addWidget(self.buttons)
        self._update_summary()

    def _update_summary(self, *_):
        selected=sum(combo.currentData() is not None for combo in self._combos.values())
        missing=sum(not entry.horizons for entry in self._entries)
        self.summary.setText(f'{selected} selected · {len(self._entries)-selected} unchanged'
                             + (f' · {missing} without picking' if missing else ''))
        self.buttons.button(QDialogButtonBox.StandardButton.Apply).setEnabled(selected>0)

    def accept(self):
        selected={entry.entry_id:self._combos[entry.entry_id].currentData() for entry in self._entries
                  if self._combos[entry.entry_id].currentData() is not None}
        if not selected:return
        self.selection=selected
        super().accept()

    def reject(self):
        self.selection=None
        super().reject()
