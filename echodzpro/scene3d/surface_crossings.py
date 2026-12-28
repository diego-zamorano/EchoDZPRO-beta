"""Resolve cross-profile XY intersections without inventing a vertical match."""
import heapq
import numpy as np
from .geometry import SceneError


def split_intersections(arrays, *, check, max_comparisons=2_000_000, max_splits=50000):
    """Split at consistent intersections; reject overlaps and conflicting Z.

    Intersection values are interpolated from the input lines. This does not
    establish that the interpretations represent the same physical horizon.
    """
    segments=[]
    for owner,points in enumerate(arrays):
        for index,(a,b) in enumerate(zip(points[:-1],points[1:])):
            if np.array_equal(a[:2],b[:2]):
                if abs(a[2]-b[2])>1e-9:
                    raise SceneError('Repeated XY within a profile has conflicting heights.')
                continue
            segments.append((float(min(a[0],b[0])),float(max(a[0],b[0])),
                             float(min(a[1],b[1])),float(max(a[1],b[1])),owner,index,a,b))
    segments.sort(key=lambda s:s[0])
    active={};expiry=[];splits={};comparisons=0;split_count=0
    def cross(a,b):return float(a[0]*b[1]-a[1]*b[0])
    for key,seg in enumerate(segments):
        if key%256==0:check()
        xmin,xmax,ymin,ymax,owner,index,a,b=seg
        while expiry and expiry[0][0]<xmin:
            _,old=heapq.heappop(expiry);active.pop(old,None)
        for other in active.values():
            comparisons+=1
            if comparisons>max_comparisons:
                raise SceneError('Crossing check exceeds its work budget; select shorter profile segments.')
            if comparisons%8192==0:check()
            _,_,lo,hi,owner2,index2,c,d=other
            if owner==owner2 or ymax<lo or hi<ymin:continue
            r=b[:2]-a[:2];s=d[:2]-c[:2];q=c[:2]-a[:2]
            den=cross(r,s);tol=1e-12*max(float(np.linalg.norm(r)*np.linalg.norm(s)),1.)
            if abs(den)<=tol:
                if abs(cross(q,r))>1e-12*max(float(np.linalg.norm(q)*np.linalg.norm(r)),1.):continue
                axis=int(np.argmax(np.abs(r)));left=max(min(a[axis],b[axis]),min(c[axis],d[axis]))
                right=min(max(a[axis],b[axis]),max(c[axis],d[axis]))
                if right-left>1e-9:raise SceneError('Overlapping profile segments are ambiguous; resolve them before interpolation.')
                if right>=left and not any(np.array_equal(p[:2],q[:2]) for p in (a,b) for q in (c,d)):
                    raise SceneError('Collinear touching profiles need an explicit shared vertex.')
                continue
            t=cross(q,s)/den;u=cross(q,r)/den
            if not (-1e-12<=t<=1+1e-12 and -1e-12<=u<=1+1e-12):continue
            t=float(np.clip(t,0,1));u=float(np.clip(u,0,1))
            z1=float(a[2]+t*(b[2]-a[2]));z2=float(c[2]+u*(d[2]-c[2]))
            if abs(z1-z2)>1e-9:
                raise SceneError('Crossing profiles have conflicting heights at interpolated intersections; resolve them before interpolation.')
            if t==0:point=a.copy()
            elif t==1:point=b.copy()
            elif u==0:point=c.copy()
            elif u==1:point=d.copy()
            else:point=np.array([*(a[:2]+t*r),z1])
            split_count+=int(0<t<1)+int(0<u<1)
            if split_count>max_splits:raise SceneError('Surface intersections exceed the point or memory budget.')
            if 0<t<1:splits.setdefault((owner,index),[]).append((t,point))
            if 0<u<1:splits.setdefault((owner2,index2),[]).append((u,point))
        active[key]=seg;heapq.heappush(expiry,(xmax,key))
    output=[]
    for owner,points in enumerate(arrays):
        result=[]
        for index,point in enumerate(points[:-1]):
            result.append(point)
            for _,shared in sorted(splits.get((owner,index),()),key=lambda item:item[0]):
                if not np.array_equal(result[-1][:2],shared[:2]):result.append(shared)
        if len(points):result.append(points[-1])
        output.append(np.asarray(result,dtype=float).reshape(-1,3))
    check()
    return output
