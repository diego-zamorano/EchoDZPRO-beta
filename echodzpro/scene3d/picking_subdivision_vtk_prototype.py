"""Experimental CPU-only VTK adapter for trace-resolved picking clipping.

This is not connected to the scene worker. A caller must run VTK access on
the owning thread and separately preserve actor properties and texture.
"""
import numpy as np
from dataclasses import dataclass
from .geometry import SceneError
from .picking_subdivision_prototype import subdivide_below_picking
from .picking_clip_batch_prototype import PickingClipSnapshot, PickingClipOutcome


@dataclass(frozen=True, slots=True)
class VtkPickingSnapshot:
    """Numeric immutable snapshot and names needed to reconstruct VTK arrays."""
    numeric: PickingClipSnapshot
    amplitude_name: str
    uv_name: str | None


def extract_vtk_picking_snapshot(mesh, picking_z, *, key, horizon, curtain_reference,
                                 picking_reference, max_work_bytes=256*1024**2, check=None):
    """Copy VTK mesh to immutable numeric storage on its VTK owning thread."""
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    check=check or (lambda:None);check()
    if not isinstance(mesh,vtkPolyData) or mesh.GetPoints() is None:
        raise SceneError('A VTK curtain mesh is required.')
    if (mesh.GetNumberOfVerts() or mesh.GetNumberOfLines() or mesh.GetNumberOfStrips()
            or not mesh.GetNumberOfPolys() or mesh.GetCellData().GetNumberOfArrays()
            or mesh.GetFieldData().GetNumberOfArrays()):
        raise SceneError('A triangle-only curtain without extra cell or field attributes is required.')
    if (type(max_work_bytes) is not int or max_work_bytes<4096
            or mesh.GetActualMemorySize()*1024*4>max_work_bytes):
        raise SceneError('VTK picking clip exceeds the working-memory budget.')
    try:picking_view=np.asarray(picking_z)
    except (ValueError,TypeError) as exc:raise SceneError('Invalid picking values.') from exc
    if picking_view.nbytes*4+mesh.GetActualMemorySize()*1024*4>max_work_bytes:
        raise SceneError('VTK picking snapshot exceeds the working-memory budget.')
    points=vtk_to_numpy(mesh.GetPoints().GetData())
    point_data=mesh.GetPointData()
    scalars=point_data.GetScalars(); trace_array=point_data.GetArray('Source trace index')
    tcoords=point_data.GetTCoords()
    if (scalars is None or not scalars.GetName() or scalars.GetNumberOfComponents()!=1
            or trace_array is None or trace_array.GetNumberOfComponents()!=1
            or (tcoords is not None and (tcoords.GetNumberOfComponents()!=2 or not tcoords.GetName()))):
        raise SceneError('Named scalar amplitudes, integer trace IDs and optional named 2D UV are required.')
    allowed={scalars.GetName(),'Source trace index'}
    if tcoords is not None:allowed.add(tcoords.GetName())
    for i in range(point_data.GetNumberOfArrays()):
        array=point_data.GetAbstractArray(i)
        if array is None or array.GetName() not in allowed:
            raise SceneError('Unsupported additional point attributes cannot be discarded.')
    if len(allowed)!=2+(tcoords is not None):
        raise SceneError('Curtain point attribute names must be distinct.')
    offsets=vtk_to_numpy(mesh.GetPolys().GetOffsetsArray())
    indices=vtk_to_numpy(mesh.GetPolys().GetConnectivityArray())
    if (len(offsets)!=mesh.GetNumberOfPolys()+1 or offsets[0]!=0 or offsets[-1]!=len(indices)
            or np.any(np.diff(offsets)!=3)):
        raise SceneError('Curtain connectivity must consist of triangles.')
    # PickingClipSnapshot copies to immutable bytes; no VTK-backed numpy view
    # survives this call. Only the numeric snapshot crosses threads.
    numeric=PickingClipSnapshot(key,horizon,points,indices.reshape(-1,3),vtk_to_numpy(scalars),
        vtk_to_numpy(trace_array),picking_view,curtain_reference=curtain_reference,
        picking_reference=picking_reference,uv=None if tcoords is None else vtk_to_numpy(tcoords))
    if numeric.bytes*4>max_work_bytes:raise SceneError('VTK snapshot exceeds the working-memory budget.')
    check();return VtkPickingSnapshot(numeric,scalars.GetName(),None if tcoords is None else tcoords.GetName())


