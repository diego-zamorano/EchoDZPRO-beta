import json
import os
import numpy as np
import pytest
from echodzpro.scene3d.geometry import build_scene
from echodzpro.scene3d.live_cursor import cursor_position
from test_scene3d_waypoints import example


def test_cursor_uses_exact_gps_and_does_not_fill_missing_positions():
    from pyproj import Transformer
    entry=example();p=entry.profile;scene=build_scene([entry],{p.source:'EPSG:4326'},entry.id,max_points=4)
    descriptor={'origin_lon':scene.origin_lon,'origin_lat':scene.origin_lat,'local_crs':scene.local_crs}
    cache={};position=cursor_position(p,1,'EPSG:4326',descriptor,cache=cache)
    x,y=Transformer.from_crs('EPSG:4326',scene.local_crs,always_xy=True).transform(-72.99999,-50.)
    np.testing.assert_allclose(position,(x,y,0.),atol=1e-6)
    assert len(cache)==1 and cursor_position(p,2,'EPSG:4326',descriptor,cache=cache) is None
    assert cursor_position(p,1,None,descriptor) is None


def test_outgoing_cursor_throttles_and_drops_stale_sources(qtbot,monkeypatch):
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False));window.open_demo()
    entry=window.session.active;profile=entry.profile
    controller=SceneProcess(window)
    class Socket:
        def __init__(self):self.messages=[]
        def bytesToWrite(self):return 0
        def write(self,data):self.messages.append(data);return len(data)
        def flush(self):pass
        def deleteLater(self):pass
    socket=Socket();controller.socket=socket;controller.ready=True
    ref=window.track_plot.source_reference(profile)
    scene=build_scene([entry],{profile.source:ref},entry.id,max_points=64)
    controller._cursor_scene={'origin_lon':scene.origin_lon,'origin_lat':scene.origin_lat,
                              'local_crs':scene.local_crs,'local_origin_xy':scene.local_origin_xy}
    controller._cursor_profiles={id(profile):(profile,entry.id,ref,window.session.project)}
    controller._queue_cursor((profile,0));controller._queue_cursor((profile,1));controller._send_cursor()
    message=json.loads(socket.messages[-1]);assert message['value']['entry_id']==entry.id
    assert message['value']['position'][2]==0
    controller._queue_cursor((object(),1));controller._send_cursor()
    assert json.loads(socket.messages[-1])['value'] is None
    monkeypatch.setattr(window.track_plot,'source_reference',lambda profile:'EPSG:4326' if ref is None else None)
    controller._queue_cursor((profile,1));controller._send_cursor()
    assert json.loads(socket.messages[-1])['value'] is None
    controller._cleanup()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_cursor_visibility_tracks_visible_source_and_is_transient(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    entry=example();p=entry.profile;payload=_payload([entry],{p.source:'EPSG:4326'},entry.id)
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._set_live_cursor((entry.id,[1.,2.,0.]))
    assert window._live_cursor_actor.GetVisibility() and window._live_cursor_actor.GetPosition()==(1.,2.,0.)
    assert all(row[0].text(0)!='2D GPS' for row in window._scene_layers)
    navigation=next(row for row in window._scene_layers if row[0].parent().text(0)=='Navigation')
    navigation[0].setCheckState(0,Qt.CheckState.Unchecked);assert not window._live_cursor_actor.GetVisibility()
    navigation[0].setCheckState(0,Qt.CheckState.Checked);assert window._live_cursor_actor.GetVisibility()
    window._set_live_cursor(None);assert not window._live_cursor_actor.GetVisibility()
    with pytest.raises(ValueError):window._set_live_cursor((entry.id,[1.,2.,5.]))
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_live_cursor_reaches_independent_3d_process(qtbot):
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.open_demo();project=window.session.project;profile=window.session.active.profile
    window.actions['scene3d'].trigger();controller=window._scene3d_process
    qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=30000)
    assert controller.ready,window.statusBar().currentMessage()
    window.plot.trace_hovered.emit((profile,0))
    qtbot.waitUntil(lambda:controller._cursor_ack is True,timeout=10000)
    window.plot.trace_hovered.emit(None)
    qtbot.waitUntil(lambda:controller._cursor_ack is False,timeout=10000)
    assert window.session.project is project and window.isEnabled()
    controller.stop()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_closing_and_reopening_keeps_same_3d_process(qtbot):
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.open_demo();window.actions['scene3d'].trigger();controller=window._scene3d_process
    qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=30000)
    assert controller.ready,window.statusBar().currentMessage()
    process=controller.process;pid=process.processId()
    controller.socket.write(b'HIDE\n');controller.socket.flush()
    qtbot.waitUntil(lambda:controller._visibility_ack=='HIDDEN',timeout=10000)
    assert controller.process is process and process.processId()==pid
    window.actions['scene3d'].trigger()
    qtbot.waitUntil(lambda:controller._visibility_ack=='SHOWN',timeout=10000)
    assert controller.process is process and process.processId()==pid
    controller.stop();assert controller.process is None
    window._dirty=False;window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_hidden_scene_keeps_camera_and_layer_state(qtbot):
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    entry=example();profile=entry.profile
    scene=create_window(_payload([entry],{profile.source:'EPSG:4326'},entry.id))
    qtbot.addWidget(scene);scene.showMaximized();scene._vtk_widget.Initialize()
    scene._retain_on_close=True
    row=scene._scene_layers[0];row[2].setValue(37)
    camera=scene._vtk_renderer.GetActiveCamera();camera.Azimuth(13)
    position=tuple(camera.GetPosition());actor=row[1]
    scene.close();assert not scene.isVisible() and not scene._vtk_closed
    scene.showMaximized();assert scene.isMaximized()
    assert row[1] is actor and actor.GetProperty().GetOpacity()==pytest.approx(.37)
    assert tuple(camera.GetPosition())==position
    scene._force_close=True;scene.close();assert scene._vtk_closed


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_viewport_redraw_is_scheduled_after_restoring_window(qtbot):
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    entry=example();profile=entry.profile
    scene=create_window(_payload([entry],{profile.source:'EPSG:4326'},entry.id))
    qtbot.addWidget(scene);scene.showMaximized();scene._vtk_widget.Initialize()
    observed=[];scene._viewport_redraw.timer.timeout.connect(lambda:observed.append(True))
    scene._retain_on_close=True;scene.close();assert not scene.isVisible()
    scene.showMaximized();qtbot.waitUntil(lambda:bool(observed),timeout=3000)
    assert not scene._vtk_closed
    scene._force_close=True;scene.close()


