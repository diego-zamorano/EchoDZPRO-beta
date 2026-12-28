"""Average one-sided power spectrum over fully observed time windows.

Windowed blocks keep memory bounded. Missing samples are never imputed. Values
are relative to the source units; this is not a calibrated acoustic spectrum.
"""
from dataclasses import dataclass
import numpy as np
from .domain import Modality
from .filters1d import sample_rate
from .readers.io import CancellationToken, report

@dataclass(frozen=True)
class Spectrum:
    frequency: np.ndarray
    power: np.ndarray
    unit: str
    windows: int
    rejected: int
    traces: int
    nfft: int


def analyse(profile, stack=None, *, samples=None, traces=None, trace_mask=None, token=None, progress=None):
    """Welch density (native samples, Hann, 50% overlap), no gap filling."""
    if profile.modality not in (Modality.SEISMICS, Modality.GPR, Modality.AIRBORNE):
        raise ValueError('Frequency spectrum requires sampled seismic or radar time traces; RSD stores detected intensity.')
    fs = sample_rate(profile)
    ns, nt = profile.shape
    s0,s1 = (0,ns) if samples is None else samples
    t0,t1 = (0,nt) if traces is None else traces
    if not (0 <= s0 < s1 <= ns and 0 <= t0 < t1 <= nt):
        raise ValueError('Selection lies outside the profile.')
    if trace_mask is None:
        selected = np.ones(t1-t0, dtype=bool)
    else:
        mask = np.asarray(trace_mask)
        if mask.dtype.kind != 'b' or mask.shape != (nt,):
            raise ValueError('Invalid visible trace mask.')
        selected = mask[t0:t1]
    if not np.any(selected):
        raise ValueError('No located traces in the selected area.')
    nfft = min(2048, s1-s0)
    if nfft < 8:
        raise ValueError('At least 8 native samples are required.')
    token = token or CancellationToken()
    stack = stack if stack is not None and any(x.visible for x in stack.layers) else None
    if stack is not None:
        stack.validate_profile(profile)
        from . import migration
        from .processing import Operation
        if any(layer.visible and (layer.operation in migration.PARAMS or layer.operation is Operation.AIRBORNE_MIGRATION) for layer in stack.layers):
            raise ValueError('Spectrum of a live migration is unavailable: export the migrated layer or choose Original.')
        if stack.radar_grid and ns*nt > 8_000_000:
            raise ValueError('Visible radar grid processing exceeds the spectrum memory budget. Select Original or reduce the processed profile.')
        if stack.spatial_grid and ns*(t1-t0) > 2_000_000:
            raise ValueError('Visible spatial processing exceeds the spectrum budget. Select Original or a smaller trace range.')
    from .ui.viewer import geometry, sample_grid, TracePreviewCache
    g = geometry(profile)
    indices = np.arange(s0,s1,dtype=np.intp)
    win = np.hanning(nfft)
    norm = fs*np.sum(win*win)
    power = np.zeros(nfft//2+1)
    used = rejected = 0
    cache = TracePreviewCache(max_bytes=64*1024**2)
    # Spatial recipes may depend on every trace; a single call also preserves
    # their global background context. Other processing is streamed by trace.
    width = t1-t0 if stack is not None and stack.spatial_grid else max(1,min(32,500_000//ns))
    starts = range(0,s1-s0-nfft+1,max(1,nfft//2))
    for first in range(t0,t1,width):
        token.check()
        last=min(t1,first+width)
        cols=np.arange(first,last,dtype=np.intp)
        if stack is None:
            x=np.asarray(profile.amplitudes[s0:s1,first:last],dtype=float).copy()
            x[~profile.valid_mask[s0:s1,first:last]]=np.nan
        else:
            x=sample_grid(profile,g,indices,cols,stack,preview_cache=cache,check=token.check)
        for j in range(x.shape[1]):
            token.check()
            if not selected[first-t0+j]:
                continue
            trace=x[:,j]
            for start in starts:
                seg=trace[start:start+nfft]
                if not np.isfinite(seg).all():
                    rejected+=1
                    continue
                fft=np.fft.rfft((seg-seg.mean())*win)
                part=(fft.real**2+fft.imag**2)/norm
                if nfft%2==0: part[1:-1]*=2
                else: part[1:]*=2
                power+=part
                used+=1
        report(token,progress,last-t0,t1-t0)
    if not used:
        raise ValueError('No complete valid time window in the selection.')
    unit='Hz' if profile.modality is Modality.SEISMICS else 'MHz'
    frequency=np.fft.rfftfreq(nfft,1/fs)
    if unit=='MHz':frequency=frequency/1e6
    return Spectrum(frequency,power/used,unit,used,rejected,int(selected.sum()),nfft)
