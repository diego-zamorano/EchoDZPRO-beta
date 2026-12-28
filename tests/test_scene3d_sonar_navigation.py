"""SonarDZPRO camera gesture and viewport navigation overlay checks."""
import os
import numpy as np
import pytest


def test_initial_oblique_camera_preserves_target_and_distance():
    pytest.importorskip('vtkmodules')
    from vtkmodules.vtkRenderingCore import vtkCamera
    from echodzpro.scene3d.camera_controls import initial_oblique_camera
    camera=vtkCamera();camera.SetFocalPoint(10.,20.,-4.);camera.SetPosition(10.,20.,96.)
    initial_oblique_camera(camera)
    assert camera.GetFocalPoint()==(10.,20.,-4.) and camera.GetDistance()==pytest.approx(100.)
    direction=np.array(camera.GetPosition())-camera.GetFocalPoint()
    assert np.degrees(np.arctan2(direction[2],np.hypot(*direction[:2])))==pytest.approx(26.)
    assert np.degrees(np.arctan2(direction[1],direction[0]))==pytest.approx(-38.)
    assert camera.GetViewUp()[2]>0
    before=camera.GetPosition()
    with pytest.raises(ValueError):initial_oblique_camera(camera,elevation_deg=90.)
    assert camera.GetPosition()==before


