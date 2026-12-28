"""Radar filters in nanoseconds and MHz, on independent finite sample runs."""
import math

import numpy as np
from scipy.linalg import solve_toeplitz
from scipy.signal import lfilter
from . import filters1d, gains, spatial

DC = "Radar remove DC"
DEWOW = "Radar Dewow"
BAND = "Radar FFT Band-pass"
BUTTER = "Radar Butterworth Band-pass"
AGC = "Radar AGC"
LINEAR = "Radar linear gain"
EXP = "Radar exponential gain"
MANUAL = "Radar manual gain"
BACKGROUND = "Radar background removal"
MIX = "Radar trace mixing"
MEDIAN = "Radar separable median"
WEAK = "Radar mask weak traces"
PARTIAL = "Radar mask partial traces"
SPIKE = "Radar spiking deconvolution"
PREDICT = "Radar predictive deconvolution"
ENERGY_DECAY = "Radar energy decay"
# New IDs distinguish shared calculations from historical radar recipes.
# Each row maps visible MHz/ns values to the shared implementation's Hz/ms.
SHARED_FILTERS = {
    "Radar shared DC": ("Remove DC", ()),
    "Radar shared Dewow": ("Dewow", (1e-6,)),
    "Radar shared FFT Band-pass": ("FFT Band-pass", (1e6, 1e6, 1.)),
    "Radar shared FFT Low-pass": ("FFT Low-pass", (1e6, 1.)),
    "Radar shared FFT High-pass": ("FFT High-pass", (1e6, 1.)),
    "Radar shared Butterworth Band-pass": ("Butterworth Band-pass", (1e6, 1e6, 1.)),
    "Radar shared Butterworth Low-pass": ("Butterworth Low-pass", (1e6, 1.)),
    "Radar shared Butterworth High-pass": ("Butterworth High-pass", (1e6, 1.)),
    "Radar shared Notch": ("Notch", (1e6, 1e6, 1.)),
    "Radar shared Mean Time": ("Mean Time", (1e-6,)),
    "Radar shared Median Time": ("Median Time", (1e-6,)),
    "Radar shared Spiking deconvolution": (filters1d.SPIKE, (1e-6, 1.)),
    "Radar shared Predictive deconvolution": (filters1d.PREDICT, (1e-6, 1e-6, 1.)),
}
SHARED_AGC = "Radar shared AGC"
SHARED_GAIN = "Radar shared Gain function"
SHARED_NORMALIZE = "Radar shared Trace normalize"
SHARED_DISTANCE = "Radar shared X-distance decay"
SHARED_GAINS = {SHARED_AGC: ("AGC-Gain", (1e-6, 1.)),
                SHARED_GAIN: ("Gain function", (1., 1e-6, 1.)),
                SHARED_NORMALIZE: ("Trace normalize", (1., 1.))}
SHARED_SPATIAL = {"Radar shared " + name: name for name in (
    spatial.STRIPE, spatial.MEAN, spatial.SUB, spatial.STACK, spatial.BACKGROUND,
    spatial.DIFF, spatial.TAPER, *spatial.XY)}
SUPERSEDED = frozenset({DC, DEWOW, BAND, BUTTER, AGC, SPIKE, PREDICT, BACKGROUND, MIX})
DISPLAY_NAMES = {key: name for key, (name, _) in SHARED_FILTERS.items()}
DISPLAY_NAMES.update({key: name for key, (name, _) in SHARED_GAINS.items()})
DISPLAY_NAMES.update(SHARED_SPATIAL)
DISPLAY_NAMES[ENERGY_DECAY] = "Energy decay"
DISPLAY_NAMES[SHARED_DISTANCE] = gains.HORIZONTAL
FREQ = ("Low frequency (MHz)","High frequency (MHz)")
WINDOW = "Window (ns)"
WIDTH = "Odd trace count (1-101)"
LENGTH = "Operator duration (ns)"
LOAD = "Diagonal loading (%)"
PARAMS = {
    DC:(), DEWOW:(WINDOW,), BAND:(*FREQ,"Cosine transition width (MHz)"),
    BUTTER:(*FREQ,"Order (1-8)"), AGC:(WINDOW,"Maximum relative gain"),
    LINEAR:("Final gain",), EXP:("Final gain",), MANUAL:("Gain factor",),
    BACKGROUND:(), MIX:(WIDTH,), MEDIAN:(WINDOW,WIDTH),
    WEAK:("Threshold (% median nonzero RMS)",), PARTIAL:(),
    SPIKE:(LENGTH,LOAD), PREDICT:(LENGTH,"Prediction lag (ns)",LOAD),
}
LEGACY_OPERATIONS = tuple(PARAMS)
PARAMS.update({
    SHARED_AGC: ("AGC window (ns)", "Maximum gain (x)"),
    ENERGY_DECAY: ("Gain (dB / µs)", "Gain limit (dB)"),
})
PARAMS.update({key: tuple(label.replace("(Hz)", "(MHz)").replace("(ms)", "(ns)")
                          for label in filters1d.PARAMS[name])
               for key, (name, _) in SHARED_FILTERS.items()})
