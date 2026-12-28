import hashlib
import os
from pathlib import Path

import numpy as np
import pytest


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_RSD') and os.getenv('ECHODZPRO_TEST_TXT')),
                    reason='Real RSD and seismic data required')
def test_select_sidevu_from_mixed_project_without_switching_profile(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry, Project
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import SceneProcess,_same_snapshot,_snapshot_state
    from echodzpro.scene3d.sidevu_reference_ui import SideVuReferenceDialog
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer

    paths=[Path(os.environ['ECHODZPRO_TEST_RSD']),Path(os.environ['ECHODZPRO_TEST_TXT'])]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(p) for p in paths]
    rsd=import_rsd(paths[0],cache_directory=tmp_path).project
    entries=[]
    for original in rsd.entries:
        if original.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU,Modality.SIDEVU):
            profile=original.profile.take_traces(np.arange(min(256,original.profile.shape[1])))
            entries.append(Entry.create(original.profile.source.stream,paths[0],profile))
    raw=read_bubbles_txt(paths[1],cache_directory=tmp_path).profile
    seismic=Entry.create('seismic',paths[1],raw.take_traces(np.arange(min(256,raw.shape[1]))))
    project=Project([*entries,seismic],active_id=seismic.id)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    monkeypatch.setattr(QInputDialog,'getItem',lambda parent,title,label,items,current,editable:(items[0],True))
    monkeypatch.setattr(SideVuReferenceDialog,'exec',lambda self:QDialog.DialogCode.Accepted)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.attach_project(project);window.show()
    window.track_plot.basemap=False  # The real mixed-project test is offline.
    assert window.session.active.id==seismic.id and window.actions['scene3d_sidevu'].isEnabled()
    baseline=_snapshot_state(window)
    traditional=next(e for e in entries if e.profile.modality is Modality.TRADITIONAL)
    window.session.select(traditional.id);window.refresh()
    assert _same_snapshot(baseline,_snapshot_state(window))
    window.session.select(seismic.id);window.refresh()
    controller=SceneProcess(window);captured=[]
    monkeypatch.setattr(controller,'_start_process',lambda payload:captured.append(payload))
    controller.open(with_sidevu=True)
    qtbot.waitUntil(lambda:controller.job is None,timeout=120000)
    assert captured,window.statusBar().currentMessage()
    payload=captured[0]
    assert {side['side'] for side in payload['sidevu']}=={'Port','Starboard'}
    side_id=next(e.id for e in entries if e.profile.modality is Modality.SIDEVU)
    assert all(side['entry_id']==side_id for side in payload['sidevu'])
    assert all(side['depth_method']=='recorded bottom' for side in payload['sidevu'])
    assert all('palette_name' not in side for side in payload['sidevu'])
    assert any(track['entry_id']==seismic.id and track['active'] for track in payload['tracks'])
    assert {c.get('modality') for c in payload['curtains']} >= {'Traditional','ClearVu'}
    assert window.session.active.id==seismic.id
    if os.getenv('ECHODZPRO_TEST_3D'):
        from echodzpro.scene3d.worker import create_window
        scene=create_window(payload);qtbot.addWidget(scene);scene.show();scene._vtk_widget.Initialize()
        projected=[(row,actor) for row,actor,_ in scene._scene_layers if row.parent().text(0)=='SideVu plan']
        assert len(projected)==2 and all(not actor.GetVisibility() for _,actor in projected)
        assert any(row.parent().text(0)=='Seismic curtains' and actor.GetVisibility()
                   for row,actor,_ in scene._scene_layers)
        from PySide6.QtCore import Qt
        projected[0][0].parent().setCheckState(0,Qt.CheckState.Checked)
        assert all(actor.GetVisibility() for _,actor in projected)
        candidates=scene._profile_selection_tool.actors()
        assert all(any(a is actor and entry_id==side_id for a,entry_id,_ in candidates) for _,actor in projected)
        scene._set_live_cursor((seismic.id,[1.,2.,0.]))
        assert not scene._live_cursor_actor.GetVisibility()
        scene._set_live_cursor((side_id,[1.,2.,0.]))
        assert scene._live_cursor_actor.GetVisibility()
        assert any(row.parent().text(0)=='Seismic curtains' and not actor.GetVisibility()
                   for row,actor,_ in scene._scene_layers)
        scene.close()
    monkeypatch.setattr(QInputDialog,'getItem',lambda *args:('',False))
    controller.open(with_sidevu=True)
    assert controller.job is None and len(captured)==1 and window.session.active.id==seismic.id
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    controller._select_from_scene(side_id)
    assert window.session.active.id==side_id
    controller.stop();window._dirty=False;window.close()
    assert [digest(p) for p in paths]==before
