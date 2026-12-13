"""Seismic spatial operators in the native sample and record grids."""
import math
import numpy as np
from scipy.ndimage import minimum_filter1d,maximum_filter1d

STRIPE="Stripe compensation"
MEAN="Running mean X"
SUB="Subtract running mean X"
STACK="Stack local"
BACKGROUND="Remove background"
DIFF="Trace difference"
AVG="Average XY"
MED="Median XY"
DILATE="Dilate XY"
ERODE="Erode XY"
TAPER="Taper borders"
MASK="Dropout mask"
REPAIR="Dropout interpolation"
LOW_MASK="RMS dropout mute (zero)"
LOW_REPAIR="RMS dropout interpolation"
RMS_FIELDS=("RMS window (ms)", "Neighbours per side", "Relative threshold (%)", "Minimum duration (ms)")
DROPOUT=(MASK,REPAIR,LOW_MASK,LOW_REPAIR)
XY=(AVG,MED,DILATE,ERODE)
WINDOW=("Window (traces)",)
PARAMS={LOW_MASK:RMS_FIELDS,LOW_REPAIR:RMS_FIELDS+("Maximum gap (traces)","Minimum signed correlation"),
        STRIPE:WINDOW+("Maximum gain",),MEAN:WINDOW,SUB:WINDOW,STACK:WINDOW,
        BACKGROUND:(),DIFF:(),TAPER:("Edge (ms)","Edge (traces)"),
        MASK:("Minimum zero run (ms)",),REPAIR:("Minimum zero run (ms)","Minimum correlation (0-1)"),
        **{op:("Window (ms)", "Window (traces)") for op in XY}}

def defaults(op,fs,ns):
    if op in (LOW_MASK,LOW_REPAIR):
        dt=1000/fs
        basic=(min(ns*dt,max(3*dt,1.)),3,10.,min(ns*dt,max(dt,1.)))
        return basic if op==LOW_MASK else basic+(1,.9)
    if op in XY:return (max(2000/fs,1.),3)
    if op==STRIPE:return (5,3)
    if op==TAPER:return (1.,3)
    if op==MASK:return (1.,)
    if op==REPAIR:return (1.,.9)
    return (5,) if PARAMS[op] else ()


def validate(op,p,fs,ns):
    if not fs or fs<=0 or len(p)!=len(PARAMS[op]) or not all(math.isfinite(x) and x>=0 for x in p):
        raise ValueError("Invalid spatial parameters.")
    if op in (LOW_MASK,LOW_REPAIR):
        dt=1000/fs
        if (ns<3 or not dt<=p[0]<=ns*dt or not dt<=p[3]<=ns*dt or not .1<=p[2]<=80
                or not 2<=p[1]<=20 or int(p[1])!=p[1]
                or (op==LOW_REPAIR and (not 1<=p[4]<=10 or int(p[4])!=p[4] or p[5]>1))):
            raise ValueError("Check RMS window, neighbours (2-20), threshold (0.1-80%), duration, gap (1-10) and correlation (0-1).")
    if op in XY+(MASK,REPAIR) and not 0<p[0]<=1000*ns/fs:
        raise ValueError("Window must fit the original sample duration.")
    if op==STRIPE and not 1<=p[1]<=10000:
        raise ValueError("Maximum gain must be between 1 and 10000.")
    if op==REPAIR and p[1]>1:
        raise ValueError("Minimum correlation must be within 0 to 1.")
    if op in XY+(MEAN,SUB,STRIPE,STACK,TAPER):
        n=p[1 if op in XY+(TAPER,) else 0]
        if not float(n).is_integer() or n<(0 if op==TAPER else 1) or n>4096:
            raise ValueError("Use an integer trace window up to 4096.")


def halo(op,p):
    if op==LOW_MASK:return int(p[1])
    if op==LOW_REPAIR:return int(p[1]+p[4]+1)
    if op in (DIFF,MASK,REPAIR):return 1
    if op in (TAPER,BACKGROUND):return 0
    return int(p[1 if op in XY else 0])//2


