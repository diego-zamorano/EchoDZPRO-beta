"""Isolated triangulated picking clip with source-trace subdivision.

No UI, export, GPU or project side effects. A caller must first project picks
to the exact native curtain reference and ensure the original trace IDs match.
"""
from dataclasses import dataclass
import math
import numpy as np
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class SubdividedPickingClip:
    vertices: np.ndarray
    faces: np.ndarray
    amplitudes: np.ndarray
    uv: np.ndarray | None
    trace_coordinate: np.ndarray
    report: dict


def _halfspace(poly, measure):
    """Clip interpolated vertex vectors to measure(vertex) >= 0."""
    if not poly:return []
    result=[]; previous=poly[-1]; pd=measure(previous)
    if not np.isfinite(pd):raise SceneError('Nonfinite picking clip coordinate.')
    for current in poly:
        cd=measure(current)
        if not np.isfinite(cd):raise SceneError('Nonfinite picking clip coordinate.')
        if (pd>=0)!=(cd>=0):
            den=pd-cd
            if not np.isfinite(den) or den==0:raise SceneError('Invalid picking clip intersection.')
            fraction=pd/den
            result.append(previous+(current-previous)*fraction)
        if cd>=0:result.append(current)
        previous,pd=current,cd
    return result


def subdivide_below_picking(vertices, faces, amplitudes, trace_indices, picking_z, *,
                            curtain_reference, picking_reference, uv=None,
                            max_strips=250000, max_output_triangles=750000,
                            max_work_bytes=256*1024**2, check=None):
    """Retain geometry at/below linearly adjacent picks; leave gaps unchanged.

    Triangles are split by every integer source trace before clipping. Values
    between adjacent finite picks interpolate linearly; a strip without both
    endpoints remains wholly unchanged. All output point properties derive
    from the original face via affine interpolation. Bounds are fail-closed:
    if any budget is exceeded no partial result is returned.
    """
    if (not isinstance(curtain_reference,str) or not curtain_reference.strip()
            or not isinstance(picking_reference,str) or curtain_reference!=picking_reference):
        raise SceneError('Matching explicit native vertical references are required.')
    if (type(max_strips) is not int or max_strips<1 or type(max_output_triangles) is not int
            or max_output_triangles<1 or type(max_work_bytes) is not int or max_work_bytes<4096):
        raise SceneError('Invalid picking clip resource budget.')
    points=np.asarray(vertices,dtype=np.float64); triangles=np.asarray(faces)
    values=np.asarray(amplitudes,dtype=np.float64); traces=np.asarray(trace_indices)
    picks=np.asarray(picking_z,dtype=np.float64)
    coords=None if uv is None else np.asarray(uv,dtype=np.float64)
    if (points.ndim!=2 or points.shape[1]!=3 or triangles.ndim!=2 or triangles.shape[1]!=3
            or triangles.dtype.kind not in 'iu' or values.shape!=(len(points),)
            or traces.shape!=(len(points),) or traces.dtype.kind not in 'iu'
            or picks.ndim!=1 or len(picks)<2 or np.isinf(picks).any()
            or np.any(traces<0) or np.any(traces>=len(picks))
            or np.any(triangles<0) or np.any(triangles>=len(points))
            or (coords is not None and coords.shape!=(len(points),2))):
        raise SceneError('Invalid curtain, trace IDs, UV or picking shape.')
    if not len(triangles):raise SceneError('Curtain contains no faces.')
    input_bytes=sum(array.nbytes for array in (points,triangles,values,traces,picks))
    if coords is not None:input_bytes+=coords.nbytes
    if input_bytes>max_work_bytes//4:
        raise SceneError('Picking clip input exceeds the working-memory budget.')
    used=np.unique(triangles.ravel())
    if (not np.isfinite(points[used]).all() or not np.isfinite(values[used]).all()
            or (coords is not None and not np.isfinite(coords[used]).all())):
        raise SceneError('Curtain faces require finite properties.')
    check=check or (lambda:None);check()
    t=traces[triangles].astype(np.int64)
    pairs=np.sort(t,axis=1)[:,[0,2]]
    unique,inverse=np.unique(pairs,axis=0,return_inverse=True)
    # Count incomplete picking intervals independently of the fast-path
    # decisions below. Whole faces below the lowest known pick stay intact,
    # but can still cover source traces with no pick. Count each source-trace
    # interval once even when many rows or both triangles cover it.
    if input_bytes+len(picks)*32>max_work_bytes:
        raise SceneError('Picking gap inspection exceeds the working-memory budget.')
    coverage=np.zeros(len(picks),dtype=np.int64)
    np.add.at(coverage,unique[:,0],1);np.add.at(coverage,unique[:,1],-1)
    covered=np.cumsum(coverage[:-1])>0
    finite_picks=np.isfinite(picks)
    missing_intervals=int(np.count_nonzero(covered & ~(finite_picks[:-1]&finite_picks[1:])))
    check()
    if sum(int(b)-int(a)+1 for a,b in unique)>max_work_bytes//16:
        raise SceneError('Picking interval inspection exceeds the work budget.')
    stats=[]
    for left,right in unique:
        check();subset=picks[int(left):int(right)+1];finite=np.isfinite(subset)
        stats.append((bool(finite.all()),
                      float(np.min(subset[finite])) if finite.any() else None,
                      float(np.max(subset[finite])) if finite.any() else None))
    # Faces wholly below every finite pick need no subdivision, even if some
    # picking traces are missing: retaining them cannot hide unsupported data.
    # Faces wholly above a complete pick interval can be omitted immediately.
    choices=[];strip_count=0
    for face,pair_index in zip(triangles,inverse):
        check(); complete,low,high=stats[int(pair_index)]; z=points[face,2]
        if low is None or float(z.max())<=low:action='keep'
        elif complete and float(z.min())>high:action='drop'
        else:action='split'
        choices.append(action)
        if action=='split':
            left,right=unique[pair_index];strip_count+=max(1,int(right)-int(left))
    if strip_count>max_strips or strip_count*256>max_work_bytes:
        raise SceneError('Picking clip exceeds the strip or working-memory budget.')
    # A flat output representation keeps disconnected regions separate. The
    # source trace index becomes a continuous display coordinate, not an ID.
    output=[];unmodified=0;clipped=0;kept=0;dropped=0
    for face,action in zip(triangles,choices):
        check()
        rows=np.column_stack((traces[face],points[face],values[face],
                              coords[face] if coords is not None else np.zeros((3,0))))
        if action=='drop':dropped+=1;continue
        if action=='keep':
            kept+=1
            if len(output)>=max_output_triangles or (len(output)+1)*3*rows.shape[1]*8*6+input_bytes>max_work_bytes:
                raise SceneError('Picking clip exceeds the output geometry budget.')
            output.append(rows);continue
        left=int(rows[:,0].min());right=int(rows[:,0].max())
        if left==right:
            raise SceneError('A curtain triangle has no horizontal trace span.')
        for k in range(left,right):
            check()
            poly=_halfspace(list(rows),lambda p:p[0]-k)
            poly=_halfspace(poly,lambda p:k+1-p[0])
            if len(poly)<3:continue
            if np.isfinite(picks[k:k+2]).all():
                h0=float(picks[k]);h1=float(picks[k+1]);delta=h1-h0
                if not math.isfinite(delta):raise SceneError('Picking interpolation overflow.')
                poly=_halfspace(poly,lambda p:h0+(p[0]-k)*delta-p[3])
                clipped+=1
            else:unmodified+=1
            if len(poly)<3:continue
            for j in range(1,len(poly)-1):
                tri=np.stack((poly[0],poly[j],poly[j+1]))
                # Repeated vertices occur when the clipping plane meets a
                # vertex; discard only exactly degenerate triangles.
                if np.linalg.norm(np.cross(tri[1,1:4]-tri[0,1:4],tri[2,1:4]-tri[0,1:4]))==0:continue
                if len(output)>=max_output_triangles or (len(output)+1)*3*tri.shape[1]*8*6+input_bytes>max_work_bytes:
                    raise SceneError('Picking clip exceeds the output geometry budget.')
                output.append(tri)
    if not output:raise SceneError('No curtain faces remain below the picking.')
    arrays=np.concatenate(output,axis=0)
    if not np.isfinite(arrays).all():raise SceneError('Nonfinite picking clip output.')
    result_faces=np.arange(len(arrays),dtype=np.int64).reshape(-1,3)
    return SubdividedPickingClip(arrays[:,1:4],result_faces,arrays[:,4],
        None if coords is None else arrays[:,5:7],arrays[:,0],
        {'input_faces':len(triangles),'input_strips':strip_count,
         'clipped_strips':clipped,'uncut_missing_strips':unmodified,
         'missing_pick_intervals':missing_intervals,
         'whole_faces_kept':kept,'whole_faces_dropped':dropped,
         'output_triangles':len(result_faces)})
