import os
from pathlib import Path
import pytest
from PySide6.QtWidgets import QMessageBox

from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.ui.qt_overwrite import confirm_outputs, publish_outputs


def test_confirm_no_and_protect_sources(tmp_path,monkeypatch):
    source=tmp_path/'source.sgy';source.write_bytes(b'original')
    old=tmp_path/'result.sgy';old.write_bytes(b'old')
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**kw:QMessageBox.StandardButton.No)
    assert confirm_outputs(None,[old],[source]) is None
    assert old.read_bytes()==b'old'
    with pytest.raises(ValueError,match='original source'):confirm_outputs(None,[source],[source])
    alias=tmp_path/'alias.sgy';os.link(source,alias)
    with pytest.raises(ValueError,match='original source'):confirm_outputs(None,[alias],[source])


def test_replace_with_companion_and_cancel_keeps_previous(tmp_path,monkeypatch):
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**kw:QMessageBox.StandardButton.Yes)
    dest=tmp_path/'out.sgy';side=tmp_path/'out.sgy.merge.json'
    dest.write_bytes(b'old data');side.write_bytes(b'old side')
    staged=tmp_path/'new';staged.write_bytes(b'new data')
    staged_side=tmp_path/'new-side';staged_side.write_bytes(b'new side')
    state=confirm_outputs(None,[dest,side],[])
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):publish_outputs([(staged,dest),(staged_side,side)],state,tmp_path,token)
    assert dest.read_bytes()==b'old data' and side.read_bytes()==b'old side'
    # Remove rollback links created before cancellation.
    (tmp_path/'backup-0').unlink();(tmp_path/'backup-1').unlink()
    publish_outputs([(staged,dest),(staged_side,side)],state,tmp_path,CancellationToken())
    assert dest.read_bytes()==b'new data' and side.read_bytes()==b'new side'


def test_publish_rolls_back_if_second_replace_fails(tmp_path,monkeypatch):
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**kw:QMessageBox.StandardButton.Yes)
    dest=tmp_path/'out.sgy';side=tmp_path/'out.sgy.merge.json'
    dest.write_bytes(b'old data');side.write_bytes(b'old side')
    one=tmp_path/'one';one.write_bytes(b'new data')
    two=tmp_path/'two';two.write_bytes(b'new side')
    state=confirm_outputs(None,[dest,side],[])
    replace=os.replace
    def fail_second(src,dst):
        if str(src)==str(two):raise OSError('simulated write failure')
        return replace(src,dst)
    monkeypatch.setattr(os,'replace',fail_second)
    with pytest.raises(OSError):publish_outputs([(one,dest),(two,side)],state,tmp_path,CancellationToken())
    assert dest.read_bytes()==b'old data' and side.read_bytes()==b'old side'


def test_stale_or_changed_targets_are_never_replaced(tmp_path,monkeypatch):
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**kw:QMessageBox.StandardButton.Yes)
    dest=tmp_path/'cut.sgy';pick=tmp_path/'cut.epick'
    dest.write_bytes(b'old');pick.write_bytes(b'important')
    stage=tmp_path/'stage';stage.write_bytes(b'new')
    state=confirm_outputs(None,[dest,pick],[])
    with pytest.raises(ValueError,match='existing picking'):
        publish_outputs([(stage,dest)],state,tmp_path,CancellationToken())
    assert dest.read_bytes()==b'old' and pick.read_bytes()==b'important'
    state=confirm_outputs(None,[dest],[]);dest.write_bytes(b'changed')
    with pytest.raises(ValueError,match='changed after confirmation'):
        publish_outputs([(stage,dest)],state,tmp_path,CancellationToken())
    assert dest.read_bytes()==b'changed'


def test_import_generated_same_family_focuses_new_profile(tmp_path,qtbot,monkeypatch):
    from echodzpro.projects import Project
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    from test_merge_026 import file
    a=file(tmp_path,'first.txt',1,30)
    b=file(tmp_path,'generated.txt',5,30.2)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    monkeypatch.setattr('echodzpro.ui.coordinate_settings.resolve_import',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args)))
    window=MainWindow();qtbot.addWidget(window);window.attach_project(Project([a]))
    window._import_transaction([str(b.path)],'append',focus_imported=True)
    assert window.session.active.path == b.path
    window._dirty=False


