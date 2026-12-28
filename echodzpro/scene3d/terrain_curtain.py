"""Place a relative radar curtain on an explicitly interpreted terrain mesh."""
from dataclasses import dataclass
import numpy as np
from .geometry import SceneError


@dataclass(frozen=True,slots=True)
class TerrainCurtain:
    vertices: np.ndarray
    faces: np.ndarray
    amplitudes: np.ndarray
    covered_intervals: int
    total_intervals: int


def _weights(triangle,point):
    a,b,c=triangle;v0=b-a;v1=c-a;v2=point-a
    det=v0[0]*v1[1]-v0[1]*v1[0]
    scale=max(np.linalg.norm(v0)*np.linalg.norm(v1),1.)
    if abs(det)<=1e-14*scale:return None
    u=(v2[0]*v1[1]-v2[1]*v1[0])/det
    v=(v0[0]*v2[1]-v0[1]*v2[0])/det
    return np.array([1-u-v,u,v])


def _interval(w0,w1,tolerance=1e-10):
    """Segment interval within a convex triangle in barycentric coordinates."""
    lo,hi=0.,1.
    for a,b in zip(w0,w1-w0):
        if abs(b)<1e-15:
            if a < -tolerance:return None
        elif b>0:lo=max(lo,(-tolerance-a)/b)
        else:hi=min(hi,(-tolerance-a)/b)
    return (max(0.,lo),min(1.,hi)) if lo<=hi and hi>=0 and lo<=1 else None


