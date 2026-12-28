"""Bounded prototype: source-index-linear approximation of navigation.

This module is intentionally not integrated into the viewer. Its error is
measured only at supplied projected navigation points, not at unsampled GPS
locations or at raster texel centres. No geographic coordinates are inferred.
"""
from dataclasses import dataclass
import heapq
import numpy as np

from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class AdaptiveNavigation:
    indices: np.ndarray
    segments: tuple
    max_error_m: float
    tolerance_m: float
    tolerance_met: bool
    evaluations: int


def select_navigation(positions, xy, segments, *, max_columns, tolerance_m,
                      max_evaluations=10_000_000, check=None):
    """Select navigation points with a verified per-source-point XY bound.

    ``positions`` are strictly increasing original trace indices; ``segments``
    are half-open slices of this array. No interval spans disconnected runs.
    The output indices refer to the input arrays, and output segments refer to
    slices of those indices. One-point segments cannot form a curtain and are
    omitted. If the endpoint or work budget is insufficient, fail explicitly
    instead of returning an unverified bound. Callers decide their fallback.
    """
    check=check or (lambda:None)
    pos=np.asarray(positions)
    points=np.asarray(xy,dtype=np.float64)
    if (pos.ndim!=1 or pos.dtype.kind not in 'iu' or pos.dtype.kind=='b' or
        len(pos)>1_000_000 or np.any(pos<0) or np.any(pos>2**53) or
        np.any(pos[1:]<=pos[:-1])):
        raise SceneError('Navigation positions must be bounded increasing trace indices.')
    if points.shape!=(len(pos),2) or not np.isfinite(points).all():
        raise SceneError('Navigation XY must be finite and match trace positions.')
    if (type(max_columns) is not int or max_columns<2 or max_columns>1_000_000 or
        type(max_evaluations) is not int or max_evaluations<0 or
        isinstance(tolerance_m,(bool,np.bool_)) or not np.isscalar(tolerance_m)):
        raise SceneError('Invalid adaptive navigation budget.')
    try: tolerance=float(tolerance_m)
    except (ValueError,TypeError,OverflowError) as exc: raise SceneError('Invalid navigation tolerance.') from exc
    if not np.isfinite(tolerance) or tolerance<0:
        raise SceneError('Invalid navigation tolerance.')
    runs=[];prev=0
    for pair in segments:
        if (not isinstance(pair,(tuple,list)) or len(pair)!=2 or
            any(type(v) is not int for v in pair)):
            raise SceneError('Invalid navigation segments.')
        start,end=pair
        if not prev<=start<end<=len(pos): raise SceneError('Invalid navigation segments.')
        prev=end
        if end-start>=2:runs.append((start,end))
    if not runs: raise SceneError('No connected navigation segment has two points.')
    if 2*len(runs)>max_columns:
        raise SceneError('Adaptive navigation endpoint budget exceeded.')
    evaluations=0;heap=[]; selected=[{start,end-1} for start,end in runs]

    def assess(run,left,right):
        nonlocal evaluations
        worst=0.; pivot=-1
        count=right-left-1
        if evaluations+count>max_evaluations:
            raise SceneError('Adaptive navigation work budget exceeded; bound not verified.')
        if count:
            denom=float(int(pos[right])-int(pos[left]));a=points[left];delta=points[right]-a
            for start in range(left+1,right,8192):
                check();end=min(start+8192,right)
                t=(pos[start:end].astype(np.float64)-float(pos[left]))/denom
                with np.errstate(over='ignore',invalid='ignore'):
                    difference=points[start:end]-(a+t[:,None]*delta)
                    errors=np.hypot(difference[:,0],difference[:,1])
                if not np.isfinite(errors).all():
                    raise SceneError('Adaptive navigation error overflow.')
                local=int(np.argmax(errors));value=float(errors[local])
                if value>worst:worst=value;pivot=start+local
            evaluations+=count
        heapq.heappush(heap,(-worst,run,left,right,pivot))

    check()
    for run,(start,end) in enumerate(runs): assess(run,start,end-1)
    total=2*len(runs)
    while heap and -heap[0][0]>tolerance and total<max_columns:
        check();neg,run,left,right,pivot=heapq.heappop(heap)
        if pivot<0:raise SceneError('Cannot subdivide navigation interval.')
        selected[run].add(pivot);total+=1
        assess(run,left,pivot);assess(run,pivot,right)
    maximum=-heap[0][0] if heap else 0.
    indices=[];out_segments=[]
    for group in selected:
        start=len(indices);indices.extend(sorted(group));out_segments.append((start,len(indices)))
    result=np.asarray(indices,dtype=np.int64);result.setflags(write=False)
    return AdaptiveNavigation(result,tuple(out_segments),float(maximum),tolerance,
                              bool(maximum<=tolerance),evaluations)