def rebuild_vtk_picking_mesh(snapshot, outcome, *, max_work_bytes=256*1024**2, check=None):
    """Rebuild VTK on its owning thread after numeric work has completed.

    An outcome must match the snapshot selection. This identity check does not
    replace the caller's independent source/horizon revision check before UI
    commit. Texture/alpha remains on the actor and must be reassociated.
    """
    from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkPolyData, vtkCellArray
    check=check or (lambda:None);check()
    if (not isinstance(snapshot,VtkPickingSnapshot) or not isinstance(outcome,PickingClipOutcome)
            or outcome.key!=snapshot.numeric.key or outcome.horizon!=snapshot.numeric.horizon):
        raise SceneError('Numeric clipping result does not match its snapshot selection.')
    result=outcome.result
    if ((result.uv is None)!=(snapshot.uv_name is None) or type(max_work_bytes) is not int
            or max_work_bytes<4096):
        raise SceneError('Invalid VTK output attributes or resource budget.')
    check()
    # Account for VTK's deep copies in addition to the numeric output.
    estimated=(result.vertices.nbytes+result.faces.nbytes+result.amplitudes.nbytes
               +(0 if result.uv is None else result.uv.nbytes))*4
    if estimated>max_work_bytes:
        raise SceneError('VTK output exceeds the working-memory budget.')
    vtk_points=vtkPoints();vtk_points.SetData(numpy_to_vtk(result.vertices,deep=True))
    legacy=np.empty((len(result.faces),4),dtype=np.int64)
    legacy[:,0]=3;legacy[:,1:]=result.faces
    cells=vtkCellArray();cells.SetCells(len(result.faces),numpy_to_vtkIdTypeArray(legacy.ravel(),deep=True))
    output=vtkPolyData();output.SetPoints(vtk_points);output.SetPolys(cells)
    amplitude=numpy_to_vtk(result.amplitudes,deep=True);amplitude.SetName(snapshot.amplitude_name)
    output.GetPointData().SetScalars(amplitude)
    if result.uv is not None:
        texture_coords=numpy_to_vtk(result.uv,deep=True);texture_coords.SetName(snapshot.uv_name)
        output.GetPointData().SetTCoords(texture_coords)
    check();return output


def subdivide_vtk_below_picking(mesh, picking_z, *, curtain_reference,
                                 picking_reference, max_work_bytes=256*1024**2,
                                 max_strips=250000, max_output_triangles=750000,
                                 check=None):
    """Single-thread convenience API; a batch should use the split phases."""
    snapshot=extract_vtk_picking_snapshot(mesh,picking_z,key='single',horizon='selected',
        curtain_reference=curtain_reference,picking_reference=picking_reference,
        max_work_bytes=max_work_bytes,check=check)
    numeric=snapshot.numeric
    result=subdivide_below_picking(numeric.vertices,numeric.faces,numeric.amplitudes,
        numeric.trace_indices,numeric.picking_z,curtain_reference=numeric.curtain_reference,
        picking_reference=numeric.picking_reference,uv=numeric.uv,max_work_bytes=max_work_bytes,
        max_strips=max_strips,max_output_triangles=max_output_triangles,check=check)
    output=rebuild_vtk_picking_mesh(snapshot,PickingClipOutcome(numeric.key,numeric.horizon,result),
                                    max_work_bytes=max_work_bytes,check=check)
    return output,result.report
