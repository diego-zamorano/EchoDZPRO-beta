"""Conservative RMS dropout detection on original, consecutive trace IDs."""
import math
import numpy as np


def noise_floor(raw, valid=None):
    # Match the original 256 x 256 regular sampling grid across all blocks.
    ix=np.ix_(*(np.floor(np.linspace(0,n-1,min(n,256))+.5).astype(int) for n in raw.shape))
    values=abs(raw[ix].astype(float))
    if valid is not None:values=values[valid[ix]]
    values=np.sort(values[np.isfinite(values)])
    return max(np.finfo(float).tiny,.01*values[math.ceil(.75*len(values))-1] if values.size else 0.)


def rolling(x,width):
    ix=np.arange(len(x))
    lo=np.maximum(ix-width//2,0)
    hi=np.minimum(ix+(width+1)//2,len(x))
    def sums(a):
        prefix=np.concatenate([np.zeros_like(a[:1]),np.cumsum(a,axis=0)])
        return prefix[hi]-prefix[lo]
    bad=~np.isfinite(x)
    out=sums(np.where(bad,0.,x))/(hi-lo).reshape((-1,)+(1,)*(x.ndim-1))
    out[sums(bad.astype(int))>0]=np.nan
    return out


def qualifying(mask,count):
    result=np.zeros(len(mask),bool)
    for a,b in np.flatnonzero(np.diff(np.r_[False,mask,False])).reshape(-1,2):
        if b-a>=count:result[a:b]=True
    return result


def detect(x,fs,params,records=None,floor=None):
    """SonarDZPRO detector 271. Never bridge an omitted acquisition or NoData."""
    ns,nt=x.shape
    dt=1000/fs
    window,radius,threshold,duration=params[:4]
    radius=int(radius)
    w=max(3,min(ns,math.floor(window/dt+.5)))
    count=max(1,math.ceil(duration/dt-1e-9))
    ids=np.arange(nt) if records is None else np.asarray(records,dtype=np.int64)
    if ids.shape!=(nt,) or np.any(np.diff(ids)<=0):
        raise ValueError("RMS dropout detection requires increasing native trace IDs.")
    if floor is None:floor=noise_floor(x)
    bad=np.zeros_like(x,dtype=bool)
    repair=bad.copy()
    y=x.copy()
    if nt<5:return y,bad,repair
    energy=np.sqrt(np.maximum(0,rolling(x*x,w)))
    boundaries=np.r_[0,np.flatnonzero(np.diff(ids)!=1)+1,nt]
    for start,stop in zip(boundaries,boundaries[1:]):
        for j in range(start+2,stop-2):
            left=slice(max(start,j-radius),j)
            right=slice(j+1,min(stop,j+1+radius))
            ref=np.minimum(np.median(energy[:,left],axis=1),np.median(energy[:,right],axis=1))
            support=(ref>floor)&np.isfinite(energy[:,j])
            low=support&(energy[:,j]<=ref*(threshold/100))
            zero=support&(x[:,j]==0)&(x[:,left]!=0).any(axis=1)&(x[:,right]!=0).any(axis=1)
            bad[:,j]=qualifying(low,count)|qualifying(zero,count)
    if len(params)==4:
        y[bad]=0.
        return y,bad,repair
    gap,correlation=params[4:]
    for left in range(nt-2):
        if not bad[:,left+1].any():continue
        for right in range(left+2,min(nt,left+int(gap)+2)):
            if ids[right]-ids[left]!=right-left:break
            inside=slice(left+1,right)
            candidate=~bad[:,left]&~bad[:,right]&bad[:,inside].all(axis=1)
            if not candidate.any():continue
            a,b=x[:,left],x[:,right]
            ma,mb=rolling(a,w),rolling(b,w)
            va=np.maximum(0,rolling(a*a,w)-ma**2)
            vb=np.maximum(0,rolling(b*b,w)-mb**2)
            denom=np.sqrt(va*vb)
            good=candidate&(denom>0)&(rolling(a*b,w)-ma*mb>=correlation*denom)
            for j in range(left+1,right):
                alpha=(j-left)/(right-left)
                y[good,j]=((1-alpha)*a[good]).astype(np.float32)+(alpha*b[good]).astype(np.float32)
                repair[good,j]=True
    return y,bad,repair
