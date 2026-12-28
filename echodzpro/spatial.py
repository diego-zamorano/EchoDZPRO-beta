"""Seismic spatial operators in the native sample and record grids."""
import math
import numpy as np
from scipy.ndimage import minimum_filter1d,maximum_filter1d,correlate1d

STRIPE="Stripe compensation"
MEAN="Running mean X"
SUB="Subtract running mean X"
SEG_MEAN="Segmented running mean X"
SEG_SUB="Segmented subtract running mean X"
SEG_DIFF="Segmented trace difference"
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
SEG_PARAMS={SEG_MEAN:("Window (traces)","Maximum GPS gap (m)","CRS EPSG"), SEG_SUB:("Window (traces)","Maximum GPS gap (m)","CRS EPSG")}
SEG_PARAMS[SEG_DIFF]=("Maximum GPS gap (m)","CRS EPSG")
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
    if not fs or fs<=0 or len(p)!=len((SEG_PARAMS|PARAMS)[op]) or not all(math.isfinite(x) and x>=0 for x in p):
        raise ValueError("Invalid spatial parameters.")
    if op in (SEG_MEAN,SEG_SUB) and (not 1<=p[0]<=4096 or int(p[0])!=p[0] or p[1]<=0 or int(p[2])!=p[2] or p[2]<=0):
        raise ValueError('Invalid segment window, maximum GPS gap or coordinate reference.')
    if op==SEG_DIFF and (p[0]<=0 or p[1]<=0 or int(p[1])!=p[1]):
        raise ValueError('Invalid maximum GPS gap or coordinate reference.')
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
    if op==SEG_DIFF:return 1
    if op==LOW_MASK:return int(p[1])
    if op==LOW_REPAIR:return int(p[1]+p[4]+1)
    if op in (DIFF,MASK,REPAIR):return 1
    if op in (TAPER,BACKGROUND):return 0
    return int(p[1 if op in XY else 0])//2


def mean(x,axis):
    n=np.isfinite(x).sum(axis=axis,keepdims=True)
    return np.nansum(x,axis=axis,keepdims=True)/np.maximum(n,1)

def navigation_segments(profile, max_gap_m, source_crs):
    """Explicit metric gap limit; missing positions are segment zero."""
    from pyproj import CRS, Transformer
    from pyproj.exceptions import ProjError
    if isinstance(max_gap_m,bool) or not np.isfinite(max_gap_m) or max_gap_m<=0:
        raise ValueError('Maximum navigation gap must be positive and finite.')
    c=profile.coordinates
    if c is None or not source_crs:
        raise ValueError('Navigation and a named coordinate reference are required.')
    try:
        crs=CRS.from_user_input(source_crs)
        if c.crs and not CRS.from_user_input(c.crs).equals(crs):
            raise ValueError('The processing reference conflicts with the recorded coordinate reference.')
        units=(c.x_unit,c.y_unit)
        if units==('deg','deg') and crs.is_geographic:
            good=c.horizontal_valid & (np.abs(c.x)<=180) & (np.abs(c.y)<=90)
            x,y=c.x,c.y
        elif units==('m','m') and crs.is_projected and all(abs(a.unit_conversion_factor-1)<1e-12 for a in crs.axis_info[:2]):
            good=c.horizontal_valid
            x,y=Transformer.from_crs(crs,4326,always_xy=True,allow_ballpark=False).transform(c.x,c.y)
            x,y=np.asarray(x),np.asarray(y)
            good &= np.isfinite(x)&np.isfinite(y)&(np.abs(y)<=90)&(np.abs(x)<=180)
            crs=CRS.from_epsg(4326)
        else:raise ValueError('Navigation units and coordinate reference do not match.')
        adjacent=good[:-1]&good[1:]
        distances=np.full(len(good)-1,np.nan)
        from .distances import geodesic_inverse
        _,_,dist=geodesic_inverse(crs.get_geod(),np.asarray(x[:-1])[adjacent],np.asarray(y[:-1])[adjacent],np.asarray(x[1:])[adjacent],np.asarray(y[1:])[adjacent])
        distances[adjacent]=dist
    except ProjError as exc:raise ValueError('Cannot calculate navigation distances.') from exc
    breaks=(~adjacent)|(~np.isfinite(distances))|(distances>max_gap_m)|(np.abs(np.diff(profile.record_ids))!=1)
    segments=np.zeros(len(good),dtype=np.int64)
    label=0
    for i in range(len(good)):
        if good[i]:
            if i==0 or breaks[i-1]:label+=1
            segments[i]=label
    return segments


