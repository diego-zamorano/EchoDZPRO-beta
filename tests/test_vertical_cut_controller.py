import pytest
from PySide6.QtWidgets import QDialog,QFileDialog,QMessageBox
from echodzpro.projects import Project,save_project
from echodzpro.readers.rsd_project import reopen_rsd
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_vertical_cut import VerticalCutDialog
from echodzpro.ui.qt_tiles import TileLayer
from test_merge_026 import file


def test_vertical_cut_menu_creates_imports_and_reopens(tmp_path,qtbot,monkeypatch):
    import numpy as np
    entry=file(tmp_path,'source.txt',1,30); original=entry.path.read_bytes()
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.attach_project(Project([entry]));window.show();qtbot.waitExposed(window)
    action=window.actions['cut_vertical'];assert action.isEnabled()
    assert action in window.processing_panel.menu.actions()
    monkeypatch.setattr(window.track_plot,'source_reference',lambda profile:'EPSG:4326')
    def accept(dialog):
        dialog.settings={'start':0.,'end':.5,'unit':'ms','actual_start':0.,'actual_end':.5,'start_index':0,'stop_index':5}
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(VerticalCutDialog,'exec',accept)
    out=tmp_path/'result.sgy'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:(str(out),''))
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:QMessageBox.StandardButton.Yes)
    errors=[];monkeypatch.setattr(QMessageBox,'warning',lambda *args:errors.append(args[2]))
    action.trigger()
    assert not errors
    assert window.session.active.path==out and len(window.session.entries)==2
    profile=window.session.active.profile
    assert profile.shape==(5,4)
    np.testing.assert_array_equal(profile.amplitudes,entry.profile.amplitudes[:5,:])
    np.testing.assert_allclose(profile.sample_axes[0].values,[0,.125,.25,.375,.5])
    assert len(window.session.active.catalog.get(1).picks)==4
    assert (tmp_path/'result.sgy.verticalcrop.json').exists() and (tmp_path/'result.epick').exists()
    project=save_project(window.session.project,tmp_path/'result.echo')
    restored=reopen_rsd(project,mixed=True).project
    generated=next(e for e in restored.entries if e.path==out)
    assert generated.profile.shape==(5,4) and len(generated.catalog.get(1).picks)==4
    assert entry.path.read_bytes()==original


def test_reject_non_integer_start_before_save(tmp_path,qtbot,monkeypatch):
    entry=file(tmp_path,'source.txt',1,30)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.attach_project(Project([entry]));window.show();qtbot.waitExposed(window)
    def accept(dialog):
        dialog.settings={'start':.125,'end':.5,'unit':'ms','actual_start':.125,'actual_end':.5,'start_index':1,'stop_index':5}
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(VerticalCutDialog,'exec',accept)
    errors=[];monkeypatch.setattr(QMessageBox,'warning',lambda *args:errors.append(args[2]))
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:pytest.fail('Should fail before save dialog'))
    window.actions['cut_vertical'].trigger()
    assert len(errors)==1 and 'integer millisecond' in errors[0]


def test_vertical_cut_radar_import_and_pickings(tmp_path,qtbot,monkeypatch):
    from dataclasses import replace
    from echodzpro.picking import Pick
    from echodzpro.readers.rsd_project import import_recording
    path=tmp_path/'radar.txt'
    path.write_bytes(b'TRAZA T180025.00 S3435.69895 W07021.55442 Z3199.5 0x000000010000000200000003\n'
                     b'TRAZA T180027.00 S3435.69894 W07021.55441 Z3199.5 0x000000040000000500000006\n')
    entry=import_recording(path,dat_options={'samples':3,'dt_ns':12.5}).project.entries[0]
    entry=replace(entry,catalog=entry.catalog.edit(1,[(entry.profile.key_at(i),Pick.for_profile(entry.profile,12.5)) for i in range(2)]))
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.attach_project(Project([entry]));window.show();qtbot.waitExposed(window)
    monkeypatch.setattr(window.track_plot,'source_reference',lambda profile:'EPSG:4326')
    def accept(dialog):
        dialog.settings={'start':0.,'end':12.5,'unit':'ns','actual_start':0.,'actual_end':12.5,'start_index':0,'stop_index':2}
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(VerticalCutDialog,'exec',accept)
    out=tmp_path/'radar_cut.sgy'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:(str(out),''))
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:QMessageBox.StandardButton.Yes)
    errors=[];monkeypatch.setattr(QMessageBox,'warning',lambda *args:errors.append(args[2]))
    window.actions['cut_vertical'].trigger()
    assert not errors and window.session.active.path==out
    assert str(window.session.active.profile.modality)=='GPR'
    assert window.session.active.profile.shape==(2,2)
    assert len(window.session.active.catalog.get(1).picks)==2
