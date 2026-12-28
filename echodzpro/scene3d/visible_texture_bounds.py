"""Find the source UV footprint of visible triangles without filling gaps."""
import numpy as np

from .geometry import SceneError


def visible_texture_bounds(vertices, faces, uv, matrix, *, max_faces=50_000):
    """Return clipped UV bounds or None for a hidden mesh.

    ``matrix`` transforms native vertices into homogeneous clip coordinates,
    including the actor and camera transforms. Each triangle is clipped to
    the frustum *before* its UV extent is accumulated. Only existing faces
    participate; this function cannot create coverage in a navigation gap.
    Bounds are for deciding which source pixels to request, not for modifying
    scientific coordinates. A host must still preserve the mesh's face mask.
    """
    try:
        xyz=np.asarray(vertices,dtype=np.float64)
        triangles=np.asarray(faces)
        tex=np.asarray(uv,dtype=np.float64)
        transform=np.asarray(matrix,dtype=np.float64)
    except (ValueError,TypeError,OverflowError) as exc:
        raise SceneError('Invalid viewport geometry.') from exc
    if (type(max_faces) is not int or not 1<=max_faces<=500_000 or
            xyz.ndim!=2 or xyz.shape[1]!=3 or tex.shape!=(len(xyz),2) or
            triangles.ndim!=2 or triangles.shape[1]!=3 or triangles.dtype.kind not in 'iu' or
            len(triangles)>max_faces or transform.shape!=(4,4) or
            not np.isfinite(xyz).all() or not np.isfinite(tex).all() or
            not np.isfinite(transform).all() or np.any(tex<0) or np.any(tex>1) or
            (triangles.size and (np.any(triangles<0) or np.any(triangles>=len(xyz))))):
        raise SceneError('Invalid or oversized viewport geometry.')
    if not len(triangles):return None
    clip=np.column_stack((xyz,np.ones(len(xyz))))@transform.T
    if not np.isfinite(clip).all():raise SceneError('Viewport transform overflow.')
    points=clip[triangles]
    planes=np.asarray(((1,0,0,1),(-1,0,0,1),(0,1,0,1),(0,-1,0,1),
                       (0,0,1,1),(0,0,-1,1)),dtype=float)
    distances=points@planes.T
    fully_inside=np.all(distances>=0.,axis=(1,2))
    if np.any(fully_inside):
        visible_uv=tex[triangles[fully_inside]].reshape(-1,2)
        low=np.min(visible_uv,axis=0);high=np.max(visible_uv,axis=0)
    else:
        low=np.array([np.inf,np.inf]);high=-low
    candidates=np.flatnonzero(~fully_inside & ~np.any(np.all(distances < 0.,axis=1),axis=1))
    for index in candidates:
        polygon=[np.r_[clip[vertex],tex[vertex]] for vertex in triangles[index]]
        for plane in planes:
            if not polygon:break
            result=[];previous=polygon[-1];d0=float(previous[:4]@plane)
            for current in polygon:
                d1=float(current[:4]@plane)
                if (d0>=0.)!=(d1>=0.):
                    denominator=d0-d1
                    if denominator:
                        alpha=float(np.clip(d0/denominator,0.,1.))
                        result.append(previous+alpha*(current-previous))
                if d1>=0.:result.append(current)
                previous,d0=current,d1
            polygon=result
        if polygon:
            values=np.asarray(polygon)[:,4:]
            low=np.minimum(low,np.min(values,axis=0));high=np.maximum(high,np.max(values,axis=0))
    if not np.isfinite(low).all():return None
    return tuple(float(v) for v in (*np.clip(low,0.,1.),*np.clip(high,0.,1.)))
