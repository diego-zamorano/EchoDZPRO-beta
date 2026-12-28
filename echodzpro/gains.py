"""Seismic amplitude gains from SonarDZPRO v3.122.
Data are samples x traces. Distance is measured from the full active profile
origin, never from the current display window or processing block.
"""
import math
import numpy as np
from .distances import cumulative_distance

REFERENCED_DISTANCE='Seismic referenced X-distance decay'
TIMED_ENERGY='Seismic axis-time energy decay'
TIMED_FUNCTION='Seismic axis-time gain function'
WINDOW_NORMALIZE='Trace normalize by time window'
PARAMS = {
    'AGC-Gain': ('AGC window (ms)', 'Maximum gain (x)'),
    'Energy decay': ('Gain (dB / 100 ms)', 'Gain limit (dB)'),
    'Gain function': ('Time exponent', 'Reference time (ms)', 'Max. gain (dB)'),
    'Trace normalize': ('Target RMS', 'Maximum gain (x)'),
    WINDOW_NORMALIZE: ('Start time (ms)', 'End time (ms)', 'Target RMS', 'Maximum gain (x)'),
    'X-distance decay(db)': ('Variation (dB/100 m)',),
    REFERENCED_DISTANCE: ('Variation (dB/100 m)', 'Distance CRS EPSG'),
    TIMED_ENERGY: ('Gain (dB / 100 ms)', 'Gain limit (dB)'),
    TIMED_FUNCTION: ('Time exponent', 'Reference time (ms)', 'Max. gain (dB)'),
}
BOUNDS = {
    'AGC-Gain': ((0,1),(1e12,1e4)),
    'Energy decay': ((-100,0),(100,80)),
    'Gain function': ((0,np.finfo(float).eps,0),(6,1e12,80)),
    'Trace normalize': ((np.finfo(float).eps,1),(1e12,1e4)),
    WINDOW_NORMALIZE: ((-1e9,-1e9,np.finfo(float).eps,1),(1e9,1e9,1e12,1e4)),
    'X-distance decay(db)': ((-60,),(60,)),
    REFERENCED_DISTANCE: ((-60,1),(60,999999)),
    TIMED_ENERGY: ((-100,0),(100,80)),
    TIMED_FUNCTION: ((0,np.finfo(float).eps,0),(6,1e12,80)),
}
HORIZONTAL='X-distance decay(db)'

def energy_decay_factor(samples, fs, rate_db, limit_db, reference_seconds):
    """Amplitude gain ramp specified in decibels per reference duration."""
    t = np.arange(samples, dtype=float) / (fs * reference_seconds)
    return 10**(np.clip(rate_db * t, -80., limit_db) / 20.)

def defaults(op,fs,ns):
    dt=1000/fs
    return {'AGC-Gain':(min(20,max(3*dt,.12*ns*dt)),20),
            'Energy decay':(6,20),'Gain function':(1,10,40),
            'Trace normalize':(1000,20),WINDOW_NORMALIZE:(0,min(400,(ns-1)*dt),1000,20),HORIZONTAL:(-3,),REFERENCED_DISTANCE:(-3,4326),TIMED_ENERGY:(6,20),TIMED_FUNCTION:(1,10,40)}[op]

def validate(op,p,fs,n):
    lo,hi=BOUNDS[op]
    if len(p)!=len(lo) or not all(math.isfinite(x) and a<=x<=b for x,a,b in zip(p,lo,hi)):
        raise ValueError('Invalid seismic gain parameters.')
    if fs is None or not math.isfinite(fs) or fs<=0 or n<2:
        raise ValueError('Gain requires a calibrated seismic time axis.')
    if op==REFERENCED_DISTANCE and int(p[1])!=p[1]:raise ValueError('Invalid coordinate reference.')
    if op==WINDOW_NORMALIZE and p[0]>=p[1]:raise ValueError('The window start must precede its end.')
    if op=='AGC-Gain' and not 3<=math.floor(p[0]*fs/1000+.5)<n:
        raise ValueError('AGC window must contain at least 3 samples and be shorter than the trace.')

