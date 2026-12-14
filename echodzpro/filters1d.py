"""Trace-local seismic filters ported from SonarDZPRO v3.122.
Samples x traces. MATLAB mirror padding, cosine masks and single output.
No GUI dependencies. Missing spans are independent; unsupported short spans
remain invalid rather than synthesizing data.
"""
import math
import numpy as np
from scipy.ndimage import median_filter
from echodzpro.domain import AxisKind, Modality

# Display name -> ordered parameter labels (MATLAB dispatch in docs).
SPIKE = "Spiking deconvolution"
PREDICT = "Predictive deconvolution"
PARAMS = {
    SPIKE: ("Operator length (ms)", "Diagonal loading (%)"),
    PREDICT: ("Operator length (ms)", "Prediction lag (ms)", "Diagonal loading (%)"),
    "Remove DC": (),
    "Dewow": ("Trend window (ms)",),
    "FFT Band-pass": ("Minimum frequency (Hz)", "Maximum frequency (Hz)", "Cosine transition (%)"),
    "FFT Low-pass": ("Cutoff frequency (Hz)", "Cosine taper (%)"),
    "FFT High-pass": ("Cutoff frequency (Hz)", "Cosine taper (%)"),
    "Butterworth Band-pass": ("Minimum frequency (Hz)", "Maximum frequency (Hz)", "Order (1-12)"),
    "Butterworth Low-pass": ("Cutoff frequency (Hz)", "Order (1-12)"),
    "Butterworth High-pass": ("Cutoff frequency (Hz)", "Order (1-12)"),
    "Notch": ("Center frequency (Hz)", "Notch bandwidth (Hz)", "Transition (%)"),
    "Mean Time": ("Time window (ms)",),
    "Median Time": ("Time window (ms)",),
}
WINDOWS = {"Dewow", "Mean Time", "Median Time"}

def sample_rate(profile):
    if profile.modality not in (Modality.SEISMICS,Modality.GPR,Modality.AIRBORNE):
        raise ValueError("1D time filters require a seismic or radar profile with a calibrated time axis.")
    axis=next((a for a in profile.sample_axes if a.kind==AxisKind.TWO_WAY_TIME),None)
    if axis is None or profile.shape[0]<2:
        raise ValueError("Missing calibrated TWT axis.")
    v=np.asarray(axis.values,dtype=float)
    dt=np.diff(v)*{"s":1,"ms":1e-3,"us":1e-6,"ns":1e-9}[axis.unit]
    if not np.isfinite(dt).all() or dt[0]<=0 or not np.allclose(dt,dt[0],rtol=1e-6,atol=0):
        raise ValueError("A uniformly increasing TWT axis is required.")
    return float(1/dt[0])

