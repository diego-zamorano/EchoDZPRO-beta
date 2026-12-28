import os
import pytest
from PySide6.QtCore import QProcess

from echodzpro.scene3d.worker import validate_payload
from echodzpro.ui.main import MainWindow


def test_scene_payload_rejects_fake_height_and_invalid_segments():
    base={"version":1,"tracks":[{"name":"line","modality":"Seismics",
          "points":[[0,0,0],[1,1,0]],"segments":[[0,2]],
          "active":True,"color":"#ffffff"}]}
    assert validate_payload(base) is base
    base["tracks"][0]["points"][1][2]=1
    with pytest.raises(ValueError,match="relative zero"):
        validate_payload(base)
    base["tracks"][0]["points"][1][2]=0
    base["tracks"][0]["segments"]=[[0,3]]
    with pytest.raises(ValueError,match="segment"):
        validate_payload(base)


def test_snapshot_preserves_distinct_channel_tracks(qtbot):
    from echodzpro.domain.profile import Modality
    from echodzpro.scene3d.launch import snapshot
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj,"_dirty",False))
    w.show()
    w.open_demo()
    payload=snapshot(w)
    expected={entry.id for entry in w.session.entries
              if entry.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU)}
    assert {track['entry_id'] for track in payload['tracks']}==expected
    assert sum(track['active'] for track in payload['tracks'])==1
    assert "unassigned" in payload["description"].lower()
    assert all(point[2]==0 for track in payload["tracks"] for point in track["points"])


def test_scene_preparation_can_be_cancelled_without_changing_session(qtbot,monkeypatch):
    from threading import Event
    import echodzpro.scene3d.launch as launch
    entered,release=Event(),Event()
    def slow(entries,refs,active,check=None,**options):
        entered.set()
        assert release.wait(5)
        check()
    monkeypatch.setattr(launch,"_payload",slow)
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj,"_dirty",False))
    w.show()
    w.open_demo()
    original=w.session.project
    w.actions["scene3d"].trigger()
    controller=w._scene3d_process
    assert entered.wait(5)
    assert w.isEnabled() and controller.job.isVisible()
    controller.job.reject()
    release.set()
    qtbot.waitUntil(lambda:controller.job is None,timeout=5000)
    assert controller.process is None and w.session.project is original


@pytest.mark.skipif(not os.environ.get("ECHODZPRO_TEST_3D"),reason="Native VTK test not requested")
def test_vtk_renders_track_pixels(qtbot):
    import numpy as np
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
    from echodzpro.scene3d.worker import create_window
    payload={"version":1,"tracks":[{"name":"line","modality":"Seismics",
             "points":[[-10.,0.,0.],[10.,0.,0.]],"segments":[[0,2]],
             "active":True,"color":"#ffba08"}],"description":"Synthetic test"}
    w=create_window(validate_payload(payload))
    qtbot.addWidget(w)
    w.show()
    w._vtk_widget.Initialize()
    w._vtk_widget.GetRenderWindow().Render()
    capture=vtkWindowToImageFilter()
    capture.SetInput(w._vtk_widget.GetRenderWindow())
    capture.ReadFrontBufferOff()
    capture.Update()
    colors=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars())
    assert np.any((colors[:,0]>160)&(colors[:,1]>90)&(colors[:,2]<80))
    w._vtk_widget.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_compact_scene_controls_and_terrain_menu_when_narrow(qtbot):
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QPushButton, QTreeWidget, QWidget, QDoubleSpinBox
    from echodzpro.scene3d.worker import create_window
    payload={'version':1,'tracks':[{'name':'line','modality':'Seismics',
             'points':[[-10.,0.,0.],[10.,0.,0.]],'segments':[[0,2]],
             'active':True,'color':'#ffba08'}]}
    w=create_window(validate_payload(payload));qtbot.addWidget(w);w.resize(900,600);w.show()
    w._vtk_widget.Initialize();qtbot.waitExposed(w)
    controls=w.findChild(QWidget,'compactControls3D')
    terrain=w._compact_menus['Terrain']
    tree=w.findChild(QTreeWidget,'sceneLayersTree')
    tree_pos=tree.mapTo(w,QPoint(0,0))
    assert controls.mapTo(w,QPoint(controls.width(),0)).x() <= tree_pos.x()
    assert tree_pos.x() < w._vtk_widget.mapTo(w,QPoint(0,0)).x()
    assert w.findChild(QDoubleSpinBox,'verticalExaggeration3D').isVisible()
    terrain.popup(w.mapToGlobal(QPoint(100,100)))
    qtbot.waitUntil(terrain.isVisible,timeout=3000)
    assert w.findChild(QPushButton,'waterLevel3D').isVisible()
    terrain.close()
    w.close()