def align_curtain_to_terrain(terrain,vertices,faces,amplitudes,*,check=None,
                             max_work_bytes=256*1024**2,max_candidates=1_000_000):
    """Interpolate DEM heights only over completely covered curtain intervals.

    Terrain faces are used as given, not re-triangulated. Barycentric interval
    coverage ensures a displayed face cannot cross a hole in the terrain mesh.
    Heights at the curtain's existing XY positions are interpolated within DEM
    triangles and linearly joined along preview intervals. Inputs are untouched.
    This is display geometry; the caller must document and confirm that the DEM
    represents the selected radar surface and identify the vertical datum.
    """
    from vtkmodules.util.numpy_support import numpy_to_vtk,numpy_to_vtkIdTypeArray
    from vtkmodules.vtkCommonCore import vtkPoints,vtkIdList
    from vtkmodules.vtkCommonDataModel import vtkCellArray,vtkPolyData,vtkStaticCellLocator
    check=check or (lambda:None);check()
    tv=np.asarray(terrain.vertices);tf=np.asarray(terrain.faces)
    v=np.asarray(vertices);f=np.asarray(faces);a=np.asarray(amplitudes)
    if (tv.ndim!=2 or tv.shape[1]!=3 or tf.ndim!=2 or tf.shape[1]!=3 or tf.dtype.kind not in 'iu'
            or v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or f.dtype.kind not in 'iu'
            or a.shape!=(len(v),) or not len(tf) or not len(f)):
        raise SceneError('Invalid terrain or curtain mesh.')
    if (type(max_work_bytes) is not int or max_work_bytes<4096 or type(max_candidates) is not int or max_candidates<1
            or len(tv)*120+len(tf)*220+len(v)*180+len(f)*120>max_work_bytes):
        raise SceneError('Terrain alignment exceeds its resource budget.')
    if (tf.min()<0 or tf.max()>=len(tv) or f.min()<0 or f.max()>=len(v)
            or not np.isfinite(tv[tf]).all() or not np.isfinite(v).all() or not np.isfinite(a).all()):
        raise SceneError('Mesh faces must reference finite valid vertices.')
    tv=np.asarray(tv,dtype=float);v=np.asarray(v,dtype=float);a=np.asarray(a,dtype=float)
    flat=tv.copy();flat[~np.isfinite(flat)]=0.;flat[:,2]=0.
    points=vtkPoints();points.SetData(numpy_to_vtk(flat,deep=True))
    data=np.empty((len(tf),4),dtype=np.int64);data[:,0]=3;data[:,1:]=tf
    cells=vtkCellArray();cells.SetCells(len(tf),numpy_to_vtkIdTypeArray(data.ravel(),deep=True))
    mesh=vtkPolyData();mesh.SetPoints(points);mesh.SetPolys(cells)
    locator=vtkStaticCellLocator();locator.SetDataSet(mesh);locator.BuildLocator();check()
    xy,inverse=np.unique(v[:,:2],axis=0,return_inverse=True)
    columns=inverse[f];lo=columns.min(axis=1);hi=columns.max(axis=1)
    if np.any((columns!=lo[:,None])&(columns!=hi[:,None])):
        raise SceneError('Expected a curtain with at most two horizontal positions per face.')
    pairs,pair_index=np.unique(np.column_stack((lo,hi)),axis=0,return_inverse=True)
    heights=np.full(len(xy),np.nan);conflict=np.zeros(len(xy),dtype=bool)
    covered=np.zeros(len(pairs),dtype=bool);ids=vtkIdList();used=0
    span=float(np.max(np.ptp(xy,axis=0))) if len(xy) else 0.
    tolerance=max(1e-8,span*1e-12)
    for k,(i,j) in enumerate(pairs):
        if k%64==0:check()
        p0,p1=xy[i],xy[j];ids.Reset()
        locator.FindCellsAlongLine((*p0,0.),(*p1,0.),tolerance,ids)
        if ids.GetNumberOfIds()>8192:
            raise SceneError('Terrain alignment exceeds its per-interval intersection budget.')
        used+=ids.GetNumberOfIds()
        if used>max_candidates:raise SceneError('Terrain alignment exceeds its intersection-work budget.')
        intervals=[];endpoint=[[],[]]
        for q in range(ids.GetNumberOfIds()):
            if q%256==0:check()
            triangle=tv[tf[ids.GetId(q)]];w0=_weights(triangle[:,:2],p0);w1=_weights(triangle[:,:2],p1)
            if w0 is None or w1 is None:continue
            span_interval=_interval(w0,w1)
            if span_interval is None:continue
            z0=float(w0@triangle[:,2]);zdelta=float((w1-w0)@triangle[:,2])
            intervals.append((*span_interval,z0,zdelta))
            if span_interval[0]<=1e-10:endpoint[0].append(float(w0@triangle[:,2]))
            if span_interval[1]>=1-1e-10:endpoint[1].append(float(w1@triangle[:,2]))
        if not intervals or not endpoint[0] or not endpoint[1]:continue
        intervals.sort();reached=0.;active=[];ambiguous=False
        for start,end,z0,zdelta in intervals:
            if start>reached+1e-9:break
            active=[old for old in active if old[1]>=start-1e-10]
            used+=len(active)
            if used>max_candidates:raise SceneError('Terrain alignment exceeds its intersection-work budget.')
            for old in active:
                right=min(end,old[1]);left=max(start,old[0])
                if left<=right and max(abs((z0+zdelta*t)-(old[2]+old[3]*t)) for t in (left,right))>1e-5:
                    ambiguous=True;break
            if ambiguous:break
            active.append((start,end,z0,zdelta))
            reached=max(reached,end)
        if ambiguous or reached<1-1e-9:continue
        if any(max(values)-min(values)>1e-5 for values in endpoint):continue
        covered[k]=True
        for point,values in ((i,endpoint[0]),(j,endpoint[1])):
            height=float(np.mean(values))
            if np.isfinite(heights[point]) and abs(heights[point]-height)>1e-5:conflict[point]=True
            else:heights[point]=height
    confirmed=(covered&~conflict[pairs[:,0]]&~conflict[pairs[:,1]]
               &np.isfinite(heights[pairs[:,0]])&np.isfinite(heights[pairs[:,1]]))
    valid=confirmed[pair_index]
    new_faces=f[valid].astype(np.int64,copy=True)
    if not len(new_faces):raise SceneError('No curtain faces have continuous valid DEM coverage.')
    out=v.copy();out[:,2]+=heights[inverse]
    out_faces=np.unique(new_faces.ravel());out[~np.isfinite(out)]=np.nan
    if not np.isfinite(out[out_faces]).all():raise SceneError('Invalid projected curtain geometry.')
    values=a.copy()
    for array in (out,new_faces,values):array.setflags(write=False)
    check();return TerrainCurtain(out,new_faces,values,int(confirmed.sum()),len(pairs))
