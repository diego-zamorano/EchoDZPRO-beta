"""Render independently projected SideVu samples without interpolating gaps."""
import numpy as np
from vtkmodules.util.numpy_support import numpy_to_vtk
from vtkmodules.vtkCommonCore import vtkPoints, vtkLookupTable
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper
from .geometry import SceneError


def sidevu_actor(item, *, vmin, vmax, point_size=2., colors=None):
    """Create a VTK point actor with explicit intensity display limits."""
    if not isinstance(item,dict) or item.get('side') not in ('Port','Starboard') or not item.get('vertical_reference') or not item.get('depth_method'):
        raise SceneError('Invalid SideVu provenance.')
    p=np.asarray(item.get('points'),dtype=float); a=np.asarray(item.get('amplitudes'),dtype=float)
    if p.ndim!=2 or p.shape[1]!=3 or not 1<=len(p)<=250000 or a.shape!=(len(p),) or not np.isfinite(p).all() or not np.isfinite(a).all():
        raise SceneError('Invalid SideVu geometry.')
    if not np.isfinite([vmin,vmax,point_size]).all() or vmin>=vmax or not .1<=point_size<=10:
        raise SceneError('Invalid SideVu visual limits.')
    pts=vtkPoints();pts.SetData(numpy_to_vtk(p,deep=True))
    cells=vtkCellArray()
    for i in range(len(p)):
        cells.InsertNextCell(1);cells.InsertCellPoint(i)
    mesh=vtkPolyData();mesh.SetPoints(pts);mesh.SetVerts(cells)
    scalars=numpy_to_vtk(a,deep=True);scalars.SetName('SideVu intensity');mesh.GetPointData().SetScalars(scalars)
    if colors is None:
        from echodzpro.ui.palettes import palette, RSD_DEFAULT
        colors=palette(RSD_DEFAULT)
    colors=np.asarray(colors)
    if colors.shape!=(256,3) or colors.dtype.kind not in 'ui' or np.any(colors<0) or np.any(colors>255):
        raise SceneError('Invalid SideVu palette.')
    lut=vtkLookupTable();lut.SetNumberOfTableValues(256);lut.SetRange(vmin,vmax);lut.Build()
    for i in range(256):
        lut.SetTableValue(i,*(colors[i]/255.),1.)
    mapper=vtkPolyDataMapper();mapper.SetInputData(mesh);mapper.SetLookupTable(lut);mapper.SetScalarRange(vmin,vmax)
    actor=vtkActor();actor.SetMapper(mapper);actor.GetProperty().SetPointSize(point_size);actor.GetProperty().LightingOff()
    return actor