def moving(x,n,axis,kind,*,check=None):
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
        if n > 500000:
            raise ValueError("Spatial averaging window exceeds the working-memory limit.")
        a=np.moveaxis(x,axis,0)
        out=np.full(a.shape,np.nan,dtype=np.float64)
        left=n//2; right=(n-1)//2
        width=max(1,min(a.shape[1],250000//(n+128)))
        weights=np.ones(n)
        for c in range(0,a.shape[1],width):
            stop=min(a.shape[1],c+width)
            step=max(1,250000//(stop-c)-n)
            for j in range(0,len(a),step):
                if check:check()
                end=min(len(a),j+step)
                lo=max(0,j-left); hi=min(len(a),end+right)
                block=a[lo:hi,c:stop]
                valid=np.isfinite(block); clean=np.where(valid,block,0.)
                with np.errstate(over="ignore",invalid="ignore"):
                    sums=correlate1d(clean,weights,axis=0,mode="constant",cval=0.)
                    count=correlate1d(valid.astype(float),weights,axis=0,mode="constant",cval=0.)
                    magnitude=correlate1d(np.abs(clean),weights,axis=0,mode="constant",cval=0.)
                    means=sums/np.maximum(count,1)
                    unstable=(count>1)&((~np.isfinite(sums))|(~np.isfinite(magnitude))|((magnitude>0)&(np.abs(sums)<magnitude*1e-8)))
                unstable[:j-lo]=False;unstable[end-lo:]=False
                for k,(row,col) in enumerate(np.argwhere(unstable)):
                    if check and k%64==0:check()
                    values=block[max(0,row-left):min(len(block),row+right+1),col]
                    values=values[np.isfinite(values)]
                    try:means[row,col]=math.fsum(float(v)/len(values) for v in values)
                    except OverflowError:means[row,col]=np.nan
                means[~valid]=np.nan
                out[j:end,c:stop]=means[j-lo:end-lo]
        y=np.moveaxis(out,0,axis)
    y[~np.isfinite(x)]=np.nan
    return y


def moving_segmented(x, n, segments, kind, *, check=None):
    """Move along traces without crossing caller-supplied segment boundaries.

    Zero labels are unlocated traces and become NoData. Segments must be
    contiguous; this function does not infer gaps or choose a distance limit.
    """
    x=np.asarray(x,dtype=float)
    labels=np.asarray(segments)
    if x.ndim!=2 or labels.shape!=(x.shape[1],) or labels.dtype.kind not in 'iu' or np.any(labels<0):
        raise ValueError('Provide one nonnegative integer segment per trace.')
    if type(n) is not int or n<1 or kind not in (MEAN,SUB,STACK):
        raise ValueError('Invalid segmented trace operation or window.')
    out=x.copy()
    boundaries=np.r_[0,np.flatnonzero(labels[1:]!=labels[:-1])+1,len(labels)]
    seen=set()
    for lo,hi in zip(boundaries[:-1],boundaries[1:]):
        label=int(labels[lo])
        if not label:
            out[:,lo:hi]=np.nan
            continue
        if label in seen:raise ValueError('Segment labels must be contiguous.')
        seen.add(label)
        block=x[:,lo:hi]
        result=moving(block,n,1,AVG,check=check)
        out[:,lo:hi]=block-result if kind==SUB else result
    return out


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


def apply(op,p,fs,x,*,offset=0,total=None,background=None,records=None,segments=None,check=None):
    ns,nt=x.shape
    validate(op,p,fs,ns)
    total=nt if total is None else total
    if op==SEG_DIFF:
        if segments is None:raise ValueError('Explicit navigation segments are required.')
        labels=np.asarray(segments)
        if labels.shape!=(nt,) or labels.dtype.kind not in 'iu' or np.any(labels<0):raise ValueError('Invalid navigation segments.')
        y=np.full(x.shape,np.nan)
        for j in range(nt):
            if labels[j]==0:continue
            if j==0 and offset>0:continue  # Previous trace lies outside this block.
            if j==0 or labels[j]!=labels[j-1]:y[:,j]=np.where(np.isfinite(x[:,j]),0.,np.nan)
            else:y[:,j]=x[:,j]-x[:,j-1]
    elif op in (SEG_MEAN,SEG_SUB):
        if segments is None:raise ValueError('Explicit navigation segments are required.')
        y=moving_segmented(x,int(p[0]),segments,MEAN if op==SEG_MEAN else SUB,check=check)
    elif op in XY:
        m=max(2,math.floor(p[0]*fs/1000+.5))
        y=moving(moving(x,m,0,op,check=check),int(p[1]),1,op,check=check)
    elif op in (MEAN,STACK,SUB):
        y=moving(x,int(p[0]),1,AVG,check=check)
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
                    return migration.migrated_grid(source,index,profile,si,ti,check=check)
                width=max(1,min(48,1000000//profile.shape[0]))
                for start in range(0,len(ti),width):
                    if check:check()
                    part=slice(start,start+width)
                    out[:,part]=migration.migrated_grid(source,index,profile,si,ti[part],check=check)
                return out
            stack = Stack(source.layers[index+1:],stack.next_id)
            break
    fs=sample_rate(profile)
    ns,nt=profile.shape
    distance=stack.distance(profile)
    segments={l.id:navigation_segments(profile,l.value[0] if l.operation==SEG_DIFF else l.value[1],f'EPSG:{int(l.value[1] if l.operation==SEG_DIFF else l.value[2])}') for l in stack.layers if l.visible and l.operation in (SEG_MEAN,SEG_SUB,SEG_DIFF)}
    backgrounds={}
    def blocks(s,indices):
        margin=sum(halo(l.operation,l.value) for l in s.layers if l.visible and l.operation in (PARAMS|SEG_PARAMS))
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
                                                      np.arange(lo,hi),return_mask=True,check=check)
            y=s.evaluate(raw,profile.valid_mask[:,sl],fs=fs,
                records=profile.record_ids[sl],distance=None if distance is None else distance[sl],
                offset=lo,total=nt,backgrounds=backgrounds,protected=protected,
                segments={key:value[sl] for key,value in segments.items()},profile=profile,check=check)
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
