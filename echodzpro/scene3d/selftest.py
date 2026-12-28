"""Isolated synthetic diagnostic for the Qt/VTK 3D rendering path."""


def run_selftest():
    """Render a synthetic coloured terrain and report framebuffer properties.

    This does not read projects, use the network, write data, or certify the
    desktop compositor or physical accuracy of the viewer. It should be run in
    a child process so a graphics-driver failure cannot terminate a 2D session.
    """
    import numpy as np
    from PySide6.QtWidgets import QApplication
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
    from .terrain import Terrain
    from .terrain_render import build_terrain_actors
    from .worker import create_window

    app=QApplication.instance() or QApplication(['EchoDZPRO 3D diagnostic'])
    payload={'version':1,'tracks':[{'name':'Synthetic','modality':'Seismics',
        'points':[[0.,0.,0.],[10.,0.,0.]],'segments':[[0,2]],'active':True,'color':'#ffffff'}]}
    window=create_window(payload)
    try:
        window.show();app.processEvents();window._vtk_widget.Initialize()
        terrain=Terrain(np.array([[0.,0.,10.],[10.,0.,10.],[0.,10.,10.],[10.,10.,10.]]),
                        np.array([[0,1,2],[1,3,2]]),'synthetic','synthetic datum',(),(2,2))
        colors=np.array([[255,0,0,255],[0,255,0,255],[0,0,255,255],[255,255,0,255]],dtype=np.uint8)
        window._install_terrain(terrain,build_terrain_actors(terrain,colors),True)
        render=window._vtk_widget.GetRenderWindow();render.Render();app.processEvents()
        capture=vtkWindowToImageFilter();capture.SetInput(render);capture.ReadFrontBufferOff();capture.Update()
        image=capture.GetOutput();dims=image.GetDimensions();scalars=image.GetPointData().GetScalars()
        if scalars is None or dims[0]<100 or dims[1]<100:
            raise RuntimeError('3D framebuffer unavailable or too small.')
        values=vtk_to_numpy(scalars).copy()
        distinct=int(len(np.unique(values[:,:3],axis=0)))
        if distinct<20:
            raise RuntimeError('3D framebuffer contains insufficient visible colour variation.')
        def snapshot():
            render.Render();app.processEvents();capture.Modified();capture.Update()
            pixels=capture.GetOutput().GetPointData().GetScalars()
            if pixels is None:raise RuntimeError('3D framebuffer unavailable during comparison.')
            return vtk_to_numpy(pixels).copy()
        marker=window._orientation_marker
        if not marker.GetEnabled() or marker.GetInteractive():
            raise RuntimeError('3D orientation marker is unavailable or unexpectedly interactive.')
        marker.SetEnabled(0)
        without_marker=snapshot()
        marker_pixels=int(np.count_nonzero(np.any(values[:,:3]!=without_marker[:,:3],axis=1)))
        if marker_pixels<10:
            raise RuntimeError('3D orientation marker was not visible in the framebuffer.')
        terrain_rows=[actor for row,actor,_ in window._scene_layers if row.parent().text(0)=='Terrain']
        if len(terrain_rows)!=1 or not terrain_rows[0].GetVisibility():
            raise RuntimeError('Synthetic 3D terrain is not visible.')
        terrain_rows[0].SetVisibility(False)
        without_terrain=snapshot()
        terrain_pixels=int(np.count_nonzero(np.any(without_marker[:,:3]!=without_terrain[:,:3],axis=1)))
        if terrain_pixels<100:
            raise RuntimeError('Synthetic 3D terrain did not affect the framebuffer.')
        capabilities=render.ReportCapabilities() or ''
        graphics={}
        for line in capabilities.splitlines():
            key,separator,value=line.partition(':')
            if separator and key.strip().lower() in ('opengl vendor string','opengl renderer string','opengl version string'):
                graphics[key.strip()]=value.strip()[:250]
        return {'result':'PASS','framebuffer_width':int(dims[0]),'framebuffer_height':int(dims[1]),
                'distinct_rgb_colors':distinct,'orientation_changed_pixels':marker_pixels,
                'terrain_changed_pixels':terrain_pixels,'graphics':graphics,
                'scope':'Synthetic Qt/VTK framebuffer only; not a desktop compositor or scientific validation.'}
    finally:
        window.close();app.processEvents()