PARAMS.update({key: tuple(label.replace("(ms)", "(ns)") for label in gains.PARAMS[name])
               for key, (name, _) in SHARED_GAINS.items()})
PARAMS.update({key: tuple(label.replace("(ms)", "(ns)") for label in spatial.PARAMS[name])
               for key, name in SHARED_SPATIAL.items()})
PARAMS[SHARED_DISTANCE] = (*gains.PARAMS[gains.HORIZONTAL], "Distance CRS EPSG (0 = native)")
BOUNDS = {key: tuple(tuple(v / scale for v, scale in zip(bound, scales, strict=True))
                     for bound in gains.BOUNDS[name]) for key, (name, scales) in SHARED_GAINS.items()}
BOUNDS[ENERGY_DECAY] = ((-100., 0.), (100., 80.))
GAINS = {LINEAR,EXP,MANUAL,AGC,ENERGY_DECAY,SHARED_DISTANCE, *SHARED_GAINS}
# Trace-local shared filters also apply to airborne records; their temporal
# operators are independent of the absolute start time of each trace.
AIRBORNE_OPERATIONS = frozenset({DC,DEWOW,BAND,BUTTER} | GAINS | {
    key for key in SHARED_FILTERS
})
GRID = {BACKGROUND,MIX,MEDIAN,WEAK, *SHARED_SPATIAL}
QC = {WEAK,PARTIAL}


