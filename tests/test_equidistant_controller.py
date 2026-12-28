from PySide6.QtWidgets import QDialog,QFileDialog,QMessageBox
from echodzpro.projects import Project,save_project
from echodzpro.readers.rsd_project import reopen_rsd
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_equidistant import EquidistantDialog
from echodzpro.ui.qt_tiles import TileLayer
from test_merge_026 import file


def test_processing_action_creates_imports_and_reopens_derived_profile(tmp_path,qtbot,monkeypatch):
    entry=file(tmp_path,'source.txt',1,30)
    original=entry.path.read_bytes()
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.attach_project(Project([entry]));window.show();qtbot.waitExposed(window)
    action=window.processing_panel.equidistant_action
    assert action.isVisible() and action.isEnabled()
    monkeypatch.setattr(window.track_plot,'source_reference',lambda profile:'EPSG:4326')
    def accept(dialog):
        dialog.settings={'spacing_m':5.,'method':'linear','max_gap_m':50.}
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(EquidistantDialog,'exec',accept)
    out=tmp_path/'result.sgy'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:(str(out),''))
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:QMessageBox.StandardButton.Yes)
    errors=[];monkeypatch.setattr(QMessageBox,'warning',lambda *args:errors.append(args[2]))
    action.trigger()
    assert not errors and window.session.active.path==out
    assert len(window.session.active.catalog.get(1).picks)>0
    assert (tmp_path/'result.sgy.equidistance.json').exists() and (tmp_path/'result.epick').exists()
    project=save_project(window.session.project,tmp_path/'result.echo')
    restored=reopen_rsd(project,mixed=True).project
    assert len(restored.entries)==2
    generated=next(e for e in restored.entries if e.path==out)
    assert len(generated.catalog.get(1).picks)==len(window.session.active.catalog.get(1).picks)
    assert entry.path.read_bytes()==original


def test_radar_processing_action_and_rsd_visibility(tmp_path,qtbot,monkeypatch):
    from dataclasses import replace
    from echodzpro.picking import Pick
    from echodzpro.readers.rsd_project import import_recording
    from test_rsd_picking import synthetic
    from echodzpro.projects import Entry
    path=tmp_path/'radar.txt'
    path.write_bytes(b'TRAZA T180025.00 S3435.69895 W07021.55442 Z3199.5 0x000000010000000200000003\n'
                     b'TRAZA T180027.00 S3435.69894 W07021.55441 Z3199.5 0x000000040000000500000006\n')
    entry=import_recording(path,dat_options={'samples':3,'dt_ns':12.5}).project.entries[0]
    catalog=entry.catalog.edit(1,[(entry.profile.key_at(i),Pick.for_profile(entry.profile,12.5)) for i in range(2)])
    entry=replace(entry,catalog=catalog)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.attach_project(Project([entry]));window.show();qtbot.waitExposed(window)
    action=window.processing_panel.equidistant_action
    assert action.isVisible() and action.isEnabled()
    monkeypatch.setattr(window.track_plot,'source_reference',lambda profile:'EPSG:4326')
    def accept(dialog):
        dialog.settings={'spacing_m':.3,'method':'nearest','max_gap_m':50.}
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(EquidistantDialog,'exec',accept)
    out=tmp_path/'radar_result.sgy'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:(str(out),''))
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:QMessageBox.StandardButton.Yes)
    errors=[];monkeypatch.setattr(QMessageBox,'warning',lambda *args:errors.append(args[2]))
    action.trigger()
    assert not errors and window.session.active.path==out
    assert str(window.session.active.profile.modality)=='GPR' and window.session.active.catalog.get(1).picks
    window._dirty=False
    sonar=synthetic();window.attach_project(Project([Entry.create('s',tmp_path/'s.rsd',sonar)]))
    assert not window.processing_panel.equidistant_action.isVisible()