def profile_distance(profile,source_crs=None):
    if source_crs is not None and profile.coordinates is not None:
        from pyproj import CRS
        crs=CRS.from_user_input(source_crs);c=profile.coordinates
        if c.crs and not crs.equals(CRS.from_user_input(c.crs)):
            raise ValueError('Distance reference conflicts with the recorded coordinate reference.')
        units=(c.x_unit,c.y_unit)
        if units==('deg','deg'):
            if not crs.is_geographic:raise ValueError('Geographic coordinates require a geographic reference.')
        elif units[0]==units[1] and units[0] in ('m','ft'):
            expected=1. if units[0]=='m' else .3048
            if not crs.is_projected or any(abs(a.unit_conversion_factor-expected)>1e-9 for a in crs.axis_info[:2]):
                raise ValueError('Coordinate units do not match the projected reference.')
        else:raise ValueError('Unsupported coordinate units for distance.')
    d,note=cumulative_distance(profile,source_crs)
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

def apply(op,p,fs,data,*,distance=None,time_ms=None):
    a=np.asarray(data,dtype=float)
    if a.ndim!=2:raise ValueError('Gain needs samples x traces.')
    n,nt=a.shape;validate(op,p,fs,n)
    if op==WINDOW_NORMALIZE:
        time=np.asarray(time_ms,dtype=float) if time_ms is not None else None
        if time is None or time.shape!=(n,) or not np.isfinite(time).all() or np.any(np.diff(time)<=0):
            raise ValueError('A calibrated increasing full-trace time axis is required.')
        window=(time>=p[0])&(time<=p[1])
        if not window.any():raise ValueError('The time window does not contain any recorded samples.')
    if op in (HORIZONTAL,REFERENCED_DISTANCE):
        d=np.asarray(distance,dtype=float)
        if d.shape!=(nt,) or not np.isfinite(d).all() or (d<0).any() or (np.diff(d)<0).any():
            raise ValueError('Horizontal gain requires full-profile metric trace distances.')
        factor=10**(np.clip(p[0]*d/100,-60,60)/20)
    elif op in (TIMED_ENERGY,TIMED_FUNCTION):
        t=np.asarray(time_ms,dtype=float)
        if t.shape!=(n,) or not np.isfinite(t).all() or np.any(np.diff(t)<=0):
            raise ValueError('A finite increasing recorded time axis is required.')
        t=np.maximum(t,0.)
        if op==TIMED_ENERGY:
            factor=10**(np.clip(p[0]*t/100.,-80.,p[1])/20.)
        else:
            db=20*p[0]*(np.log10(np.maximum(t,p[1]))-np.log10(p[1]))
            factor=10**(np.minimum(db,p[2])/20.)
    elif op=='Energy decay':
        factor=energy_decay_factor(n,fs,p[0],p[1],.1)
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
            elif op==WINDOW_NORMALIZE:
                ref=b[window,:]; valid=np.isfinite(ref); count=valid.sum(axis=0)
                r=np.sqrt(np.sum(np.where(valid,ref,0.)**2,axis=0)/np.maximum(count,1))
                factor=np.ones_like(r)
                supported=(count>0)&np.isfinite(r)&(r>1e-12)
                factor[supported]=np.minimum(p[3],p[2]/r[supported])
                result=b*factor
            elif op in (HORIZONTAL,REFERENCED_DISTANCE):
                result=b.astype(np.float32)*factor[start:start+b.shape[1]].astype(np.float32)[None,:]
            else:
                result=b.astype(np.float32)*factor.astype(np.float32)[:,None]
            # MATLAB writes each gain stage as single precision.
            out[:,start:start+b.shape[1]]=result.astype(np.float32)
    out[~np.isfinite(a)|~np.isfinite(out)]=np.nan
    return out
