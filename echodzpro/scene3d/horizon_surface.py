"""Explicitly interpolated surfaces from compatible horizon picks."""
from dataclasses import dataclass
import numpy as np
from scipy.spatial import Delaunay, QhullError
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class HorizonSurface:
    vertices: np.ndarray
    faces: np.ndarray
    vertical_reference: str
    horizontal_reference: str
    max_edge_m: float
    description: str = ('Interpolated triangulated surface; values between picks are not measured. '
                        'Consistent cross-profile intersections are interpolated into the input lines; '
                        'Triangles supported by a single line and edges joining non-consecutive '
                        'unshared points of one line are excluded. '
                        'The maximum edge limit reduces, but cannot identify every unsupported gap.')


def interpolate_horizon_surface(lines, *, max_edge_m, horizontal_reference, max_points=50000,
                                max_work_bytes=256*1024**2, check=None):
    """Triangulate finite 3D picks in a shared metric frame with a user edge limit.

    Input lines must have identical explicit vertical references and already use
    the same horizontal metric frame. Faces exceeding the stated XY edge limit
    are removed. The edge threshold alone cannot delineate all holes.
    Triangles made entirely from non-shared vertices of one line are excluded.
    Edges joining non-consecutive unshared vertices on the same line are also
    excluded; this avoids shortcuts across bends but is not a boundary model.
    Shared intersection vertices can support either line;
    this is not a barrier or a guarantee of geological compatibility. This is a
    visual interpolation and does not generate new measurements. Checkpoints
    allow cancellation before and after Qhull, which itself is not interruptible.
    """
    lines=tuple(lines)
    if len(lines)<2: raise SceneError('At least two horizon lines are required for a surface.')
    source_ids=[getattr(line,'source_id',None) for line in lines]
    if any(source is not None for source in source_ids):
        if any(not isinstance(source,str) or not source for source in source_ids) or len(set(source_ids))!=len(source_ids):
            raise SceneError('Select horizon lines from distinct profiles.')
    if not isinstance(horizontal_reference,str) or not horizontal_reference.strip():
        raise SceneError('An explicitly shared metric horizontal frame is required.')
    if (isinstance(max_edge_m,bool) or not np.isfinite(max_edge_m) or max_edge_m<=0
            or type(max_points) is not int or not 3<=max_points<=100000
            or type(max_work_bytes) is not int or max_work_bytes<4096):
        raise SceneError('An explicit positive edge limit and valid resource budgets are required.')
    reference=lines[0].vertical_reference
    if not isinstance(reference,str) or not reference.strip():
        raise SceneError('A documented vertical reference is required.')
    if any(not isinstance(line.vertical_reference,str) or line.vertical_reference.strip()!=reference.strip() for line in lines):
        raise SceneError('Horizon vertical references differ; no datum conversion is assumed.')
    check=check or (lambda:None); check()
    arrays=[]; count=0; inspected=0
    for line in lines:
        a=np.asarray(line.vertices,dtype=float)
        if a.ndim!=2 or a.shape[1]!=3: raise SceneError('Invalid horizon coordinates.')
        segments=getattr(line,'segments',None)
        if (not isinstance(segments,(tuple,list)) or len(segments)!=1 or
                tuple(segments[0])!=(0,len(a)) or not np.isfinite(a).all()):
            raise SceneError('A horizon contains a known gap or lacks continuity metadata; split it before interpolation.')
        inspected+=len(a)
        if inspected>max_points or inspected*1024>max_work_bytes:
            raise SceneError('Surface construction exceeds its point or memory budget.')
        count+=len(a)
        if count>max_points or count*1024>max_work_bytes:
            raise SceneError('Surface construction exceeds its point or memory budget.')
        arrays.append(a); check()
    if count<3: raise SceneError('At least three finite picks are required.')
    from .surface_crossings import split_intersections
    arrays=split_intersections(arrays,check=check,max_splits=max(0,min(max_points-count,max_work_bytes//1024-count)))
    count=sum(map(len,arrays))
    if count>max_points or count*1024>max_work_bytes:
        raise SceneError('Surface intersections exceed the point or memory budget.')
    vertices=np.concatenate(arrays)
    # Retain line membership so a bent survey line cannot fill its own bends
    # with triangles that have no contribution from another horizon line.
    membership=np.concatenate([np.full(len(a),i,dtype=np.int64) for i,a in enumerate(arrays)])
    ordinal=np.concatenate([np.arange(len(a),dtype=np.int64) for a in arrays])
    # Exact intersections occur when survey lines cross. Collapse only equal
    # elevations; never silently average conflicting interpretations.
    _,first,inverse=np.unique(vertices[:,:2],axis=0,return_index=True,return_inverse=True)
    if len(first)!=len(vertices):
        representatives=vertices[first[inverse],2]
        if np.any(np.abs(vertices[:,2]-representatives)>1e-9):
            raise SceneError('Duplicate XY picks have conflicting heights; resolve them before interpolation.')
        # Shared intersection vertices belong to multiple lines; keep them
        # eligible for triangles from either side rather than assigning one
        # arbitrary input line. Heights have already been checked above.
        groups=np.zeros(len(first),dtype=bool)
        np.logical_or.at(groups,inverse,membership!=membership[first[inverse]])
        shared=groups[inverse[first]]
        membership=membership[first].copy()
        membership[shared]=-1
        order=np.argsort(first)
        vertices=vertices[first[order]].copy()
        membership=membership[order]
        ordinal=ordinal[first[order]]
    # Centering improves numerical stability without changing stored coordinates.
    xy=vertices[:,:2]-vertices[:,:2].mean(axis=0)
    if np.linalg.matrix_rank(xy)<2: raise SceneError('Picks are collinear; no surface can be constructed.')
    check()
    try:
        faces=np.asarray(Delaunay(xy).simplices,dtype=np.int64)
    except QhullError as exc:
        raise SceneError('Horizon triangulation failed for the supplied geometry.') from exc
    check()
    tri=xy[faces]
    edges=np.stack((tri[:,0]-tri[:,1],tri[:,1]-tri[:,2],tri[:,2]-tri[:,0]),axis=1)
    keep=np.all(np.linalg.norm(edges,axis=2)<=float(max_edge_m),axis=1)
    owners=membership[faces]
    keep &= ~((owners[:,0]>=0)&(owners[:,0]==owners[:,1])&(owners[:,1]==owners[:,2]))
    indices=ordinal[faces]
    for first_vertex,second_vertex in ((0,1),(1,2),(2,0)):
        same=(owners[:,first_vertex]>=0)&(owners[:,first_vertex]==owners[:,second_vertex])
        adjacent=np.abs(indices[:,first_vertex]-indices[:,second_vertex])==1
        keep &= ~(same & ~adjacent)
    faces=faces[keep].copy()
    if not len(faces): raise SceneError('No supported triangles remain within the requested maximum edge.')
    vertices.setflags(write=False); faces.setflags(write=False); check()
    return HorizonSurface(vertices,faces,reference.strip(),horizontal_reference.strip(),float(max_edge_m))
