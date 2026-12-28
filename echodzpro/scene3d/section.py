"""Sample a section on existing triangular faces without bridging holes."""
from dataclasses import dataclass
import numpy as np
from .geometry import SceneError
from .terrain_curtain import _weights,_interval


@dataclass(frozen=True,slots=True)
class Section:
    distance_m: np.ndarray
    xy: np.ndarray
    z_m: np.ndarray
    # 0: outside/no coverage; 1: covered; 2: conflicting overlapping faces.
    quality: np.ndarray
    connected: np.ndarray


def sample_section(vertices,faces,start,end,*,samples=501,check=None,
                   max_work_bytes=256*1024**2,max_candidates=2_000_000):
    """Interpolate only inside supplied faces; ambiguous overlaps remain NaN.

    XY and Z must already be in one explicitly documented metric scene frame.
    No triangulation, datum conversion, hole filling or extrapolation occurs.
    Building the VTK locator is not interruptible; checkpoints bound the rest.
    """
    from vtkmodules.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray
    from vtkmodules.vtkCommonCore import vtkPoints,vtkIdList
    from vtkmodules.vtkCommonDataModel import vtkCellArray,vtkPolyData,vtkStaticCellLocator
    check=check or (lambda:None);check()
    v=np.asarray(vertices,dtype=float);f=np.asarray(faces)
    a=np.asarray(start,dtype=float);b=np.asarray(end,dtype=float)
    if (v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or f.dtype.kind not in 'iu'
            or not len(v) or not len(f) or a.shape!=(2,) or b.shape!=(2,)
            or not np.isfinite(a).all() or not np.isfinite(b).all()):
        raise SceneError('Invalid surface or section endpoints.')
    if (type(samples) is not int or not 2<=samples<=10000 or type(max_work_bytes) is not int
            or max_work_bytes<4096 or type(max_candidates) is not int or max_candidates<1
            or len(v)*120+len(f)*220+samples*128>max_work_bytes):
        raise SceneError('Section exceeds its sampling or memory budget.')
    if f.min()<0 or f.max()>=len(v) or not np.isfinite(v[f]).all():
        raise SceneError('Surface faces must reference finite valid vertices.')
    distance=float(np.linalg.norm(b-a))
    if not np.isfinite(distance) or distance<=0:raise SceneError('Section endpoints must be distinct.')
    flat=v.copy();flat[~np.isfinite(flat)]=0.;flat[:,2]=0.
    points=vtkPoints();points.SetData(numpy_to_vtk(flat,deep=True))
    cells_array=np.empty((len(f),4),dtype=np.int64);cells_array[:,0]=3;cells_array[:,1:]=f
    cells=vtkCellArray();cells.SetCells(len(f),numpy_to_vtkIdTypeArray(cells_array.ravel(),deep=True))
    mesh=vtkPolyData();mesh.SetPoints(points);mesh.SetPolys(cells)
    locator=vtkStaticCellLocator();locator.SetDataSet(mesh);locator.BuildLocator();check()
    fractions=np.linspace(0.,1.,samples);xy=a[None,:]+fractions[:,None]*(b-a)[None,:]
    z=np.full(samples,np.nan);quality=np.zeros(samples,dtype=np.uint8);ids=vtkIdList();work=0
    scale=max(float(np.max(np.abs(v[np.isfinite(v)]))),1.)
    eps=max(1e-8,scale*1e-12)
    for i,p in enumerate(xy):
        if i%64==0:check()
        ids.Reset();locator.FindCellsWithinBounds((p[0]-eps,p[0]+eps,p[1]-eps,p[1]+eps,-eps,eps),ids)
        work+=ids.GetNumberOfIds()
        if work>max_candidates:raise SceneError('Section exceeds its intersection-work budget.')
        heights=[]
        for k in range(ids.GetNumberOfIds()):
            tri=v[f[ids.GetId(k)]];weights=_weights(tri[:,:2],p)
            if weights is not None and np.all(weights>=-1e-10) and np.all(weights<=1+1e-10):
                heights.append(float(weights@tri[:,2]))
        if heights:
            if max(heights)-min(heights)>1e-6:quality[i]=2
            else:quality[i]=1;z[i]=heights[0]
    connected=np.zeros(samples-1,dtype=bool)
    for i in range(samples-1):
        if i%64==0:check()
        if quality[i]!=1 or quality[i+1]!=1:continue
        p,q=xy[i],xy[i+1];ids.Reset()
        locator.FindCellsAlongLine((*p,0.),(*q,0.),eps,ids)
        work+=ids.GetNumberOfIds()
        if work>max_candidates:raise SceneError('Section exceeds its intersection-work budget.')
        intervals=[]
        for k in range(ids.GetNumberOfIds()):
            tri=v[f[ids.GetId(k)]];w0=_weights(tri[:,:2],p);w1=_weights(tri[:,:2],q)
            if w0 is None or w1 is None:continue
            span=_interval(w0,w1)
            if span is not None:intervals.append((*span,float(w0@tri[:,2]),float((w1-w0)@tri[:,2])))
        intervals.sort();reached=0.;active=[];ambiguous=False
        for lo,hi,z0,dz in intervals:
            if lo>reached+1e-9:break
            active=[old for old in active if old[1]>=lo-1e-10]
            work+=len(active)
            if work>max_candidates:raise SceneError('Section exceeds its intersection-work budget.')
            for old in active:
                left,right=max(lo,old[0]),min(hi,old[1])
                if left<=right and max(abs((z0+dz*t)-(old[2]+old[3]*t)) for t in (left,right))>1e-6:
                    ambiguous=True;break
            if ambiguous:break
            active.append((lo,hi,z0,dz));reached=max(reached,hi)
        connected[i]=not ambiguous and reached>=1-1e-9
    distances=fractions*distance
    for array in (distances,xy,z,quality,connected):array.setflags(write=False)
    check();return Section(distances,xy,z,quality,connected)
