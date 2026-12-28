import numpy as np
import pytest

pytest.importorskip('vtkmodules')
from vtkmodules.vtkRenderingCore import vtkCamera
from echodzpro.scene3d.navigation_limits import clamp_camera


def test_motion_stays_above_visible_scene_and_is_bounded():
    camera=vtkCamera();camera.SetFocalPoint(0,0,0);camera.SetPosition(0,0,-1e9)
    bounds=(-100,100,-50,50,-20,0)
    assert clamp_camera(camera,bounds)
    position=np.asarray(camera.GetPosition());focal=np.asarray(camera.GetFocalPoint())
    assert position[2]>=focal[2] and position[2]>=bounds[4]
    diagonal=np.linalg.norm([200,100,20])
    assert np.linalg.norm(position-focal)<=diagonal*100+1e-6
    camera.SetFocalPoint(1e9,-1e9,-1e9);camera.SetPosition(1e9+1,-1e9,-1e9-1)
    clamp_camera(camera,bounds)
    assert camera.GetPosition()[2]>=bounds[4]
    assert abs(camera.GetFocalPoint()[0])<100+2*diagonal+1
    assert abs(camera.GetFocalPoint()[1])<50+2*diagonal+1


def test_invalid_bounds_leave_camera_untouched_and_zoom_has_limits():
    camera=vtkCamera();camera.SetPosition(0,0,1e12)
    before=camera.GetPosition()
    assert not clamp_camera(camera,(1,-1,0,1,0,1)) and camera.GetPosition()==before
    camera.SetParallelProjection(True);camera.SetParallelScale(1e12)
    clamp_camera(camera,(0,10,0,10,-5,0))
    assert camera.GetParallelScale()<=1500
    assert camera.GetDistance()<=1500


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_trackball_limits_apply_to_interaction_without_moving_data(qtbot):
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    camera=window._vtk_renderer.GetActiveCamera()
    actor=next(actor for row,actor,_ in window._scene_layers if row.parent().text(0)=='Seismic curtains')
    point=actor.GetMapper().GetInput().GetPoint(0)
    focal=camera.GetFocalPoint();camera.SetPosition(focal[0],focal[1],focal[2]-1000)
    window._vtk_interactor.GetInteractorStyle().InvokeEvent('InteractionEvent')
    assert camera.GetPosition()[2]>=camera.GetFocalPoint()[2]
    assert actor.GetMapper().GetInput().GetPoint(0)==point
    window.close()
    assert not window._enforce_navigation_limits()
