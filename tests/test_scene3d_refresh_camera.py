import os
import pytest

CAMERA={'position':[10.,20.,30.], 'focal_point':[2.,3.,4.], 'view_up':[0.,0.,1.],
        'parallel':True, 'parallel_scale':25., 'view_angle':40., 'exaggeration':2.5}


def test_camera_rejects_invalid_values_and_frame_changes():
    from echodzpro.scene3d.camera_snapshot import validate_camera,same_frame
    assert validate_camera(CAMERA)==CAMERA
    for key,value in [('position',[float('nan'),0,0]),('view_up',[0,0,0]),('exaggeration',101),('parallel',1)]:
        with pytest.raises(ValueError):validate_camera({**CAMERA,key:value})
    frame={'local_crs':'EPSG:1234','origin_lon':1.,'origin_lat':2.,'local_origin_xy':None}
    assert same_frame(frame,dict(frame))
    assert not same_frame(frame,{**frame,'origin_lon':2.})
    assert not same_frame(frame,{})


def test_changed_frame_never_sends_camera(qtbot):
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    candidate=SceneProcess(window);promoted=[]
    class Parent:
        def _promote_refresh(self,child):promoted.append(child)
    class Socket:
        def write(self,data):raise AssertionError('Camera must not cross frames')
    frame={'local_crs':'EPSG:1234','origin_lon':1.,'origin_lat':2.,'local_origin_xy':None}
    candidate._refresh_parent=Parent();candidate._refresh_camera=CAMERA
    candidate._refresh_frame=frame;candidate._cursor_scene={**frame,'origin_lon':3.};candidate.socket=Socket()
    candidate._ready_refresh()
    assert promoted==[candidate] and not candidate._camera_restored
    candidate.socket=None;candidate._refresh_parent=None;candidate._retire()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_vtk_camera_roundtrip_and_exaggeration(qtbot):
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._restore_camera(CAMERA)
    assert window._capture_camera()==CAMERA
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_refresh_transfers_camera_between_matching_frames(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.open_demo();window.actions['scene3d'].trigger();old=window._scene3d_process
    qtbot.waitUntil(lambda:old.ready,timeout=30000)
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Yes)
    old.request_refresh(CAMERA)
    qtbot.waitUntil(lambda:window._scene3d_process is not old and window._scene3d_process.ready,timeout=45000)
    new=window._scene3d_process
    assert new._camera_restored and not new._camera_waiting
    new.stop();window._dirty=False;window.close()