def defaults(op,fs,ns):
    dt = 1e9/fs
    hi = min(20.,fs/4e6)
    lo = min(3.,hi/4)
    length = min(max(100.,2*dt),128*dt)
    win = min(max(dt,200.),dt*100001)
    if op == ENERGY_DECAY:
        return 3., 20.
    if op == SHARED_AGC:
        return min(win, max(3, ns - 1) * dt), 20.
    if op == SHARED_GAIN:
        return 1., max(dt, 100.), 40.
    if op == SHARED_DISTANCE:
        return -3., 0.
    if op in SHARED_GAINS:
        return gains.defaults(SHARED_GAINS[op][0], fs, ns)
    if op in SHARED_SPATIAL:
        name = SHARED_SPATIAL[op]
        if name in spatial.XY or name == spatial.TAPER:
            return min(3, ns) * dt, 3
        return spatial.defaults(name, fs, ns)
    if op in SHARED_FILTERS:
        name, scales = SHARED_FILTERS[op]
        time_window = min(max(3., round(win / dt)), max(3, ns - 1)) * dt
        if name in filters1d.WINDOWS:
            return (time_window,)
        if name in (filters1d.SPIKE, filters1d.PREDICT):
            taps = min(128, max(2, ns // 5), max(2, ticks(length, dt)))
            return (taps * dt, 1.) if name == filters1d.SPIKE else (taps * dt, dt, 1.)
        if name == "Notch":
            return hi, .1 * hi, 15.
        if name.startswith("FFT"):
            return (lo, hi, 10.) if name.endswith("Band-pass") else (
                (hi, 10.) if name.endswith("Low-pass") else (lo, 10.))
        if name.startswith("Butterworth"):
            return (lo, hi, 4) if name.endswith("Band-pass") else (
                (hi, 4) if name.endswith("Low-pass") else (lo, 4))
        return tuple(v / s for v, s in zip(filters1d.defaults(name, fs, ns), scales, strict=True))
    return {DC:(), DEWOW:(win,), BAND:(lo,hi,min(1.,lo)), BUTTER:(lo,hi,4),
            AGC:(win,30), LINEAR:(10,), EXP:(10,), MANUAL:(2,),
            BACKGROUND:(), MIX:(5,), MEDIAN:(min(max(50.,dt),dt*100001),3),
            WEAK:(10,), PARTIAL:(), SPIKE:(length,1),
            PREDICT:(length,min(max(dt,25.),128*dt),1)}[op]


def ticks(x,dt):
    return math.floor(x/dt+.5)


def validate(op,p,fs,ns):
    if op not in PARAMS or len(p)!=len(PARAMS[op]) or not all(math.isfinite(x) for x in p):
        raise ValueError("Invalid radar parameters.")
    if not fs or not math.isfinite(fs) or fs<=0:
        raise ValueError("Missing radar sampling frequency.")
    if op in SHARED_FILTERS:
        name, scales = SHARED_FILTERS[op]
        filters1d.validate(name, tuple(v * s for v, s in zip(p, scales, strict=True)), fs, ns)
        return
    if op == SHARED_DISTANCE:
        gains.validate(gains.HORIZONTAL, p[:1], fs, ns)
        if not 0 <= p[1] <= 999999 or p[1] != int(p[1]):
            raise ValueError("Use a valid distance CRS EPSG code.")
        return
    if op in SHARED_GAINS:
        name, scales = SHARED_GAINS[op]
        gains.validate(name, tuple(v * s for v, s in zip(p, scales, strict=True)), fs, ns)
        return
    if op in SHARED_SPATIAL:
        name = SHARED_SPATIAL[op]
        values = (p[0] * 1e-6, *p[1:]) if name in spatial.XY or name == spatial.TAPER else p
        spatial.validate(name, values, fs, ns)
        return
    if op == ENERGY_DECAY and not (-100. <= p[0] <= 100. and 0. <= p[1] <= 80.):
        raise ValueError("Use a gain rate from -100 to 100 dB/µs and a limit from 0 to 80 dB.")
    dt = 1e9/fs
    if op in (DEWOW,MEDIAN,AGC) and not 1 <= p[0]/dt <= 100001:
        raise ValueError("Window must span 1 to 100001 samples.")
    if op==AGC and not 1<=p[1]<=1000:
        raise ValueError("Maximum gain must be between 1 and 1000.")
    if op in (BAND,BUTTER):
        lo,hi,w = p
        ny = fs/2e6
        if not 0 < lo < hi < ny:
            raise ValueError(f"Require 0 < low < high < {ny:g} MHz.")
        if op==BAND and not 0<=w<=min(lo,ny-hi):
            raise ValueError("Transition extends outside the frequency range.")
        if op==BUTTER and not (1<=w<=8 and w==int(w)):
            raise ValueError("Butterworth order must be an integer from 1 to 8.")
    if op in (LINEAR,EXP,MANUAL) and (not 0<=p[0]<=1e6 or (op==EXP and not p[0])):
        raise ValueError("Gain must be 0 to 1e6, positive for exponential gain.")
    if op in (MIX,MEDIAN) and not (1<=p[-1]<=101 and p[-1]%2==1):
        raise ValueError("Trace count must be odd, from 1 to 101.")
    if op==WEAK and not 0<=p[0]<=100:
        raise ValueError("Threshold must be between 0 and 100 percent.")
    if op in (SPIKE,PREDICT):
        if not 2<=ticks(p[0],dt)<=128 or not .01<=p[-1]<=100:
            raise ValueError("Operator must span 2 to 128 samples and loading 0.01 to 100 percent.")
        if op==PREDICT and not 1<=ticks(p[1],dt)<=128:
            raise ValueError("Prediction lag must span 1 to 128 samples.")


def runs(mask):
    edges = np.flatnonzero(np.diff(np.r_[False,mask,False]))
    return zip(edges[::2],edges[1::2])


def moving(x,w,median=False,shorten=True):
    # MATLAB's even windows use the current sample and its left neighbour as centre.
    n = len(x)
    if shorten:
        w = min(w,n)
    start = np.maximum(0,np.arange(n)-w//2)
    stop = np.minimum(n,np.arange(n)+(w+1)//2)
    if not median:
        sums = np.r_[0.,np.cumsum(x,dtype=float)]
        return (sums[stop]-sums[start])/(stop-start)
    from numpy.lib.stride_tricks import sliding_window_view
    padded = np.pad(x.astype(float),(w//2,(w-1)//2),constant_values=np.nan)
    windows = sliding_window_view(padded,w)
    step = max(1,250000//w)
    return np.concatenate([np.nanmedian(windows[i:i+step],axis=1) for i in range(0,n,step)])


def spectral_weight(op,p,freq):
    lo,hi,w = p
    if op==BAND:
        if not w:
            mask = (freq>=lo)&(freq<=hi)
        else:
            def ramp(t):
                return .5-.5*np.cos(np.pi*np.clip(t,0,1))
            mask = ramp((freq-lo+w)/w)*ramp((hi+w-freq)/w)
    else:
        mask = np.zeros_like(freq)
        mask[1:] = 1/np.sqrt(1+(lo/freq[1:])**(2*w))/np.sqrt(1+(freq[1:]/hi)**(2*w))
    return mask


def _trace(x,op,p,dt):
    n = len(x)
    if op==DC:
        return x-x.mean()
    if op in (DEWOW,MEDIAN,AGC):
        w = ticks(p[0],dt)
        if op==MEDIAN:
            return moving(x,w,True)
        if op==DEWOW:
            return x-moving(x,w)
        ref = np.sqrt(np.mean(x*x))
        if ref==0:
            return x
        local = np.sqrt(np.maximum(0,moving(x*x,w)))
        return x*np.minimum(p[1],ref/np.maximum(local,ref/p[1]))
    if op in (BAND,BUTTER):
        if n<3:
            return np.full(n,np.nan)
        lo,hi,w = p
        pad = min(n-1,4096,max(1,math.ceil(3000/(dt*lo))))
        z = np.pad(x,pad,mode="reflect")
        freq = np.fft.rfftfreq(len(z),dt/1000)
        mask = spectral_weight(op,p,freq)
        return np.fft.irfft(np.fft.rfft(z)*mask,n=len(z))[pad:pad+n]
    if op not in (SPIKE,PREDICT):
        raise ValueError("Unsupported radar filter.")
    m = ticks(p[0],dt)
    lag = ticks(p[1],dt) if op==PREDICT else 0
    if n<max(2*m,lag+m+1):
        return np.full(n,np.nan)
    centered = x-x.mean()
    r = np.array([centered[:n-j]@centered[j:] for j in range(m+lag)])
    if r[0]==0:
        return x
    r /= r[0]
    col = r[:m].copy()
    col[0] += p[-1]/100
    if lag:
        h = np.r_[1.,np.zeros(lag-1),-solve_toeplitz(col,r[lag:lag+m])]
    else:
        h = solve_toeplitz(col,np.r_[1.,np.zeros(m-1)])
        h /= h[0]
    y = lfilter(h,[1.],x)
    y[:len(h)-1] = np.nan
    return y


def distance(profile, epsg):
    from .distances import cumulative_distance
    from pyproj import CRS

    source_crs = CRS.from_epsg(int(epsg)) if epsg else None
    result, note = cumulative_distance(profile, source_crs=source_crs)
    if result is None:
        raise ValueError("X-distance decay requires measured distance for every trace. " + note)
    return result


def apply(op,p,fs,data,*,records=None,partial=None,check=None,progress=None,distance=None):
    """One derived layer; leave every unsupported or missing sample masked."""
    ns,nt = data.shape
    def step(i,n):
        if check:
            check()
        if progress:
            progress(i,n)
    step(0,1)
    validate(op,p,fs,ns)
    if op in SHARED_SPATIAL:
        name = SHARED_SPATIAL[op]
        values = (p[0] * 1e-6, *p[1:]) if name in spatial.XY or name == spatial.TAPER else p
        result = np.full(data.shape, np.nan)
        fully_valid = np.isfinite(data).all(axis=0)
        breaks = ~fully_valid[:-1] | ~fully_valid[1:]
        if records is not None:
            breaks |= np.abs(np.diff(records)) != 1
        edges = np.r_[0, np.flatnonzero(breaks) + 1, nt]
        for lo, hi in zip(edges[:-1], edges[1:]):
            step(lo, nt)
            section = data[:, lo:hi]
            if hi - lo == 1 and not fully_valid[lo]:
                result[:, lo:hi] = section
            else:
                result[:, lo:hi] = spatial.apply(name, values, fs, section)
        result[~np.isfinite(result)] = np.nan
        step(1, 1)
        return result
    if op in SHARED_FILTERS or op in SHARED_GAINS or op in (ENERGY_DECAY, SHARED_DISTANCE):
        if op == SHARED_DISTANCE and distance is None:
            raise ValueError("X-distance decay requires measured distance for every trace.")
        result = np.full(data.shape, np.nan)
        factor = (gains.energy_decay_factor(ns, fs, *p, 1e-6).astype(np.float32)
                  if op == ENERGY_DECAY else None)
        for first in range(0, nt, 24):
            step(first, nt)
            columns = slice(first, first + 24)
            block = np.asarray(data[:, columns], dtype=float)
            if op in SHARED_FILTERS:
                name, scales = SHARED_FILTERS[op]
                result[:, columns] = filters1d.apply(
                    name, tuple(v * s for v, s in zip(p, scales, strict=True)), fs, block)
            elif op in SHARED_GAINS:
                name, scales = SHARED_GAINS[op]
                result[:, columns] = gains.apply(name, tuple(v * s for v, s in zip(p, scales, strict=True)), fs, block)
            elif op == SHARED_DISTANCE:
                result[:, columns] = gains.apply(gains.HORIZONTAL, p[:1], fs, block, distance=distance[columns])
            else:
                with np.errstate(over="ignore", invalid="ignore"):
                    result[:, columns] = block.astype(np.float32) * factor[:, None]
        result[~np.isfinite(result)] = np.nan
        step(1,1)
        return result
    a = np.asarray(data,dtype=np.float32).astype(float)
    if np.isinf(a).any():
        raise ValueError("Radar amplitude exceeds the processing range.")
    if op in (MANUAL,LINEAR,EXP):
        t = np.linspace(0,1,ns)
        gain = np.full(ns,p[0]) if op==MANUAL else (
            1+(p[0]-1)*t if op==LINEAR else np.exp(math.log(p[0])*t))
        a *= gain[:,None]
    elif op==PARTIAL:
        if partial is None:
            raise ValueError("Original sample mask required.")
        a[:,partial] = np.nan
    elif op==WEAK:
        rms = np.sqrt(np.nansum(a*a,axis=0)/np.maximum(1,np.isfinite(a).sum(axis=0)))
        positive = rms[rms>0]
        if positive.size:
            a[:,rms<np.median(positive)*p[0]/100] = np.nan
    elif op not in (BACKGROUND,MIX):
        for j,trace in enumerate(a.T):
            if j%32==0:
                step(j,nt*(2 if op==MEDIAN else 1))
            for start,end in runs(np.isfinite(trace)):
                trace[start:end] = _trace(trace[start:end],op,p,1e9/fs)
    if op==MEDIAN:
        # The first pass is stored in the reference single-precision trace buffer.
        a = a.astype(np.float32).astype(float)
    if op in (BACKGROUND,MIX,MEDIAN):
        ids = np.arange(nt) if records is None else np.asarray(records)
        valid = np.isfinite(a).any(axis=0)
        edges = np.flatnonzero(np.r_[True,(np.abs(np.diff(ids))!=1)|~valid[:-1]|~valid[1:],True])
        for i,j in zip(edges[:-1],edges[1:]):
            if check:
                check()
            if not valid[i] or j-i<2:
                continue
            section = a[:,i:j]
            if op==BACKGROUND:
                count = np.isfinite(section).sum(axis=1)
                section -= (np.nansum(section,axis=1)/np.maximum(1,count)*(count>=2))[:,None]
            else:
                for k,row in enumerate(section):
                    if k%32==0:
                        offset = ns*nt if op==MEDIAN else 0
                        step(offset+ns*i+k*(j-i),offset+ns*nt)
                    for start,end in runs(np.isfinite(row)):
                        row[start:end] = moving(row[start:end],int(p[-1]),op==MEDIAN,False)
    result = a.astype(np.float32)
    if np.isinf(result).any():
        raise ValueError("Radar filter overflow. Reduce the gain.")
    step(1,1)
    return result.astype(float)
