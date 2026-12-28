"""Create a bounded, display-only vertical subset of one 3D curtain."""
import math
import numpy as np

from .geometry import SceneError


def clip_curtain(polydata, z_min, z_max, *, max_work_bytes=256*1024**2, check=None):
    """Clip native-layer Z in metres, leaving input and gaps unchanged.

    Intersections are linearly interpolated display geometry, not new
    measurements. Source-trace IDs are removed because interpolated vertices
    cannot be assigned to a single original trace. VTK operations themselves
    are not interruptible; cancellation is checked between operations.
    """
    from vtkmodules.vtkCommonDataModel import vtkPlane,vtkPolyData
    from vtkmodules.vtkFiltersCore import vtkClipPolyData
    from vtkmodules.util.numpy_support import vtk_to_numpy
    if isinstance(z_min,bool) or isinstance(z_max,bool):raise SceneError('Invalid native Z interval.')
    try:low,high=float(z_min),float(z_max)
    except (TypeError,ValueError,OverflowError) as exc:raise SceneError('Invalid native Z interval.') from exc
    if not math.isfinite(low) or not math.isfinite(high) or low>=high:
        raise SceneError('Native Z minimum must be finite and smaller than maximum.')
    if type(max_work_bytes) is not int or max_work_bytes<4096:
        raise SceneError('Invalid curtain clipping memory budget.')
    if not isinstance(polydata,vtkPolyData) or polydata.GetPoints() is None:
        raise SceneError('A curtain mesh is required.')
    if (polydata.GetNumberOfPolys()<1 or polydata.GetNumberOfVerts() or
            polydata.GetNumberOfLines() or polydata.GetNumberOfStrips()):
        raise SceneError('A triangle-only curtain is required.')
    if polydata.GetNumberOfCells()*512+polydata.GetActualMemorySize()*8192>max_work_bytes:
        raise SceneError('Curtain clipping exceeds the working-memory budget.')
    offsets=vtk_to_numpy(polydata.GetPolys().GetOffsetsArray())
    indices=vtk_to_numpy(polydata.GetPolys().GetConnectivityArray())
    points=vtk_to_numpy(polydata.GetPoints().GetData())
    amplitudes=polydata.GetPointData().GetScalars()
    if (len(offsets)!=polydata.GetNumberOfPolys()+1 or np.any(np.diff(offsets)!=3) or
            offsets[0]!=0 or offsets[-1]!=len(indices) or np.any(indices<0) or
            (len(indices) and int(indices.max())>=len(points)) or amplitudes is None or
            amplitudes.GetNumberOfTuples()!=len(points)):
        raise SceneError('Curtain geometry or amplitudes are invalid.')
    if not np.isfinite(points[indices]).all() or not np.isfinite(vtk_to_numpy(amplitudes)[indices]).all():
        raise SceneError('Curtain faces reference nonfinite coordinates or amplitudes.')
    check=check or (lambda:None);check()
    current=polydata
    for height,normal in ((low,1.),(high,-1.)):
        plane=vtkPlane();plane.SetOrigin(0.,0.,height);plane.SetNormal(0.,0.,normal)
        algorithm=vtkClipPolyData();algorithm.SetInputData(current);algorithm.SetClipFunction(plane)
        algorithm.SetValue(0.);algorithm.InsideOutOff();algorithm.GenerateClipScalarsOff();algorithm.Update()
        check()
        result=vtkPolyData();result.DeepCopy(algorithm.GetOutput());current=result
        if current.GetNumberOfPolys()<1:raise SceneError('No curtain faces remain within the selected interval.')
        if current.GetNumberOfCells()*512+current.GetActualMemorySize()*8192>max_work_bytes:
            raise SceneError('Clipped curtain exceeds the working-memory budget.')
    current.GetPointData().RemoveArray('Source trace index')
    check()
    return current