def defaults(op,fs,ns):
    nyq=fs/2; dt=1000/fs
    lo=min(100,.1*nyq); hi=min(2500,.625*nyq)
    def whole(value):
        return round(value) if value>=1 and round(value)<nyq else value
    lo,hi=whole(lo),whole(hi)
    bh=whole(min(700,.95*nyq))
    return {
        SPIKE:(min(32, max(2,ns//5))*dt,1.),
        PREDICT:(min(32, max(2,ns//5))*dt,dt,1.),
        "Remove DC":(), "Dewow":(min(10,max(3*dt,.1*ns*dt)),),
        "FFT Band-pass":(whole(min(100,.5*bh)),bh,10),
        "FFT Low-pass":(hi,10),"FFT High-pass":(lo,10),
        "Butterworth Band-pass":(whole(min(100,.5*bh)),bh,4),
        "Butterworth Low-pass":(hi,4),"Butterworth High-pass":(lo,4),
        "Notch":(whole(min(50,nyq*.35)),whole(min(10,nyq*.15)),15),
        "Mean Time":(max(3*dt,1),),"Median Time":(max(3*dt,1),),
    }[op]

def _window(op,p,fs,n):
    win=math.floor(p[0]*fs/1000+.5)
    if not 3<=win<n: raise ValueError("Time window must contain at least 3 samples and be shorter than the trace.")
    if win%2==0:win+=1
    if op=="Dewow" and win>=n:win-=2
    return win

def validate(op,p,fs,n):
    if len(p)!=len(PARAMS[op]) or not all(math.isfinite(x) for x in p):
        raise ValueError("Invalid filter parameters.")
    if op=="Remove DC":return
    if fs is None or not math.isfinite(fs) or fs<=0 or n<3:
        raise ValueError("Filter requires a positive sample rate and at least 3 samples.")
    nyq=fs/2
    if op in (SPIKE,PREDICT):
        size=math.floor(p[0]*fs/1000+.5)
        lag=1 if op==SPIKE else math.floor(p[1]*fs/1000+.5)
        if not 2<=size<=512 or lag<1 or 2*(size+lag-1)>n or not 0.001<=p[-1]<=100:
            raise ValueError("Use 2-512 taps, positive lag, at least twice the filter span and 0.001-100% loading.")
        return
    if op in WINDOWS:
        _window(op,p,fs,n);return
    if op=="Notch":
        c,b,t=p
        if b<=0 or c-b/2<0 or c+b/2>nyq or not 0<=t<=40:raise ValueError("Invalid notch band or taper.")
    elif op.startswith("FFT"):
        lo,hi,t=_fft_params(op,p,nyq)
        if not 0<=lo<hi<=nyq or not 0<=t<=40:raise ValueError("Invalid FFT band or taper (0-40%).")
    else:
        lo,hi,o=_butter_params(op,p,nyq)
        if not 0<=lo<hi<=nyq or not 1<=o<=12 or int(o)!=o or (op!="Butterworth Low-pass" and lo<=0) or (op!="Butterworth High-pass" and hi>=nyq):
            raise ValueError("Invalid Butterworth cutoff or integer order (1-12).")

def _fft_params(op,p,nyq):
    return p if op=="FFT Band-pass" else (0,p[0],p[1]) if op=="FFT Low-pass" else (p[0],nyq,p[1])
def _butter_params(op,p,nyq):
    return p if op=="Butterworth Band-pass" else (0,p[0],p[1]) if op=="Butterworth Low-pass" else (p[0],nyq,p[1])

def spectral_weight(op,p,f,nyq):
    if op.startswith("FFT"):
        lo,hi,t=_fft_params(op,p,nyq); ramp=(hi-lo)*t/100
        w=((f>=lo)&(f<=hi)).astype(float)
        if ramp:
            if lo>0:
                i=(f>=lo)&(f<lo+ramp);w[i]=.5-.5*np.cos(np.pi*(f[i]-lo)/ramp)
            if hi<nyq:
                i=(f>hi-ramp)&(f<=hi);w[i]=.5-.5*np.cos(np.pi*(hi-f[i])/ramp)
    elif op=="Notch":
        c,b,t=p;lo=c-b/2;hi=c+b/2;ramp=b*t/100
        w=((f<lo)|(f>hi)).astype(float)
        if ramp:
            i=(f>=lo)&(f<lo+ramp);w[i]=.5+.5*np.cos(np.pi*(f[i]-lo)/ramp)
            i=(f>hi-ramp)&(f<=hi);w[i]=.5+.5*np.cos(np.pi*(hi-f[i])/ramp)
    else:
        lo,hi,o=_butter_params(op,p,nyq);w=np.ones_like(f)
        with np.errstate(over="ignore",divide="ignore"):
            if op!="Butterworth High-pass":w/=np.sqrt(1+(f/hi)**(2*o))
            if op!="Butterworth Low-pass":
                w[1:]/=np.sqrt(1+(lo/f[1:])**(2*o));w[0]=0
    return w


def _spectral(op,p,fs,a):
    n=a.shape[0]; pad=min(n-1,max(32,math.floor(.05*n+.5)))
    nfft=1<<(n+2*pad-1).bit_length()
    f=np.fft.rfftfreq(nfft,1/fs); nyq=fs/2
    w=spectral_weight(op,p,f,nyq)
    ext=np.pad(a,((pad,pad),(0,0)),mode="reflect")
    return np.fft.irfft(np.fft.rfft(ext,n=nfft,axis=0)*w[:,None],n=nfft,axis=0)[pad:pad+n]

def _deconvolve(op,p,fs,a):
    """Causal prediction error using a regularized autocorrelation system.

    Spiking is the unit-lag special case. Keep leading coefficient 1.
    Each finite span fits its own operator, independent of adjacent traces.
    """
    from scipy.linalg import solve_toeplitz
    from scipy.signal import correlate
    size=math.floor(p[0]*fs/1000+.5)
    lag=1 if op==SPIKE else math.floor(p[1]*fs/1000+.5)
    result=a.copy()
    for j,x in enumerate(a.T):
        scale=np.max(np.abs(x))
        if scale==0:continue
        unit=x/scale
        r=correlate(unit,unit,method="fft")[len(x)-1:len(x)-1+lag+size]
        column=r[:size].copy()
        column[0]*=1+p[-1]/100
        predictor=solve_toeplitz(column,r[lag:lag+size])
        result[lag:,j]-=np.convolve(x,predictor)[:len(x)-lag]
    return result


def _complete(op,p,fs,a):
    if op in (SPIKE,PREDICT):return _deconvolve(op,p,fs,a)
    n=a.shape[0]
    if op=="Remove DC":return a-a.mean(axis=0)
    if op not in WINDOWS:return _spectral(op,p,fs,a)
    win=_window(op,p,fs,n); half=win//2
    if op=="Dewow":
        padded=np.pad(a,((half,half),(0,0)),mode="reflect")
        c=np.vstack([np.zeros((1,a.shape[1])),np.cumsum(padded,axis=0)])
        return a-(c[win:]-c[:-win])/win
    i=np.arange(n);lo=np.maximum(0,i-half);hi=np.minimum(n,i+half+1)
    if op=="Mean Time":
        c=np.vstack([np.zeros((1,a.shape[1])),np.cumsum(a,axis=0)])
        return (c[hi]-c[lo])/(hi-lo)[:,None]
    out=median_filter(a,size=(win,1),mode="nearest")
    for j in list(range(half))+list(range(max(half,n-half),n)):
        out[j]=np.median(a[lo[j]:hi[j]],axis=0)
    return out

def apply(op,p,fs,data):
    a=np.asarray(data,dtype=float)
    if a.ndim!=2:raise ValueError("1D filters need samples x traces.")
    validate(op,p,fs,a.shape[0])
    n,nt=a.shape
    # Bound spectral work area to ~1.5M FFT points, like MATLAB.
    block=max(1,min(48,1500000//max(1,1<<(max(1,3*n)-1).bit_length())))
    out=np.full(a.shape,np.nan,dtype=float)
    for start in range(0,nt,block):
        b=a[:,start:start+block]
        finite=np.isfinite(b);good=finite.all(axis=0)
        if good.any():out[:,start+np.flatnonzero(good)]=_complete(op,p,fs,b[:,good])
        for j in np.flatnonzero(~good):
            edges=np.flatnonzero(np.diff(np.r_[False,finite[:,j],False]))
            for l,h in edges.reshape(-1,2):
                try:validate(op,p,fs,h-l)
                except ValueError:continue
                out[l:h,start+j]=_complete(op,p,fs,b[l:h,j:j+1])[:,0]
    # Match MATLAB's single-precision boundary between filters.
    with np.errstate(over="ignore",invalid="ignore"):
        out=out.astype(np.float32).astype(float)
    out[~np.isfinite(out)]=np.nan
    return out
