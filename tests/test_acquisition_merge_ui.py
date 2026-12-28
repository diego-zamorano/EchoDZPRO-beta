from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QMessageBox, QProgressBar
from echodzpro.readers.io import CancellationToken
from echodzpro.readers.rsd_project import import_many, import_recording
from echodzpro.readers.rsd import index_rsd
from echodzpro.projects import Project
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_merge import AcquisitionMergeDialog
from echodzpro.ui.qt_tiles import TileLayer
import echodzpro.ui.qt_export as export_ui
from test_rsd_index import head, record


def test_rsd_merge_dialog_exports_two_segments(tmp_path, qtbot, monkeypatch):
    a=tmp_path/'a.rsd'; b=tmp_path/'b.rsd'
    a.write_bytes(head()+record(tick=100)+record(tick=150))
    b.write_bytes(head()+record(tick=200)+record(tick=250))
    project=import_many([a,b],mixed=True).project
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow(); qtbot.addWidget(window); window.attach_project(project)
    assert window.actions['merge'].isEnabled()
    dialog=AcquisitionMergeDialog(window); qtbot.addWidget(dialog)
    dialog.table.item(1,0).setCheckState(Qt.CheckState.Checked)
    out=tmp_path/'merged.rsd'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**kw:(str(out),''))
    monkeypatch.setattr(QMessageBox,'warning',lambda *a,**kw: (_ for _ in ()).throw(AssertionError(str(a))))
    class Immediate:
        def __init__(self, job, parent): self.job=job; self.bar=QProgressBar(parent)
        def execute(self): return self.job(CancellationToken(),lambda *args:None)
        def deleteLater(self): self.bar.deleteLater()
    monkeypatch.setattr(export_ui,'ExportDialog',Immediate)
    dialog.save()
    assert index_rsd(out).records['time_raw'].tolist()==[100,150,200,250]
    assert dialog.destination == out

    # A source changed after the project was loaded must never be merged.
    second=AcquisitionMergeDialog(window); qtbot.addWidget(second)
    second.table.item(1,0).setCheckState(Qt.CheckState.Checked)
    stale=tmp_path/'stale.rsd'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**kw:(str(stale),''))
    errors=[]; monkeypatch.setattr(QMessageBox,'warning',lambda *a,**kw:errors.append(a[2]))
    b.write_bytes(head()+record(tick=300)+record(tick=350))
    second.save()
    assert not stale.exists() and errors and 'changed after import' in errors[0]


def test_gpr_merge_dialog_exports_two_profiles(tmp_path, qtbot, monkeypatch):
    entries=[]
    for i in range(2):
        path=tmp_path/f'radar{i}.txt'
        path.write_bytes((f'TRAZA T18002{i}.00 S3435.69895 W07021.55442 Z3199.5 '
                          '0x000000010000000200000003\n'
                          f'TRAZA T18003{i}.00 S3435.69896 W07021.55443 Z3199.5 '
                          '0x000000040000000500000006\n').encode())
        entries.append(import_recording(path,dat_options={'samples':3,'dt_ns':12.5}).project.entries[0])
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow(); qtbot.addWidget(window); window.attach_project(Project(entries))
    assert window.actions['cut'].isEnabled() and window.actions['merge'].isEnabled()
    dialog=AcquisitionMergeDialog(window); qtbot.addWidget(dialog)
    dialog.table.item(1,0).setCheckState(Qt.CheckState.Checked)
    out=tmp_path/'merged.sgy'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**kw:(str(out),''))
    monkeypatch.setattr(QMessageBox,'warning',lambda *a,**kw: (_ for _ in ()).throw(AssertionError(str(a))))
    class Immediate:
        def __init__(self,job,parent): self.job=job; self.bar=QProgressBar(parent)
        def execute(self): return self.job(CancellationToken(),lambda *args:None)
        def deleteLater(self): self.bar.deleteLater()
    monkeypatch.setattr(export_ui,'ExportDialog',Immediate)
    dialog.save()
    assert import_recording(out).project.entries[0].profile.shape == (3,4)
