"""Create a display-only texture patch within existing curtain faces."""
import numpy as np
from .geometry import SceneError


def clip_detail_mesh(vertices,faces,uv,bounds,*,max_faces=100_000):
    """Clip each existing triangle to a UV rectangle; never bridge a gap.

    Return native vertices, triangles and UV in patch-local [0,1] coordinates.
    Interpolated points describe only the original display triangles and are
    not measured navigation, acquisition data, or an exportable product.
    """
    try:
        xyz=np.asarray(vertices,dtype=np.float64);tri=np.asarray(faces)
        tex=np.asarray(uv,dtype=np.float64);rect=np.asarray(bounds,dtype=np.float64)
    except (ValueError,TypeError,OverflowError) as exc:raise SceneError('Invalid detail mesh.') from exc
    if (type(max_faces) is not int or not 1<=max_faces<=500_000 or
            xyz.ndim!=2 or xyz.shape[1]!=3 or tex.shape!=(len(xyz),2) or
            tri.ndim!=2 or tri.shape[1]!=3 or tri.dtype.kind not in 'iu' or len(tri)>max_faces or
            rect.shape!=(4,) or not np.isfinite(xyz).all() or not np.isfinite(tex).all() or
            not np.isfinite(rect).all() or np.any(tex<0) or np.any(tex>1) or
            not (0<=rect[0]<rect[2]<=1 and 0<=rect[1]<rect[3]<=1) or
            (tri.size and (np.any(tri<0) or np.any(tri>=len(xyz))))):
        raise SceneError('Invalid or oversized detail mesh.')
    source_uv=tex[tri];inside=(np.max(source_uv,axis=1)>=rect[:2]) & (np.min(source_uv,axis=1)<=rect[2:])
    candidates=np.flatnonzero(np.all(inside,axis=1))
    # Most triangles in a zoomed window lie entirely within the requested
    # rectangle. Copy those in bulk; retain polygon clipping for boundary
    # triangles so gaps and partial cells have exactly the same geometry.
    full=np.all((source_uv[candidates]>=rect[:2]) & (source_uv[candidates]<=rect[2:]),axis=(1,2))
    full_indices=candidates[full];candidates=candidates[~full]
    full_xyz=xyz[tri[full_indices]]
    if len(full_xyz):
        nondegenerate=np.linalg.norm(np.cross(full_xyz[:,1]-full_xyz[:,0],full_xyz[:,2]-full_xyz[:,0]),axis=1)>1e-14
        full_indices=full_indices[nondegenerate];full_xyz=full_xyz[nondegenerate]
    out=[];out_uv=[];out_faces=[]
    limits=((0,rect[0],1.),(0,rect[2],-1.),(1,rect[1],1.),(1,rect[3],-1.))
    for face_index in candidates:
        polygon=[np.r_[xyz[i],tex[i]] for i in tri[face_index]]
        for axis,limit,sign in limits:
            if not polygon:break
            result=[];previous=polygon[-1];d0=sign*(previous[axis+3]-limit)
            for current in polygon:
                d1=sign*(current[axis+3]-limit)
                if (d0>=0.)!=(d1>=0.):
                    denominator=d0-d1
                    if denominator:result.append(previous+float(np.clip(d0/denominator,0,1))*(current-previous))
                if d1>=0.:result.append(current)
                previous,d0=current,d1
            polygon=result
        if len(polygon)<3:continue
        start=len(out);points=np.asarray(polygon)
        out.extend(points[:,:3]);out_uv.extend((points[:,3:]-rect[:2])/(rect[2:]-rect[:2]))
        for j in range(1,len(points)-1):
            if np.linalg.norm(np.cross(points[j,:3]-points[0,:3],points[j+1,:3]-points[0,:3]))>1e-14:
                out_faces.append((start,start+j,start+j+1))
    count=len(full_indices)
    if not out_faces and not count:return np.empty((0,3)),np.empty((0,3),dtype=np.int64),np.empty((0,2))
    full_points=full_xyz.reshape(-1,3)
    full_uv=((tex[tri[full_indices]]-rect[:2])/(rect[2:]-rect[:2])).reshape(-1,2)
    full_faces=np.arange(count*3,dtype=np.int64).reshape(-1,3)
    if not out_faces:return full_points,full_faces,np.clip(full_uv,0.,1.)
    points=np.concatenate((full_points,np.asarray(out)))
    faces=np.concatenate((full_faces,np.asarray(out_faces,dtype=np.int64)+len(full_points)))
    coords=np.concatenate((full_uv,np.asarray(out_uv)))
    return points,faces,np.clip(coords,0.,1.)