def test_merge_dialog_confirmation_and_replace(tmp_path,qtbot,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFileDialog
    from echodzpro.projects import Project
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_merge import MergeDialog
    from echodzpro.ui.qt_tiles import TileLayer
    from test_merge_026 import file
    entries=[file(tmp_path,'a.txt',1,30),file(tmp_path,'b.txt',5,30.024)]
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window);window.attach_project(Project(entries))
    dialog=MergeDialog(window);qtbot.addWidget(dialog)
    dialog.table.item(1,0).setCheckState(Qt.CheckState.Checked)
    out=tmp_path/'merged.sgy';side=tmp_path/'merged.sgy.merge.json'
    out.write_bytes(b'old');side.write_bytes(b'old archive')
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:(str(out),''))
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:QMessageBox.StandardButton.No)
    dialog.save();assert out.read_bytes()==b'old' and side.read_bytes()==b'old archive'
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args)))
    dialog.save()
    assert dialog.destination==out and import_recording(out).project.entries[0].profile.shape[1]>=8


def test_merge_import_confirmation_requests_display(tmp_path,qtbot,monkeypatch):
    from echodzpro.projects import Project
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    from test_merge_026 import file
    entry=file(tmp_path,'a.txt',1,30)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window);window.attach_project(Project([entry]))
    out=tmp_path/'merged.sgy'
    class Dialog:
        def __init__(self,parent):self.destination=out
        def exec(self):return True
        def deleteLater(self):pass
    monkeypatch.setattr('echodzpro.ui.qt_merge.MergeDialog',Dialog)
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    calls=[];monkeypatch.setattr(window,'_import_transaction',lambda *args,**kw:calls.append((args,kw)))
    window.merge_profiles()
    assert calls==[(([str(out)],'append'),{'focus_imported':True})]


def test_cut_dialog_confirms_existing_segments(tmp_path,qtbot,monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from echodzpro.projects import Project
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_cut import CutDialog
    from echodzpro.ui.qt_tiles import TileLayer
    from test_merge_026 import file
    entry=file(tmp_path,'input.txt',1,30)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window);window.attach_project(Project([entry]))
    dialog=CutDialog(window,entry);qtbot.addWidget(dialog)
    dialog.format.setCurrentIndex(dialog.format.findData('.sgy'))
    dialog.indices.setText('2');assert dialog._read_indices()
    old=tmp_path/'input_cut001.sgy';old.write_bytes(b'old')
    monkeypatch.setattr(QFileDialog,'getExistingDirectory',lambda *args: str(tmp_path))
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:QMessageBox.StandardButton.No)
    dialog._save();assert old.read_bytes()==b'old'
    answers=iter([QMessageBox.StandardButton.Yes,QMessageBox.StandardButton.No])
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:next(answers))
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args)))
    dialog._save()
    assert import_recording(old).project.entries[0].profile.shape[1]==2
    assert (tmp_path/'input_cut002.sgy').is_file()

def test_foreign_product_provenance_blocks_overwrite_and_races(tmp_path):
    dest=tmp_path/'result.sgy';side=tmp_path/'result.sgy.verticalcrop.json'
    side.write_text('existing evidence',encoding='utf-8')
    with pytest.raises(ValueError,match='provenance'):
        confirm_outputs(None,[dest,Path(str(dest)+'.merge.json')],[])
    assert side.read_text(encoding='utf-8')=='existing evidence'
    side.unlink()
    state=confirm_outputs(None,[dest,Path(str(dest)+'.merge.json')],[])
    staged=tmp_path/'stage';staged.write_bytes(b'new')
    side.write_text('arrived later',encoding='utf-8')
    with pytest.raises(ValueError,match='provenance'):
        publish_outputs([(staged,dest)],state,tmp_path,CancellationToken())
    assert not dest.exists() and side.read_text(encoding='utf-8')=='arrived later'
