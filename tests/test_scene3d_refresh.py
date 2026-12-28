import os
from threading import Event

import pytest


def test_refresh_request_from_child_uses_controller(qtbot,monkeypatch):
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    controller=SceneProcess(window);calls=[]
    class Socket:
        def readAll(self):return b'REFRESH\n'
        def deleteLater(self):pass
    controller.socket=Socket()
    monkeypatch.setattr(controller,'request_refresh',lambda:calls.append(True))
    controller._receive();assert calls==[True]
    controller._cleanup()


def test_3d_scene_menu_can_request_sidevu_and_recorded_bottom(qtbot,monkeypatch):
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    controller=SceneProcess(window);calls=[]
    class Socket:
        def readAll(self):return b'MODE:sidevu:\nMODE:bottom:\n'
        def deleteLater(self):pass
    controller.socket=Socket()
    monkeypatch.setattr(controller,'request_refresh',lambda camera=None,**kwargs:calls.append(kwargs))
    monkeypatch.setattr(controller,'request_recorded_bottom',lambda:calls.append('bottom'))
    controller._receive()
    assert calls==[{'with_sidevu':True,'with_recorded_bottom':False},'bottom']
    controller._cleanup()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_3d_starts_without_basemap_even_when_2d_has_one(qtbot,monkeypatch):
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.open_demo();window.track_plot.basemap=True
    window.actions['scene3d'].trigger();controller=window._scene3d_process
    qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=30000)
    assert controller.ready and controller._cursor_scene['basemap_enabled'] is False
    assert window.track_plot.basemap is True
    controller.stop();window._dirty=False;window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_refresh_keeps_old_scene_until_replacement_is_ready(qtbot,monkeypatch):
    from PySide6.QtCore import QProcess
    from PySide6.QtWidgets import QMessageBox
    import echodzpro.scene3d.launch as launch
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.open_demo();window.actions['scene3d'].trigger();old=window._scene3d_process
    qtbot.waitUntil(lambda:old.ready or (old.job is None and old.process is None),timeout=30000)
    assert old.ready
    old_process=old.process;project=window.session.project
    window.actions['add'].trigger()
    from echodzpro.picking.catalog import Pick
    profile=window.session.active.profile;horizon_id=window.session.selected_horizon.id
    updates=tuple((profile.key_at(i),Pick.for_profile(profile,2.0)) for i in (10,20,30))
    window._commit_picks(updates,'Refresh test picking',window._picking_context())
    qtbot.waitUntil(lambda:old._snapshot_ack is True,timeout=10000)
    entered,release=Event(),Event();original=launch._payload
    def delayed(*args,**kwargs):
        entered.set();assert release.wait(20)
        return original(*args,**kwargs)
    monkeypatch.setattr(launch,'_payload',delayed)
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    old.request_refresh()
    assert entered.wait(10) and window._scene3d_process is old
    assert old_process.state()==QProcess.ProcessState.Running
    release.set()
    qtbot.waitUntil(lambda:window._scene3d_process is not old and window._scene3d_process.ready,timeout=45000)
    new=window._scene3d_process
    assert new is not old and window.session.project is project and window.isEnabled()
    captured=next(e for e in new._snapshot_state[1][0] if e.id==window.session.active.id)
    assert captured.catalog.get(horizon_id).picks
    qtbot.waitUntil(lambda:new._snapshot_ack is False,timeout=10000)
    new.stop();window._dirty=False;window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_failed_or_cancelled_refresh_preserves_old_scene(qtbot,monkeypatch):
    from PySide6.QtCore import QProcess
    from PySide6.QtWidgets import QMessageBox
    import echodzpro.scene3d.launch as launch
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.open_demo();window.actions['scene3d'].trigger();old=window._scene3d_process
    qtbot.waitUntil(lambda:old.ready or (old.job is None and old.process is None),timeout=30000)
    assert old.ready
    process=old.process
    original_payload=launch._payload
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.No)
    old.request_refresh();assert old._replacement is None and process.state()==QProcess.ProcessState.Running
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    def fail(*args,**kwargs):raise RuntimeError('Simulated build failure')
    monkeypatch.setattr(launch,'_payload',fail)
    old.request_refresh()
    qtbot.waitUntil(lambda:old._replacement is None,timeout=15000)
    assert window._scene3d_process is old and process.state()==QProcess.ProcessState.Running
    monkeypatch.setattr(launch,'_payload',original_payload)
    def fail_start(*args,**kwargs):raise RuntimeError('Simulated child launch failure')
    monkeypatch.setattr(launch.SceneProcess,'_start_process',fail_start)
    old.request_refresh()
    qtbot.waitUntil(lambda:old._replacement is None,timeout=15000)
    assert window._scene3d_process is old and process.state()==QProcess.ProcessState.Running
    entered,release=Event(),Event()
    def delayed(*args,**kwargs):
        entered.set();assert release.wait(10);kwargs['check']()
    monkeypatch.setattr(launch,'_payload',delayed)
    old.request_refresh();assert entered.wait(5)
    old._replacement.job.reject();release.set()
    qtbot.waitUntil(lambda:old._replacement is None,timeout=15000)
    assert window._scene3d_process is old and process.state()==QProcess.ProcessState.Running
    old.stop();window._dirty=False;window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_closing_old_view_cancels_pending_replacement(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    import echodzpro.scene3d.launch as launch
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.open_demo();window.actions['scene3d'].trigger();old=window._scene3d_process
    qtbot.waitUntil(lambda:old.ready or (old.job is None and old.process is None),timeout=30000)
    assert old.ready
    entered,release=Event(),Event()
    def delayed(*args,**kwargs):
        entered.set();assert release.wait(10);kwargs['check']()
    monkeypatch.setattr(launch,'_payload',delayed)
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    old.request_refresh();assert entered.wait(5)
    candidate=old._replacement
    old.stop();release.set()
    qtbot.waitUntil(lambda:candidate.job is None,timeout=15000)
    assert window._scene3d_process is old and old.process is None and not old.ready
    window._dirty=False;window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_refresh_button_is_available_only_when_connected(qtbot):
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window)
    assert not window._refresh_button.isEnabled()
    calls=[];window._refresh_callback=lambda:calls.append(True)
    window._refresh_button.setEnabled(True);window._refresh_button.click()
    assert calls==[True]
    window.close()


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_RSD') and os.getenv('ECHODZPRO_TEST_TXT')),
                    reason='Native VTK, real RSD and real seismic TXT required')
