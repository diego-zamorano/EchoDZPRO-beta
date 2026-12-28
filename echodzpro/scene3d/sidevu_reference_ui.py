"""Select a depth source for the approximate SideVu 3D plan."""
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QFormLayout,QComboBox,
    QDoubleSpinBox,QPushButton,QDialogButtonBox,QFileDialog,QMessageBox,QLabel)


class SideVuReferenceDialog(QDialog):
    def __init__(self, window, candidates):
        super().__init__(window)
        self.candidates=tuple(candidates)
        self.setWindowTitle('SideVu 3D projection')
        layout=QVBoxLayout(self);form=QFormLayout();layout.addLayout(form)
        self.source=QComboBox();self.source.setObjectName('sidevu3dDepthSource')
        self.source.addItem('Recorded RSD bottom',None)
        for entry in self.candidates:
            for horizon in entry.catalog.horizons:
                if horizon.picks:
                    self.source.addItem(f'P{horizon.id} {horizon.name} — {entry.profile.source.stream}',
                                        (entry.catalog,horizon.id))
        form.addRow('Bottom source',self.source)
        load=QPushButton('Load picking file…');load.setObjectName('sidevu3dLoadPicking')
        load.setEnabled(bool(self.candidates));layout.addWidget(load);load.clicked.connect(self.load_file)
        self.tolerance=QDoubleSpinBox();self.tolerance.setObjectName('sidevu3dTimeTolerance')
        self.tolerance.setRange(0,1000);self.tolerance.setDecimals(1);self.tolerance.setValue(40);self.tolerance.setSuffix(' ms')
        form.addRow('Time matching tolerance',self.tolerance)
        def refresh():self.tolerance.setEnabled(self.source.currentData() is not None)
        self.source.currentIndexChanged.connect(refresh);refresh()
        note=QLabel('Only matching pings with valid bottom picks are projected. '
                    'The flat plane is an approximate display, not measured bathymetry.')
        note.setWordWrap(True);layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def load_file(self):
        from echodzpro.picking.files import load_picking
        path,_=QFileDialog.getOpenFileName(self,'Choose picking file','','EchoDZPRO picking (*.epick)')
        if not path:return
        matches=[]
        for entry in self.candidates:
            try:matches.append(load_picking(entry.profile,path))
            except (ValueError,OSError):continue
        if len(matches)!=1:
            QMessageBox.warning(self,'SideVu 3D projection',
                'The file must uniquely match a Traditional or ClearVu channel of this recording.')
            return
        catalog=matches[0]; first=None
        for horizon in catalog.horizons:
            if horizon.picks:
                self.source.addItem(f'File: P{horizon.id} {horizon.name} — {catalog.profile.source.stream}',
                                    (catalog,horizon.id))
                if first is None:first=self.source.count()-1
        if first is None:
            QMessageBox.warning(self,'SideVu 3D projection','The picking file contains no picks.')
        else:self.source.setCurrentIndex(first)

    def selection(self):
        choice=self.source.currentData()
        return None if choice is None else (choice[0],choice[1],float(self.tolerance.value()))
