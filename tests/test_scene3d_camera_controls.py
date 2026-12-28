import os
import numpy as np
import pytest


def test_face_on_rejects_empty_geometry_without_moving_camera():
    pytest.importorskip('vtkmodules')
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper,vtkRenderer
    from echodzpro.scene3d.camera_controls import view_curtain_face_on
    renderer=vtkRenderer();camera=renderer.GetActiveCamera();before=camera.GetPosition()
    mapper=vtkPolyDataMapper();mapper.SetInputData(vtkPolyData())
    actor=vtkActor();actor.SetMapper(mapper)
    assert not view_curtain_face_on(renderer,None,actor)
    assert camera.GetPosition()==before


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_camera_steps_in_live_and_reopened_scenes(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox,QToolButton
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    from test_scene3d_curtain_integration import scene_payload
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args[-1])))
    live=create_window(scene_payload());qtbot.addWidget(live);live.show();live._vtk_widget.Initialize()
    path=tmp_path/'steps.zip';live._start_scene_export(str(path))
    qtbot.waitUntil(lambda:live._terrain_job is None,timeout=15000)
    saved=create_archive_window(*load_scene(path));qtbot.addWidget(saved);saved.show();saved._vtk_widget.Initialize()
    for window,rows in ((live,live._scene_layers),(saved,saved._archive_rows)):
        assert window.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint
        button=window.findChild(QToolButton,'cameraNavigate3D')
        actions={a.objectName():a for a in button.menu().actions()}
        camera=window._vtk_renderer.GetActiveCamera();camera.ParallelProjectionOn();camera.SetParallelScale(100.)
        actor=rows[0][1];point=actor.GetMapper().GetInput().GetPoint(0)
        position=np.array(camera.GetPosition());focal=np.array(camera.GetFocalPoint())
        actions['cameraStep_pan_right'].trigger()
        delta=np.array(camera.GetPosition())-position
        assert np.linalg.norm(delta)==pytest.approx(20.)
        np.testing.assert_allclose(np.array(camera.GetFocalPoint())-focal,delta,atol=1e-8)
        actions['cameraStep_pan_left'].trigger()
        np.testing.assert_allclose(camera.GetPosition(),position,atol=1e-8)
        np.testing.assert_allclose(camera.GetFocalPoint(),focal,atol=1e-8)
        actions['cameraStep_zoom_in'].trigger();assert camera.GetParallelScale()==pytest.approx(100/1.2)
        actions['cameraStep_zoom_out'].trigger();assert camera.GetParallelScale()==pytest.approx(100.)
        camera.ParallelProjectionOff();distance=camera.GetDistance()
        actions['cameraStep_zoom_in'].trigger();assert camera.GetDistance()==pytest.approx(distance/1.2)
        actions['cameraStep_zoom_out'].trigger();assert camera.GetDistance()==pytest.approx(distance)
        before=np.array(camera.GetPosition());actions['cameraStep_orbit_left'].trigger()
        assert not np.allclose(camera.GetPosition(),before)
        np.testing.assert_allclose(camera.GetFocalPoint(),focal,atol=1e-8)
        assert actor.GetMapper().GetInput().GetPoint(0)==point
    saved.close();live.close()