def mean(x,axis):
    n=np.isfinite(x).sum(axis=axis,keepdims=True)
    return np.nansum(x,axis=axis,keepdims=True)/np.maximum(n,1)


def moving(x,n,axis,kind):
    # Left-biased even windows. Shrink endpoints, preserve missing centres.
    n=min(n,2*x.shape[axis])
    if n==1:return x.copy()
    if kind in (DILATE,ERODE):
        fn,fill=(maximum_filter1d,-np.inf) if kind==DILATE else (minimum_filter1d,np.inf)
        y=fn(np.where(np.isfinite(x),x,fill),n,axis=axis,mode="constant",cval=fill)
    elif kind==MED:
        a=np.moveaxis(x,axis,0)
        pad=np.pad(a,((n//2,(n-1)//2),(0,0)),constant_values=np.nan)
        windows=np.lib.stride_tricks.sliding_window_view(pad,n,axis=0)
        out=np.empty_like(a)
        step=max(1,500000//(a.shape[1]*n))
        for j in range(0,len(a),step):
            w=windows[j:j+step]
            target=out[j:j+step]
            good=np.isfinite(a[j:j+step])
            target[:]=np.nan
            if good.any():target[good]=np.nanmedian(w[good],axis=-1)
        y=np.moveaxis(out,0,axis)
    else:
        a=np.moveaxis(x,axis,0)
        k=np.arange(len(a))
        lo=np.maximum(0,k-n//2)
        hi=np.minimum(len(a),k+(n+1)//2)
        def sums(z):
            prefix=np.vstack((np.zeros((1,a.shape[1])),np.cumsum(z,axis=0)))
            return prefix[hi]-prefix[lo]
        count=sums(np.isfinite(a))
        y=np.moveaxis(sums(np.where(np.isfinite(a),a,0.))/np.maximum(1,count),0,axis)
    y[~np.isfinite(x)]=np.nan
    return y


def dropout(x,run,correlation,records=None):
    # Only isolated, supported zero runs in ORIGINAL. No edge extrapolation.
    y=x.copy()
    for j in range(1,x.shape[1]-1):
        if records is not None and not np.all(np.diff(records[j-1:j+2])==1):continue
        left,mid,right=x[:,j-1:j+2].T
        candidate=(mid==0)&np.isfinite(left)&np.isfinite(right)&(left!=0)&(right!=0)
        edges=np.flatnonzero(np.diff(np.r_[False,candidate,False]))
        for start,stop in edges.reshape(-1,2):
            if stop-start<run:continue
            if correlation is None:
                y[start:stop,j]=np.nan
            else:
                a,b=left[start:stop],right[start:stop]
                if len(a)<3:continue
                u,v=a-a.mean(),b-b.mean()
                denom=np.linalg.norm(u)*np.linalg.norm(v)
                if denom>0 and u@v>=correlation*denom:
                    y[start:stop,j]=(a+b)/2
    return y


def apply(op,p,fs,x,*,offset=0,total=None,background=None,records=None):
    ns,nt=x.shape
    validate(op,p,fs,ns)
    total=nt if total is None else total
    if op in XY:
        m=max(2,math.floor(p[0]*fs/1000+.5))
        y=moving(moving(x,m,0,op),int(p[1]),1,op)
    elif op in (MEAN,STACK,SUB):
        y=moving(x,int(p[0]),1,AVG)
        if op==SUB:y=x-y
    elif op==BACKGROUND:
        y=x-(mean(x,1) if background is None else background)
    elif op==DIFF:
        y=np.diff(x,axis=1,prepend=x[:,:1])
    elif op==STRIPE:
        r=np.sqrt(mean(x*x,0))
        r[~np.isfinite(x).any(axis=0,keepdims=True)]=np.nan
        ref=moving(r,int(p[0]),1,MED)
        y=x*np.clip(ref/np.maximum(r,1e-12),1/p[1],p[1])
    elif op in (LOW_MASK,LOW_REPAIR):
        from .dropout import detect
        y=detect(x,fs,p,records,background)[0]
    elif op in (MASK,REPAIR):
        return dropout(x,max(1,math.ceil(p[0]*fs/1000-1e-9)),None if op==MASK else p[1],records)
    elif op==TAPER:
        def edge(index,length,count):
            n=min(length//2,count)
            if not n:return np.ones(len(index))
            return .5-.5*np.cos(np.pi*np.minimum(np.minimum(index,length-index-1),n)/n)
        y=x*edge(np.arange(ns),ns,int(p[0]*fs/1000+.5))[:,None]
        y*=edge(offset+np.arange(nt),total,int(p[1]))[None,:]
    else:raise ValueError("Unsupported operator.")
    return y.astype(np.float32).astype(float)

def grid(stack,profile,si,ti,*,out=None,check=None):
    """Compute sparse display or Cut using original neighbouring traces."""
    from .filters1d import sample_rate
    from .processing import Stack
    from . import migration
    source = None
    for index, layer in enumerate(stack.layers):
        if layer.visible and layer.operation in migration.PARAMS:
            source = stack
            if index == len(stack.layers)-1:
                if out is None:
                    return migration.migrated_grid(source,index,profile,si,ti)
                width=max(1,min(48,1000000//profile.shape[0]))
                for start in range(0,len(ti),width):
                    if check:check()
                    part=slice(start,start+width)
                    out[:,part]=migration.migrated_grid(source,index,profile,si,ti[part])
                return out
            stack = Stack(source.layers[index+1:],stack.next_id)
            break
    fs=sample_rate(profile)
    ns,nt=profile.shape
    distance=stack.distance(profile)
    backgrounds={}
    def blocks(s,indices):
        margin=sum(halo(l.operation,l.value) for l in s.layers if l.visible and l.operation in PARAMS)
        width=max(1,min(256,1500000//ns))
        start=0
        while start<len(indices):
            if check:check()
            first=int(indices[start])
            stop=int(np.searchsorted(indices,first+width))
            lo=max(0,first-margin)
            hi=min(nt,int(indices[stop-1])+1+margin)
            selected=indices[start:stop]-lo
            sl=slice(lo,hi)
            if source is None:
                raw,protected=profile.amplitudes[:,sl],None
            else:
                raw,protected=migration.migrated_grid(source,index,profile,np.arange(ns),
                                                      np.arange(lo,hi),return_mask=True)
            y=s.evaluate(raw,profile.valid_mask[:,sl],fs=fs,
                records=profile.record_ids[sl],distance=None if distance is None else distance[sl],
                offset=lo,total=nt,backgrounds=backgrounds,protected=protected)
            yield slice(start,stop),y[:,selected]
            start=stop
    for k,l in enumerate(stack.layers):
        if l.visible and l.operation in (LOW_MASK,LOW_REPAIR):
            from .dropout import noise_floor
            backgrounds[l.id]=noise_floor(profile.amplitudes,profile.valid_mask)
        if l.visible and l.operation==BACKGROUND:
            prefix=Stack(stack.layers[:k],stack.next_id)
            sums=np.zeros((ns,1))
            counts=np.zeros_like(sums)
            for _,block in blocks(prefix,np.arange(nt)):
                sums+=np.nansum(block,axis=1,keepdims=True)
                counts+=np.isfinite(block).sum(axis=1,keepdims=True)
            backgrounds[l.id]=sums/np.maximum(counts,1)
    if out is None:
        out=np.empty((len(si),len(ti)))
    order=np.argsort(ti)
    for pos,block in blocks(stack,np.asarray(ti)[order]):
        out[:,order[pos]]=block[si]
    return out
