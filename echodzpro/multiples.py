"""Water-bottom reverberation diagnostics. All time arguments are milliseconds."""
import math
import numpy as np


def multiples(data, bottom, dt, records, sensitivity=.5, *, mask=None, origin=0., progress=None):
    """Return predicted and energy-supported TWT (trace x order 2,3,4)."""
    samples = np.asarray(data)
    ns,nt = samples.shape
    p = np.asarray(bottom,dtype=float)
    ids = np.asarray(records,dtype=float)
    if (p.shape != (nt,) or ids.shape != (nt,) or not np.isfinite(ids).all()
            or np.any(np.diff(ids)<=0) or not np.isfinite([dt,sensitivity,origin]).all()
            or dt<=0 or not 0<=sensitivity<=1 or ns<1
            or (mask is not None and (mask.shape!=samples.shape or mask.dtype.kind!="b"))):
        raise ValueError("Check TWT sampling, sensitivity, mask and increasing trace IDs.")
    expected = p[:,None]*np.arange(2,5)
    expected[(~np.isfinite(expected)) | (expected<=0) | (expected<origin)
             | (expected>origin+(ns-1)*dt)] = np.nan
    hits = np.full_like(expected,np.nan)
    if ns<12 or nt<3:
        return expected,hits
    w = min(max(3,min(101,2*math.floor(.75/dt)+1)),2*((ns-1)//2)+1)
    kernel = np.ones(w)
    raw = hits.copy()
    radius = hits.copy()
    for j,base_time in enumerate(p):
        if progress and j%max(1,math.ceil(nt/80))==0:progress(.8*j/nt)
        if not np.isfinite(base_time) or base_time<max(8,2*w)*dt:continue
        for k,t in enumerate(expected[j]):
            if not np.isfinite(t):continue
            r = min(.18*base_time,max(4*dt,(.012+.028*sensitivity)*t))
            lo = max(1,math.ceil((t-r-origin)/dt))
            hi = min(ns-2,math.floor((t+r-origin)/dt))
            if hi-lo<2:continue
            flank = max(w,math.floor(r/dt+.5))
            pad = (w+1)//2
            left = max(0,lo-2*pad-flank)
            right = min(ns,hi+2*pad+flank+1)
            a = samples[left:right,j].astype(float)
            if not np.isfinite(a).all() or (mask is not None and not mask[left:right,j].all()):
                continue
            a -= np.median(a)
            env = np.sqrt(np.convolve(a*a,kernel,"same")/np.convolve(np.ones(len(a)),kernel,"same"))
            l,h = lo-left,hi-left
            bg = np.r_[env[max(0,l-pad-flank):l-pad+1] if l>=pad else [],
                       env[h+pad:h+pad+flank+1]]
            if len(bg)<6:continue
            base = np.median(bg)
            sigma = 1.4826*np.median(abs(bg-base))
            at = l+np.argmax(env[l:h+1])
            if at==l or at==h:continue
            threshold = max((4.5-1.8*sensitivity)*sigma,(.75-.35*sensitivity)*base)
            if env[at]<=base+max(threshold,np.spacing(env.max())):continue
            raw[j,k] = origin+(left+at)*dt
            radius[j,k] = r
    window = 4+math.floor(4*sensitivity)
    for k in range(3):
        residual = raw[:,k]-expected[:,k]
        minimum = max(3,math.ceil(5-2*sensitivity)+k//2)
        for j in np.flatnonzero(np.isfinite(residual)):
            start = np.searchsorted(ids,ids[j]-window)
            stop = np.searchsorted(ids,ids[j]+window,side="right")
            tol = max(3*dt,min(1.5,.35*radius[j,k]))
            if np.sum(abs(residual[start:stop]-residual[j])<=tol)>=minimum:
                hits[j,k] = raw[j,k]
        if progress:progress(.8+.2*(k+1)/3)
    return expected,hits
