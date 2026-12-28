"""Experimental VTK-free terrain alignment. Not connected to the viewer.

The indexed triangles remain authoritative: missing DEM faces remain holes.
"""
import numpy as np

from .geometry import SceneError
from .terrain_curtain import TerrainCurtain, _interval, _weights


class _BoxTree:
    """Bounded hierarchy of projected triangle boxes, not a triangulation."""
    def __init__(self,vertices,faces,*,check,leaf_size=24):
        self.faces=faces
        triangles=vertices[faces,:2]
        self.low=triangles.min(axis=1);self.high=triangles.max(axis=1)
        del triangles
        self.centres=(self.low+self.high)*.5
        self.order=np.arange(len(faces),dtype=np.int64)
        self.nodes=[];self.check=check
        self._build(0,len(faces),leaf_size)

    def _build(self,start,end,leaf_size):
        self.check()
        selected=self.order[start:end]
        low=self.low[selected].min(axis=0);high=self.high[selected].max(axis=0)
        node=len(self.nodes);self.nodes.append(None)
        if end-start<=leaf_size:
            self.nodes[node]=(low,high,-1,-1,start,end)
        else:
            bounds=np.ptp(self.centres[selected],axis=0)
            axis=int(np.argmax(bounds));middle=(start+end)//2
            partition=np.argpartition(self.centres[selected,axis],middle-start)
            self.order[start:end]=selected[partition]
            left=self._build(start,middle,leaf_size)
            right=self._build(middle,end,leaf_size)
            self.nodes[node]=(low,high,left,right,start,end)
        return node

    @staticmethod
    def _intersects(p0,p1,low,high,tolerance):
        low=low-tolerance;high=high+tolerance
        delta=p1-p0;first=0.;last=1.
        for axis in (0,1):
            if abs(delta[axis])<=np.finfo(float).eps:
                if p0[axis]<low[axis] or p0[axis]>high[axis]:return False
            else:
                t0=(low[axis]-p0[axis])/delta[axis]
                t1=(high[axis]-p0[axis])/delta[axis]
                first=max(first,min(t0,t1));last=min(last,max(t0,t1))
                if first>last:return False
        return True

    def candidates(self,p0,p1,tolerance,*,limit):
        found=[];stack=[0];visited=0
        while stack:
            visited+=1
            if visited%64==0:self.check()
            index=stack.pop();low,high,left,right,start,end=self.nodes[index]
            # Expand by both the requested spatial tolerance and a small
            # scale-relative amount matching barycentric edge tolerance.
            pad=tolerance+float(np.max(high-low))*1e-10
            if not self._intersects(p0,p1,low,high,pad):continue
            if left>=0:
                stack.extend((left,right));continue
            for face in self.order[start:end]:
                face=int(face)
                pad=tolerance+float(np.max(self.high[face]-self.low[face]))*1e-10
                if self._intersects(p0,p1,self.low[face],self.high[face],pad):
                    found.append(face)
                    if len(found)>limit:
                        raise SceneError('Terrain alignment exceeds its per-interval intersection budget.')
        found.sort()
        return found


def align_curtain_to_terrain_numpy(terrain,vertices,faces,amplitudes,*,check=None,
                                    max_work_bytes=256*1024**2,max_candidates=1_000_000):
    """Align using bounded NumPy-only spatial indexing and barycentric tests.

    A face is kept only when its full horizontal interval has consistent,
    continuous coverage by the original finite DEM triangles. Overlapping
    triangles with conflicting heights are rejected. Source arrays are not
    changed and no datum is inferred.
    """
    check=check or (lambda:None);check()
    tv=np.asarray(terrain.vertices);tf=np.asarray(terrain.faces)
    v=np.asarray(vertices);f=np.asarray(faces);a=np.asarray(amplitudes)
    if (tv.ndim!=2 or tv.shape[1]!=3 or tf.ndim!=2 or tf.shape[1]!=3 or tf.dtype.kind not in 'iu'
            or v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or f.dtype.kind not in 'iu'
            or a.shape!=(len(v),) or not len(tf) or not len(f)):
        raise SceneError('Invalid terrain or curtain mesh.')
    if (type(max_work_bytes) is not int or max_work_bytes<4096 or type(max_candidates) is not int or max_candidates<1
            or len(tv)*160+len(tf)*320+len(v)*200+len(f)*160>max_work_bytes):
        raise SceneError('Terrain alignment exceeds its resource budget.')
    if (tf.min()<0 or tf.max()>=len(tv) or f.min()<0 or f.max()>=len(v)
            or not np.isfinite(tv[tf]).all() or not np.isfinite(v).all() or not np.isfinite(a).all()):
        raise SceneError('Mesh faces must reference finite valid vertices.')
    tv=np.asarray(tv,dtype=float);v=np.asarray(v,dtype=float);a=np.asarray(a,dtype=float)
    index=_BoxTree(tv,tf,check=check)
    xy,inverse=np.unique(v[:,:2],axis=0,return_inverse=True)
    columns=inverse[f];lo=columns.min(axis=1);hi=columns.max(axis=1)
    if np.any((columns!=lo[:,None])&(columns!=hi[:,None])):
        raise SceneError('Expected a curtain with at most two horizontal positions per face.')
    pairs,pair_index=np.unique(np.column_stack((lo,hi)),axis=0,return_inverse=True)
    heights=np.full(len(xy),np.nan);conflict=np.zeros(len(xy),dtype=bool)
    covered=np.zeros(len(pairs),dtype=bool);used=0
    span=float(np.max(np.ptp(xy,axis=0))) if len(xy) else 0.
    tolerance=max(1e-8,span*1e-12)
    for k,(i,j) in enumerate(pairs):
        if k%64==0:check()
        p0,p1=xy[i],xy[j]
        candidates=index.candidates(p0,p1,tolerance,limit=8192)
        used+=len(candidates)
        if used>max_candidates:raise SceneError('Terrain alignment exceeds its intersection-work budget.')
        intervals=[];endpoint=[[],[]]
        for q,face in enumerate(candidates):
            if q%256==0:check()
            triangle=tv[tf[face]];w0=_weights(triangle[:,:2],p0);w1=_weights(triangle[:,:2],p1)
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
            active.append((start,end,z0,zdelta));reached=max(reached,end)
        if ambiguous or reached<1-1e-9:continue
        if any(max(values)-min(values)>1e-5 for values in endpoint):continue
        covered[k]=True
        for point,values in ((i,endpoint[0]),(j,endpoint[1])):
            height=float(np.mean(values))
            if np.isfinite(heights[point]) and abs(heights[point]-height)>1e-5:conflict[point]=True
            else:heights[point]=height
    confirmed=(covered&~conflict[pairs[:,0]]&~conflict[pairs[:,1]]
               &np.isfinite(heights[pairs[:,0]])&np.isfinite(heights[pairs[:,1]]))
    new_faces=f[confirmed[pair_index]].astype(np.int64,copy=True)
    if not len(new_faces):raise SceneError('No curtain faces have continuous valid DEM coverage.')
    out=v.copy();out[:,2]+=heights[inverse]
    out_faces=np.unique(new_faces.ravel());out[~np.isfinite(out)]=np.nan
    if not np.isfinite(out[out_faces]).all():raise SceneError('Invalid projected curtain geometry.')
    values=a.copy()
    for array in (out,new_faces,values):array.setflags(write=False)
    check();return TerrainCurtain(out,new_faces,values,int(confirmed.sum()),len(pairs))