def test_bookmark_names_and_session_limit():
    pytest.importorskip('vtkmodules')
    from vtkmodules.vtkRenderingCore import vtkCamera
    from echodzpro.scene3d.camera_bookmarks import CameraBookmarks
    state={'ve':1.}
    store=CameraBookmarks(vtkCamera(),lambda:state['ve'],lambda value:state.update(ve=value),lambda:('frame',),lambda:None)
    for name in ('','   ','x'*81):
        with pytest.raises(ValueError):store.save(name)
    for index in range(20):store.save(f'View {index}')
    with pytest.raises(ValueError,match='20 viewpoints'):store.save('overflow')
    with pytest.raises(ValueError,match='already exists'):store.save('view 0')
    store.remove('View 0');store.save('Replacement');assert len(store.names())==20


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_camera_presets_bookmark_and_reset_do_not_drift(qtbot,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QComboBox,QDoubleSpinBox,QMessageBox,QPushButton
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    camera=window._vtk_renderer.GetActiveCamera();menu=window.findChild(QComboBox,'cameraView3D')
    reset=window.findChild(QPushButton,'resetCamera3D')
    menu._camera_action(1)
    np.testing.assert_allclose(camera.GetDirectionOfProjection(),(0,0,-1),atol=1e-12)
    np.testing.assert_allclose(camera.GetViewUp(),(0,1,0),atol=1e-12)
    spin=window.findChild(QDoubleSpinBox,'verticalExaggeration3D');spin.setValue(2.)
    menu._camera_action(4);saved=np.array(camera.GetPosition());assert menu.model().item(5).isEnabled()
    menu._camera_action(2);spin.setValue(5.);assert not np.allclose(camera.GetPosition(),saved)
    menu._camera_action(5);np.testing.assert_allclose(camera.GetPosition(),saved);assert spin.value()==2.
    visible=next(item for item,actor,_ in window._scene_layers if actor.GetVisibility())
    visible.setCheckState(0,Qt.CheckState.Unchecked)
    messages=[];monkeypatch.setattr(QMessageBox,'information',lambda parent,title,text:messages.append(text))
    before=np.array(camera.GetPosition());menu._camera_action(5)
    assert messages and 'Visible layers' in messages[0]
    np.testing.assert_allclose(camera.GetPosition(),before)
    visible.setCheckState(0,Qt.CheckState.Checked)
    reset.click();direction=np.array(camera.GetDirectionOfProjection());up=np.array(camera.GetViewUp())
    reset.click();np.testing.assert_allclose(camera.GetDirectionOfProjection(),direction,atol=1e-12)
    np.testing.assert_allclose(camera.GetViewUp(),up,atol=1e-12)
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_orientation_marker_can_toggle_without_changing_scene_or_camera(qtbot):
    from PySide6.QtWidgets import QPushButton
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    render=window._vtk_widget.GetRenderWindow();render.Render()
    marker=window._orientation_marker;axes=window._orientation_axes
    assert marker.GetEnabled() and not marker.GetInteractive()
    assert (axes.GetXAxisLabelText(),axes.GetYAxisLabelText(),axes.GetZAxisLabelText())==('X','Y','Z')
    camera=window._vtk_renderer.GetActiveCamera();camera.Azimuth(30);render.Render()
    marker_camera=marker.GetRenderer().GetActiveCamera()
    np.testing.assert_allclose(marker_camera.GetDirectionOfProjection(),camera.GetDirectionOfProjection(),atol=1e-7)
    original=camera.GetPosition()
    data=window._scene_layers[0][1].GetMapper().GetInput().GetPoint(0)
    capture=vtkWindowToImageFilter();capture.SetInput(render);capture.ReadFrontBufferOff();capture.Update()
    visible=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    button=window.findChild(QPushButton,'showOrientation3D');button.click()
    assert not marker.GetEnabled() and camera.GetPosition()==original
    capture.Modified();capture.Update()
    hidden=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    assert np.any(visible!=hidden)
    button.click();assert marker.GetEnabled() and not marker.GetInteractive()
    assert window._scene_layers[0][1].GetMapper().GetInput().GetPoint(0)==data
    window.close();assert not marker.GetEnabled()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_named_viewpoints_restore_exaggeration_and_reject_changed_scene(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDoubleSpinBox
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    spin=window.findChild(QDoubleSpinBox,'verticalExaggeration3D')
    camera=window._vtk_renderer.GetActiveCamera();store=window._camera_bookmarks
    spin.setValue(2.);store.save('North');first=np.array(camera.GetPosition())
    camera.Azimuth(40.);spin.setValue(5.);store.save('South');second=np.array(camera.GetPosition())
    assert store.names()==('North','South')
    with pytest.raises(ValueError,match='already exists'):store.save('north')
    store.recall('North');assert spin.value()==2.;np.testing.assert_allclose(camera.GetPosition(),first)
    store.recall('South');assert spin.value()==5.;np.testing.assert_allclose(camera.GetPosition(),second)
    visible=next(item for item,actor,_ in window._scene_layers if actor.GetVisibility())
    visible.setCheckState(0,Qt.CheckState.Unchecked)
    before=np.array(camera.GetPosition());before_ve=spin.value()
    with pytest.raises(ValueError,match='Visible layers'):store.recall('North')
    assert spin.value()==before_ve;np.testing.assert_allclose(camera.GetPosition(),before)
    store.remove('South');assert store.names()==('North',)
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_named_viewpoint_dialog_can_save_and_recall(qtbot):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication,QDoubleSpinBox,QLineEdit,QListWidget,QPushButton
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    spin=window.findChild(QDoubleSpinBox,'verticalExaggeration3D');spin.setValue(2.)
    state={}
    def exercise():
        dialog=QApplication.activeModalWidget()
        dialog.findChild(QLineEdit,'cameraBookmarkName').setText('Review')
        dialog.findChild(QPushButton,'cameraBookmark_save').click()
        names=dialog.findChild(QListWidget,'cameraBookmarkList');names.setCurrentRow(0)
        spin.setValue(6.);dialog.findChild(QPushButton,'cameraBookmark_recall').click()
        state['ve']=spin.value();state['names']=window._camera_bookmarks.names()
        dialog.accept()
    QTimer.singleShot(0,exercise);window.findChild(QPushButton,'cameraBookmarks3D').click()
    assert state=={'ve':2.,'names':('Review',)}
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_focus_selected_layer_uses_visible_transformed_bounds(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav,curtain=window._scene_layers[:2];item,actor,_=curtain
    actor.SetPosition(1000,2000,100);actor.SetScale(1,1,3)
    original=actor.GetMapper().GetInput().GetPoint(0);bounds=actor.GetBounds()
    camera=window._vtk_renderer.GetActiveCamera();direction=np.array(camera.GetDirectionOfProjection())
    item.setSelected(True);window.findChild(QPushButton,'focusSelection3D').click()
    np.testing.assert_allclose(camera.GetFocalPoint(),[(bounds[i]+bounds[i+1])/2 for i in (0,2,4)],atol=1e-6)
    np.testing.assert_allclose(camera.GetDirectionOfProjection(),direction,atol=1e-12)
    assert actor.GetMapper().GetInput().GetPoint(0)==original and actor.GetPosition()==(1000,2000,100)
    saved=camera.GetPosition();item.setCheckState(0,Qt.CheckState.Unchecked)
    window.findChild(QPushButton,'focusSelection3D').click();assert camera.GetPosition()==saved
    item.setSelected(False);nav[0].parent().setSelected(True)
    window.findChild(QPushButton,'focusSelection3D').click();bounds=nav[1].GetBounds()
    np.testing.assert_allclose(camera.GetFocalPoint(),[(bounds[i]+bounds[i+1])/2 for i in (0,2,4)],atol=1e-6)
    window.close()
