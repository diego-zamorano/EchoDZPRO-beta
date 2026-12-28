"""Isolated display-only clip below an explicitly projected picking.

Not connected to the application. The caller must supply one horizon Z per
original trace, already in the curtain's native vertical frame and units.
"""
import numpy as np
from .geometry import SceneError


def clip_below_picking(polydata, picking_z, *, curtain_reference, picking_reference, tolerance_m=1e-8,
                       max_work_bytes=256*1024**2, check=None):
    """Clip only triangles whose full trace interval has an affine horizon.

    Missing or non-affine intervals remain uncut, never interpolated across.
    Edges, amplitudes and UVs are interpolated only within retained triangles.
    This is not a data filter or a new measurement.
    """
    from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk
    from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
    from vtkmodules.vtkFiltersCore import vtkClipPolyData, vtkAppendPolyData
    if (not isinstance(curtain_reference,str) or not curtain_reference.strip()
            or not isinstance(picking_reference,str) or not picking_reference.strip()
            or curtain_reference != picking_reference):
        raise SceneError('Picking and curtain require the same explicit native vertical reference.')
    if not isinstance(polydata, vtkPolyData) or polydata.GetPoints() is None:
        raise SceneError('A curtain mesh is required.')
    if (type(max_work_bytes) is not int or max_work_bytes < 4096 or
            polydata.GetNumberOfCells()*512+polydata.GetActualMemorySize()*8192 > max_work_bytes):
        raise SceneError('Picking clip exceeds the working-memory budget.')
    try:
        horizon = np.asarray(picking_z, dtype=np.float64)
        tolerance = float(tolerance_m)
    except (TypeError, ValueError, OverflowError) as exc:
        raise SceneError('Invalid picking values or tolerance.') from exc
    if (isinstance(tolerance_m, bool) or not np.isfinite(tolerance) or tolerance < 0 or
            horizon.ndim != 1 or not len(horizon) or np.isinf(horizon).any()):
        raise SceneError('Invalid picking values or tolerance.')
    check = check or (lambda: None); check()
    points = vtk_to_numpy(polydata.GetPoints().GetData())
    point_data = polydata.GetPointData()
    trace_array = point_data.GetArray('Source trace index')
    amplitude = point_data.GetScalars()
    polys = polydata.GetPolys()
    if (trace_array is None or amplitude is None or trace_array.GetNumberOfTuples()!=len(points)
            or amplitude.GetNumberOfTuples()!=len(points) or polys is None
            or polydata.GetNumberOfVerts() or polydata.GetNumberOfLines() or polydata.GetNumberOfStrips()):
        raise SceneError('A triangle curtain with trace IDs and amplitudes is required.')
    offsets = vtk_to_numpy(polys.GetOffsetsArray())
    indices = vtk_to_numpy(polys.GetConnectivityArray())
    if (len(offsets)!=polydata.GetNumberOfPolys()+1 or len(offsets)<2 or offsets[0]!=0
            or offsets[-1]!=len(indices) or np.any(np.diff(offsets)!=3)
            or np.any(indices<0) or np.any(indices>=len(points))):
        raise SceneError('Invalid curtain connectivity.')
    traces = vtk_to_numpy(trace_array)
    if (traces.ndim!=1 or traces.dtype.kind not in 'iu' or np.any(traces<0)
            or np.any(traces>=len(horizon)) or not np.isfinite(points[indices]).all()
            or not np.isfinite(vtk_to_numpy(amplitude)[indices]).all()):
        raise SceneError('Invalid curtain trace IDs or values.')
    faces=indices.reshape(-1,3)
    pairs=np.sort(traces[faces],axis=1)[:,[0,2]]
    unique, inverse=np.unique(pairs,axis=0,return_inverse=True)
    # Guard scans against sparse IDs and many long intervals.
    work=sum(int(b)-int(a)+1 for a,b in unique)
    if work>max_work_bytes//16:
        raise SceneError('Picking clip interval inspection exceeds the work budget.')
    good=np.zeros(len(unique),dtype=bool)
    for k,(a,b) in enumerate(unique):
        check(); a=int(a); b=int(b); values=horizon[a:b+1]
        if not np.isfinite(values).all():continue
        expected=np.linspace(values[0],values[-1],len(values))
        roundoff=np.finfo(float).eps*max(1.,float(np.max(np.abs(values))))*16
        good[k]=bool(np.max(np.abs(values-expected)) <= max(tolerance,roundoff))
    selected=faces[good[inverse]]
    unchanged=faces[~good[inverse]]
    # Deep copy to leave the source immutable and retain every point attribute.
    def subset(subset_faces):
        mesh=vtkPolyData();mesh.DeepCopy(polydata)
        cell_array=vtkCellArray()
        for face in subset_faces:
            cell_array.InsertNextCell(3)
            for vertex in face:cell_array.InsertCellPoint(int(vertex))
        mesh.SetPolys(cell_array)
        return mesh
    working=subset(selected)
    original_name=amplitude.GetName()
    if not original_name:raise SceneError('Named amplitude scalars are required.')
    # VTK linearly interpolates this scalar and the existing UV/point arrays.
    signed=np.zeros(len(points),dtype=np.float64)
    used=np.unique(selected.ravel())
    with np.errstate(over='ignore',invalid='ignore'):
        signed[used]=horizon[traces[used]]-points[used,2]
    if not np.isfinite(signed[used]).all():raise SceneError('Picking clip difference is not finite.')
    clip_values=numpy_to_vtk(signed,deep=True); clip_values.SetName('__picking_clip_signed')
    working.GetPointData().AddArray(clip_values);working.GetPointData().SetActiveScalars('__picking_clip_signed')
    result=vtkPolyData()
    if len(selected):
        algorithm=vtkClipPolyData();algorithm.SetInputData(working);algorithm.SetValue(0.)
        algorithm.InsideOutOff();algorithm.GenerateClipScalarsOff();algorithm.Update();check()
        result.DeepCopy(algorithm.GetOutput())
        result.GetPointData().RemoveArray('__picking_clip_signed')
        result.GetPointData().RemoveArray('Source trace index')
        if result.GetNumberOfPolys() and result.GetPointData().SetActiveScalars(original_name)<0:
            raise SceneError('Clipped amplitude scalars are missing.')
    if len(unchanged):
        remaining=subset(unchanged)
        remaining.GetPointData().RemoveArray('Source trace index')
        if result.GetNumberOfPolys():
            append=vtkAppendPolyData();append.AddInputData(result);append.AddInputData(remaining)
            append.Update();check();result=vtkPolyData();result.DeepCopy(append.GetOutput())
        else:result=remaining
    if result.GetNumberOfPolys()<1:raise SceneError('No curtain faces remain below the picking.')
    if result.GetPointData().SetActiveScalars(original_name)<0:
        raise SceneError('Clipped amplitude scalars are missing.')
    if result.GetNumberOfCells()*512+result.GetActualMemorySize()*8192>max_work_bytes:
        raise SceneError('Clipped curtain exceeds the working-memory budget.')
    check(); return result, {'original_faces':len(faces), 'eligible_faces':len(selected),
                            'uncut_faces':len(unchanged)}
