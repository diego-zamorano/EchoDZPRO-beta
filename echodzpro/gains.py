"""Seismic amplitude gains from SonarDZPRO v3.122.
Data are samples x traces. Distance is measured from the full active profile
origin, never from the current display window or processing block.
"""
import math
import numpy as np
from .distances import cumulative_distance

PARAMS = {
    'AGC-Gain': ('AGC window (ms)', 'Maximum gain (x)'),
    'Energy decay': ('Gain (dB / 100 ms)', 'Gain limit (dB)'),
    'Gain function': ('Time exponent', 'Reference time (ms)', 'Max. gain (dB)'),
    'Trace normalize': ('Target RMS', 'Maximum gain (x)'),
    'X-distance decay(db)': ('Variation (dB/100 m)',),
}
BOUNDS = {
    'AGC-Gain': ((0,1),(1e12,1e4)),
    'Energy decay': ((-100,0),(100,80)),
    'Gain function': ((0,np.finfo(float).eps,0),(6,1e12,80)),
    'Trace normalize': ((np.finfo(float).eps,1),(1e12,1e4)),
    'X-distance decay(db)': ((-60,),(60,)),
}
HORIZONTAL='X-distance decay(db)'

def defaults(op,fs,ns):
    dt=1000/fs
    return {'AGC-Gain':(min(20,max(3*dt,.12*ns*dt)),20),
            'Energy decay':(6,20),'Gain function':(1,10,40),
            'Trace normalize':(1000,20),HORIZONTAL:(-3,)}[op]

def validate(op,p,fs,n):
    lo,hi=BOUNDS[op]
    if len(p)!=len(lo) or not all(math.isfinite(x) and a<=x<=b for x,a,b in zip(p,lo,hi)):
        raise ValueError('Invalid seismic gain parameters.')
    if fs is None or not math.isfinite(fs) or fs<=0 or n<2:
        raise ValueError('Gain requires a calibrated seismic time axis.')
    if op=='AGC-Gain' and not 3<=math.floor(p[0]*fs/1000+.5)<n:
        raise ValueError('AGC window must contain at least 3 samples and be shorter than the trace.')

def profile_distance(profile):
    d,note=cumulative_distance(profile)
    if d is None:raise ValueError('Horizontal gain requires valid metric distances for every trace: '+note)
    return d

def _agc(a,win,max_gain):
    # MATLAB movmean even windows are centered between current and previous sample.
    out=np.full(a.shape,np.nan)
    n=a.shape[0]
    for j in range(a.shape[1]):
        x=a[:,j];finite=np.isfinite(x)
        if not finite.any():continue
        rms=np.full(n,np.nan)
        edges=np.flatnonzero(np.diff(np.r_[False,finite,False]))
        for l,h in edges.reshape(-1,2):
            i=np.arange(h-l);lo=np.maximum(0,i-win//2);hi=np.minimum(h-l,i+(win+1)//2)
            sq=x[l:h]**2;c=np.r_[0.,np.cumsum(sq)]
            rms[l:h]=np.sqrt(np.maximum(0,(c[hi]-c[lo])/(hi-lo)))
        reference=np.median(rms[finite])
        out[finite,j]=x[finite]*np.minimum(max_gain,reference/np.maximum(rms[finite],1e-6))
    return out

def apply(op,p,fs,data,*,distance=None):
    a=np.asarray(data,dtype=float)
    if a.ndim!=2:raise ValueError('Gain needs samples x traces.')
    n,nt=a.shape;validate(op,p,fs,n)
    if op==HORIZONTAL:
        d=np.asarray(distance,dtype=float)
        if d.shape!=(nt,) or not np.isfinite(d).all() or (d<0).any() or (np.diff(d)<0).any():
            raise ValueError('Horizontal gain requires full-profile metric trace distances.')
        factor=10**(np.clip(p[0]*d/100,-60,60)/20)
    elif op=='Energy decay':
        t=np.arange(n)*1000/fs
        factor=10**(np.clip(p[0]*t/100,-80,p[1])/20)
    elif op=='Gain function':
        t=np.arange(n)*1000/fs
        db=20*p[0]*(np.log10(np.maximum(t,p[1]))-np.log10(p[1]))
        factor=10**(np.minimum(db,p[2])/20)
    out=np.full(a.shape,np.nan)
    for start in range(0,nt,48):
        b=a[:,start:start+48]
        with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
            if op=='AGC-Gain':
                result=_agc(b,math.floor(p[0]*fs/1000+.5),p[1])
            elif op=='Trace normalize':
                valid=np.isfinite(b);count=valid.sum(axis=0)
                r=np.sqrt(np.sum(np.where(valid,b,0.)**2,axis=0)/np.maximum(count,1))
                result=b*np.minimum(p[1],p[0]/np.maximum(r,1e-12))
            elif op==HORIZONTAL:
                result=b.astype(np.float32)*factor[start:start+b.shape[1]].astype(np.float32)[None,:]
            else:
                result=b.astype(np.float32)*factor.astype(np.float32)[:,None]
            # MATLAB writes each gain stage as single precision.
            out[:,start:start+b.shape[1]]=result.astype(np.float32)
    out[~np.isfinite(a)|~np.isfinite(out)]=np.nan
    return out
