"""Take bounded physical-scene snapshots of triangular VTK surfaces."""
import numpy as np
from .geometry import SceneError


def surface_mesh(visual,exaggeration,*,max_bytes=256*1024**2):
    from vtkmodules.util.numpy_support import vtk_to_numpy
    if isinstance(exaggeration,bool) or not np.isfinite(exaggeration) or exaggeration<=0:
        raise SceneError('Invalid vertical display scale.')
    if type(max_bytes) is not int or max_bytes<4096:raise SceneError('Invalid mesh budget.')
    parts=getattr(visual,'parts',(visual,));assembly=getattr(visual,'assembly',None)
    def matrix(actor):
        m=actor.GetMatrix()
        return np.array([[m.GetElement(i,j) for j in range(4)] for i in range(4)],dtype=float)
    parent=matrix(assembly) if assembly is not None else np.eye(4)
    arrays=[];faces=[];offset=0;budget=0
    for part in parts:
        mapper=part.GetMapper();data=mapper.GetInput() if mapper is not None else None
        if data is None or data.GetPoints() is None:raise SceneError('Surface has no triangular geometry.')
        budget+=data.GetNumberOfPoints()*120+data.GetNumberOfPolys()*220
        if budget>max_bytes:raise SceneError('Surface exceeds the section memory budget.')
        vertices=np.asarray(vtk_to_numpy(data.GetPoints().GetData()),dtype=float)
        raw=vtk_to_numpy(data.GetPolys().GetData())
        if len(raw)%4 or not len(raw):raise SceneError('Surface must contain triangles.')
        raw=raw.reshape(-1,4)
        if np.any(raw[:,0]!=3):raise SceneError('Surface must contain triangles.')
        m=parent@matrix(part)
        if (not np.isfinite(m).all() or not np.allclose(m[3],[0,0,0,1]) or
                not np.allclose(m[:2,2],0) or not np.allclose(m[2,:2],0) or
                not np.isclose(m[2,2],exaggeration)):
            raise SceneError('Unsupported surface transform for a metric section.')
        out=vertices@m[:3,:3].T+m[:3,3];out[:,2]/=float(exaggeration)
        arrays.append(out);faces.append(raw[:,1:].astype(np.int64,copy=True)+offset);offset+=len(out)
    if not arrays:raise SceneError('No visible surface geometry is available.')
    return np.concatenate(arrays),np.concatenate(faces)