def test_clicked_pivot_survives_trackball_rotation():
    pytest.importorskip('vtkmodules')
    from vtkmodules.vtkRenderingCore import vtkCamera
    from echodzpro.scene3d.camera_controls import _camera_frame,_preserve_orbit_pivot
    camera=vtkCamera();camera.SetPosition(1.,-20.,9.);camera.SetFocalPoint(1.,0.,0.);camera.SetViewUp(0.,0.,1.)
    before=_camera_frame(camera);pivot=np.array((4.,3.,-2.))
    relative_before=before[2].T@(pivot-before[0])
    camera.Azimuth(22.);camera.Elevation(11.);camera.OrthogonalizeViewUp()
    assert _preserve_orbit_pivot(camera,before,pivot)
    after=_camera_frame(camera)
    np.testing.assert_allclose(after[2].T@(pivot-after[0]),relative_before,atol=1e-10)
    assert not np.allclose(before[1],after[1])


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_sonar_mouse_gestures_with_vtk(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.camera_controls import install_sonar_navigation
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    widget=window._vtk_widget;interactor=window._vtk_interactor;renderer=window._vtk_renderer
    style=install_sonar_navigation(interactor,viewport=widget)
    camera=renderer.GetActiveCamera();camera.SetPosition(5.,-25.,12.);camera.SetFocalPoint(5.,0.,-2.);camera.SetViewUp(0.,0.,1.)
    renderer.ResetCameraClippingRange();widget.GetRenderWindow().Render()
    original_position=np.array(camera.GetPosition());original_focal=np.array(camera.GetFocalPoint())
    interactor.SetEventInformation(300,200,0,0,'0',0,None);interactor.LeftButtonPressEvent()
    assert widget.cursor().shape()==Qt.CursorShape.ClosedHandCursor
    interactor.SetEventInformation(340,220,0,0,'0',0,None);interactor.MouseMoveEvent();interactor.LeftButtonReleaseEvent()
    shifted_position=np.array(camera.GetPosition());shifted_focal=np.array(camera.GetFocalPoint())
    assert np.linalg.norm(shifted_focal-original_focal)>1e-6
    np.testing.assert_allclose(shifted_position-original_position,shifted_focal-original_focal,atol=1e-8)
    assert widget.cursor().shape()==Qt.CursorShape.ArrowCursor
    interactor.SetEventInformation(300,200,0,0,'0',0,None);interactor.MiddleButtonPressEvent()
    interactor.SetEventInformation(340,220,0,0,'0',0,None);interactor.MouseMoveEvent();interactor.MiddleButtonReleaseEvent()
    assert not np.allclose(camera.GetPosition(),shifted_position)
    np.testing.assert_allclose(camera.GetFocalPoint(),shifted_focal,atol=1e-8)
    shifted_position=np.array(camera.GetPosition())
    interactor.SetEventInformation(300,200,0,1,'0',0,None);interactor.LeftButtonPressEvent()
    from echodzpro.scene3d.camera_controls import _camera_frame
    pivot=style._sonar_orbit['pivot'];before=_camera_frame(camera)
    interactor.SetEventInformation(340,220,0,1,'0',0,None);interactor.MouseMoveEvent();interactor.LeftButtonReleaseEvent()
    assert not np.allclose(camera.GetPosition(),shifted_position)
    if pivot is None:
        np.testing.assert_allclose(camera.GetFocalPoint(),shifted_focal,atol=1e-8)
    else:
        after=_camera_frame(camera)
        np.testing.assert_allclose(after[2].T@(pivot-after[0]),before[2].T@(pivot-before[0]),atol=1e-8)
    previous=camera.GetDistance();interactor.MouseWheelForwardEvent()
    assert camera.GetDistance()!=pytest.approx(previous)
    assert interactor.GetInteractorStyle() is style
    window._force_close=True;window.close()


def test_navigation_overlay_actions_and_resize(qtbot):
    from PySide6.QtWidgets import QWidget,QPushButton,QToolButton
    from vtkmodules.vtkRenderingCore import vtkRenderer,vtkRenderWindow
    from echodzpro.scene3d.camera_controls import navigation_button,navigation_overlay
    viewport=QWidget();qtbot.addWidget(viewport);viewport.resize(600,400);viewport.show()
    renderer=vtkRenderer();render=vtkRenderWindow();render.AddRenderer(renderer)
    navigation=navigation_button(renderer,render,viewport)
    reset=QPushButton('Reset');resets=[];reset.clicked.connect(lambda:resets.append(True))
    overlay=navigation_overlay(viewport,navigation,reset);qtbot.wait(50)
    assert overlay.parent() is viewport and overlay.x()==viewport.width()-overlay.width()-10
    assert overlay.y()==10 and overlay.isVisible()
    overlay.findChild(QToolButton,'overlay_home3D').click();assert resets==[True]
    viewport.resize(800,500);qtbot.wait(50)
    assert overlay.x()==viewport.width()-overlay.width()-10
    assert overlay.findChild(QToolButton,'overlay_orbit_left3D').toolTip()=='Orbit left'
    for axis in 'XYZ':
        button=overlay.findChild(QToolButton,'axis_'+axis+'3D')
        assert button is not None and button.toolTip()==f'Align view with {axis} axis'


def test_axis_alignment_preserves_center_and_distance():
    from vtkmodules.vtkRenderingCore import vtkRenderer
    from echodzpro.scene3d.camera_controls import align_axis
    class Render:
        def Render(self):pass
    renderer=vtkRenderer();camera=renderer.GetActiveCamera()
    camera.SetFocalPoint(2,3,4);camera.SetPosition(12,23,34)
    distance=camera.GetDistance()
    for axis,direction in [('X',(1,0,0)),('Y',(0,-1,0)),('Z',(0,0,1))]:
        align_axis(renderer,Render(),axis)
        assert camera.GetFocalPoint()==(2,3,4)
        np.testing.assert_allclose(np.array(camera.GetPosition())-camera.GetFocalPoint(),np.array(direction)*distance)
        assert camera.GetDistance()==pytest.approx(distance)


def test_navigation_ram_budget_respects_free_memory_and_cap():
    from echodzpro.scene3d.geometry import navigation_work_budget
    mib=1024**2
    assert navigation_work_budget(512*mib)==4096
    assert navigation_work_budget(2*1024*mib)==192*mib
    assert navigation_work_budget(4*1024*mib)==448*mib
    assert navigation_work_budget(100*1024*mib)==768*mib
    with pytest.raises(ValueError):navigation_work_budget(-1)


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_live_viewer_installs_sonar_style_and_top_right_controls(qtbot):
    from PySide6.QtWidgets import QToolButton
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    assert hasattr(window._vtk_interactor.GetInteractorStyle(),'_sonar_observers')
    overlay=window._navigation_overlay
    assert overlay.isVisible() and overlay.parent() is window._vtk_widget
    assert overlay.x()==max(0,window._vtk_widget.width()-overlay.width()-10) and overlay.y()==10
    assert overlay.findChild(QToolButton,'overlay_home3D') is not None
    window._force_close=True;window.close()