@pytest.mark.skipif(not os.environ.get("ECHODZPRO_TEST_3D"),reason="Native VTK test not requested")
def test_open_3d_viewer_without_project_for_saved_scenes(qtbot):
    w=MainWindow();qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    w.show();assert w.session.active is None and w.actions['scene3d'].isEnabled()
    w.actions['scene3d'].trigger();controller=w._scene3d_process
    qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=30000)
    assert controller.ready,w.statusBar().currentMessage()
    controller.stop();w._dirty=False;w.close()


@pytest.mark.skipif(not os.environ.get("ECHODZPRO_TEST_3D"),reason="Native VTK test not requested")
def test_native_3d_process_renders_and_closes_without_blocking_2d(qtbot):
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj,"_dirty",False))
    w.show()
    w.open_demo()
    w.actions["scene3d"].trigger()
    controller=w._scene3d_process
    assert controller is not None
    qtbot.waitUntil(lambda: controller.ready or (controller.job is None and controller.process is None),timeout=30000)
    assert controller.ready and controller.process.state()==QProcess.ProcessState.Running
    assert w.isEnabled()
    w.actions["add"].trigger()
    assert len(w.session.selected_horizon.picks)==0
    assert len(w.session.active.catalog.horizons)==2
    process=controller.process
    controller.stop()
    assert process.state()==QProcess.ProcessState.NotRunning
    assert b'wglMakeCurrent' not in bytes(process.readAllStandardError())
    assert w.isEnabled()


@pytest.mark.skipif(not os.environ.get("ECHODZPRO_TEST_3D"),reason="Native VTK test not requested")
def test_native_3d_crash_does_not_close_2d(qtbot):
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj,"_dirty",False))
    w.show()
    w.open_demo()
    project=w.session.project
    w.actions["scene3d"].trigger()
    controller=w._scene3d_process
    qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=30000)
    assert controller.ready
    controller.process.kill()
    qtbot.waitUntil(lambda:controller.process is None,timeout=10000)
    assert w.isVisible() and w.isEnabled() and w.session.project is project
    w.actions["add"].trigger()
    assert len(w.session.active.catalog.horizons)==2


@pytest.mark.skipif(not (os.environ.get("ECHODZPRO_TEST_3D") and os.environ.get("ECHODZPRO_TEST_RSD")),
                    reason="Native VTK and real RSD not requested")
def test_real_rsd_opens_in_isolated_3d(qtbot,tmp_path,monkeypatch):
    import hashlib
    from pathlib import Path
    from echodzpro.projects import Project
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.ui.qt_tiles import TileLayer
    path=Path(os.environ["ECHODZPRO_TEST_RSD"])
    def digest():
        with path.open("rb") as f:return hashlib.file_digest(f,"sha256").digest()
    before=digest()
    project=import_rsd(path,cache_directory=tmp_path).project
    entry=next(e for e in project.entries if str(e.profile.modality)=="Traditional")
    monkeypatch.setattr(TileLayer,"schedule",lambda *args:None)
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj,"_dirty",False))
    w.show()
    w.attach_project(Project([entry]))
    w.actions["scene3d"].trigger()
    controller=w._scene3d_process
    qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=30000)
    assert controller.ready and w.session.active.profile is entry.profile
    controller.stop()
    assert digest()==before
