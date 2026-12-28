"""Check the Qt-hosted VTK framebuffer, not desktop compositor capture."""
import os
import numpy as np
import pytest


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_qt_hosted_terrain_framebuffer_contains_image(qtbot):
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors

    payload={'version':1,'tracks':[{'name':'test','modality':'Seismics',
        'points':[[0,0,0],[10,0,0]],'segments':[[0,2]],'active':True,'color':'#ffffff'}]}
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    terrain=Terrain(np.array([[0.,0.,10.],[10.,0.,10.],[0.,10.,10.],[10.,10.,10.]]),
                    np.array([[0,1,2],[1,3,2]]),'synthetic','synthetic datum',(),(2,2))
    rgba=np.array([[255,0,0,255],[0,255,0,255],[0,0,255,255],[255,255,0,255]],dtype=np.uint8)
    window._install_terrain(terrain,build_terrain_actors(terrain,rgba),True)
    render_window=window._vtk_widget.GetRenderWindow()
    render_window.Render()
    capture=vtkWindowToImageFilter();capture.SetInput(render_window);capture.ReadFrontBufferOff();capture.Update()
    image=capture.GetOutput()
    pixels=vtk_to_numpy(image.GetPointData().GetScalars())
    assert image.GetDimensions()[0]>100 and len(np.unique(pixels[:,:3],axis=0))>20
    window.close()