@pytest.mark.skipif(not (os.environ.get('ECHODZPRO_TEST_RSD') and os.environ.get('ECHODZPRO_TEST_TXT')),
                    reason='Real RSD and seismic profiles required')
def test_real_rsd_and_seismic_cursor_positions_are_exact(tmp_path):
    import hashlib
    from pathlib import Path
    from pyproj import Transformer
    from echodzpro.domain.profile import Modality
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.projects import Entry
    paths=[Path(os.environ['ECHODZPRO_TEST_RSD']),Path(os.environ['ECHODZPRO_TEST_TXT'])]
    def digest(p):
        with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(p) for p in paths]
    project=import_rsd(paths[0],cache_directory=tmp_path).project
    sonar=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    seismic=Entry.create('seismic',paths[1],read_bubbles_txt(paths[1],cache_directory=tmp_path).profile)
    for entry in (sonar,seismic):
        p=entry.profile;scene=build_scene([entry],{p.source:'EPSG:4326'},entry.id,max_points=128)
        descriptor={'origin_lon':scene.origin_lon,'origin_lat':scene.origin_lat,'local_crs':scene.local_crs}
        j=int(np.flatnonzero(p.coordinates.horizontal_valid)[len(np.flatnonzero(p.coordinates.horizontal_valid))//2])
        position=cursor_position(p,j,'EPSG:4326',descriptor)
        expected=Transformer.from_crs('EPSG:4326',scene.local_crs,always_xy=True).transform(float(p.coordinates.x[j]),float(p.coordinates.y[j]))
        np.testing.assert_allclose(position,[*expected,0.],atol=1e-6)
    assert [digest(p) for p in paths]==before