def test_refresh_preserves_explicit_sidevu_selection_in_mixed_project(qtbot,tmp_path,monkeypatch):
    import hashlib
    from pathlib import Path
    import numpy as np
    from PySide6.QtWidgets import QDialog,QInputDialog,QMessageBox
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry,Project
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.scene3d.sidevu_reference_ui import SideVuReferenceDialog
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    paths=[Path(os.environ['ECHODZPRO_TEST_RSD']),Path(os.environ['ECHODZPRO_TEST_TXT'])]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(path) for path in paths]
    rsd=import_rsd(paths[0],cache_directory=tmp_path).project;entries=[]
    for original in rsd.entries:
        if original.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU,Modality.SIDEVU):
            profile=original.profile.take_traces(np.arange(min(256,original.profile.shape[1])))
            entries.append(Entry.create(original.profile.source.stream,paths[0],profile))
    profile=read_bubbles_txt(paths[1],cache_directory=tmp_path).profile
    seismic=Entry.create('seismic',paths[1],profile.take_traces(np.arange(min(256,profile.shape[1]))))
    project=Project([*entries,seismic],active_id=seismic.id)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    monkeypatch.setattr(QInputDialog,'getItem',lambda parent,title,label,items,current,editable:(items[0],True))
    monkeypatch.setattr(SideVuReferenceDialog,'exec',lambda self:QDialog.DialogCode.Accepted)
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.attach_project(project);window.show()
    # This real mixed-project test is offline; no user coordinates should be
    # sent to a tile provider by a spawned 3D process.
    window.track_plot.basemap=False
    old=SceneProcess(window);window._scene3d_process=old
    old.open(with_sidevu=True)
    qtbot.waitUntil(lambda:old.ready or (old.job is None and old.process is None),timeout=120000)
    assert old.ready and len(old._cursor_scene['sidevu'])==2,window.statusBar().currentMessage()
    window.actions['add'].trigger()
    from echodzpro.picking.catalog import Pick
    horizon_id=window.session.selected_horizon.id
    updates=tuple((seismic.profile.key_at(i),Pick.for_profile(seismic.profile,2.0)) for i in (10,11,12))
    window._commit_picks(updates,'Refresh real picking',window._picking_context())
    old.request_refresh()
    qtbot.waitUntil(lambda:window._scene3d_process is not old and window._scene3d_process.ready,timeout=120000)
    new=window._scene3d_process
    side_id=next(e.id for e in entries if e.profile.modality is Modality.SIDEVU)
    assert len(new._cursor_scene['sidevu'])==2 and all(item['entry_id']==side_id for item in new._cursor_scene['sidevu'])
    assert any(h['entry_id']==seismic.id and h['horizon_id']==horizon_id and h['vertices']
               for h in new._cursor_scene['horizons'])
    assert window.session.active.id==seismic.id and window.session.project is project
    new.stop();window._dirty=False;window.close()
    assert [digest(path) for path in paths]==before
