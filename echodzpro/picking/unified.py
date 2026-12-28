"""Shared vertical-profile picking adapter; sonar and signed-waveform strategies."""
from dataclasses import dataclass
import math
import numpy as np
from scipy.signal import savgol_filter
from scipy.ndimage import median_filter
from echodzpro.domain import Modality, AxisKind
from echodzpro.domain.identity import index
from .catalog import Pick, Provenance, _FACTORS, pick_factor, signed_time_allowed
from . import rsd

_RADAR = (Modality.GPR, Modality.AIRBORNE)
_TIME = (Modality.SEISMICS, *_RADAR)

@dataclass(frozen=True, slots=True)
class SeismicDetection:
    corridor_ms: float = 10.
    contrast: float = .25
    smooth_traces: int = 21
    polarity: str = "Auto"
    def __post_init__(self):
        if not math.isfinite(self.corridor_ms) or self.corridor_ms <= 0 or not math.isfinite(self.contrast) or not 0 <= self.contrast <= 1:
            raise ValueError("Invalid seismic search parameters.")
        if type(self.smooth_traces) is not int or self.smooth_traces not in range(3,102,2) or self.polarity not in ("Reflector","Auto","Positive","Negative","Absolute"):
            raise ValueError("Invalid seismic smoothing or polarity.")

@dataclass(frozen=True, slots=True)
class RadarDetection:
    radius_samples: int = 8
    contrast: float = .25
    smooth_traces: int = 11
    polarity: str = "Auto"

    def __post_init__(self):
        if type(self.radius_samples) is not int or not 1 <= self.radius_samples <= 512:
            raise ValueError("Invalid radar search radius.")
        if self.polarity not in ("Auto", "Positive", "Negative", "Absolute"):
            raise ValueError("Invalid radar polarity.")
        if not 0 <= self.contrast <= 1 or type(self.smooth_traces) is not int or self.smooth_traces not in range(3,102,2):
            raise ValueError("Invalid radar contrast or smoothing.")

    def radius_ns(self, p):
        values = axis(p)
        with np.errstate(over='ignore', invalid='ignore'):
            delta = np.diff(values)
        if not len(delta) or not np.isfinite(values).all() or not np.isfinite(delta).all() or np.any(delta <= 0):
            raise ValueError("Radar tracking requires uniform increasing time.")
        # Subtracting large absolute timestamps can introduce a few ULPs of
        # jitter even when the original grid is uniform. Do not use allclose's
        # much larger default relative tolerance: the tracker reconstructs
        # sub-sample times from a single interval.
        scale = max(float(np.max(np.abs(values))), abs(float(delta[0])))
        tolerance = 8. * (scale - float(np.nextafter(scale, 0.)))
        if np.any(np.abs(delta-delta[0]) > tolerance):
            raise ValueError("Radar tracking requires uniform increasing time.")
        return float(delta[0]) * self.radius_samples


def display_factor(p,g):
    """Canonical pick units per displayed coordinate; reject index fallback."""
    if g is None or g.side or p.modality is Modality.SIDEVU:return None
    label=g.y.label
    if p.modality in _TIME:
        if not label.startswith("TWT ("):return None
    elif not label.startswith(("Acoustic range (","Depth (")):return None
    unit = label.rsplit("(",1)[-1].rstrip(")")
    return pick_factor(p, unit) if unit in _FACTORS else None

def axis(p):
    a=next((a for a in p.sample_axes if a.kind is AxisKind.TWO_WAY_TIME),None)
    if p.modality not in _TIME or a is None:raise ValueError("A calibrated vertical TWT axis is required.")
    return a.values.astype(float)*pick_factor(p, a.unit)

def native_pick(p,j,i):
    if p.modality not in _TIME:return rsd.native_pick(p,j,i)
    j,i=index(j,"Trace position"),index(i,"Sample position")
    d=axis(p)
    if (j>=p.shape[1] or i>=len(d) or not p.valid_mask[i,j] or not np.isfinite(d[i])
            or (d[i]<0 and not signed_time_allowed(p))):
        raise ValueError("Select a valid native sample.")
    return p.key_at(j),Pick.for_profile(p,float(d[i]))

def _anchors(p,anchors,max_traces,max_cells):
    points={}
    for j,i in anchors:
        j,i=index(j,"Trace position"),index(i,"Sample position")
        points[j]=(i,native_pick(p,j,i)[1])
    js=sorted(points)
    if not js:raise ValueError("Choose at least one anchor.")
    n=js[-1]-js[0]+1
    if n>max_traces or n*p.shape[0]>max_cells:raise ValueError("Picking interval too large; choose closer anchors.")
    return js,points

def _supported(d,mask,j,v,*,signed_time=False):
    # Use original adjacent samples, never bridge an invalid axis coordinate.
    if not np.isfinite(v) or (v<0 and not signed_time):return False
    if len(d)>1 and d[0]>d[-1]:d,mask=d[::-1],mask[::-1,:]
    if not np.isfinite(d).all():return False
    k=int(np.searchsorted(d,v))
    if k<len(d) and d[k]==v:return bool(mask[k,j])
    return bool(0<k<len(d) and mask[k-1,j] and mask[k,j])

def manual_segment(p,anchors,*,bottom=False,max_traces=None,max_cells=None,interpolation='Linear'):
    # Manual interpolation inspects only the sampled support per trace. It
    # does not allocate a samples-by-traces search grid like Smart Picking.
    max_traces=p.shape[1] if max_traces is None else max_traces
    max_cells=p.shape[0]*p.shape[1] if max_cells is None else max_cells
    if p.modality not in _TIME:
        return rsd.manual_segment(p,anchors,bottom=bottom,max_traces=max_traces,max_cells=max_cells,interpolation=interpolation)
    js,points=_anchors(p,anchors,max_traces,max_cells)
    if len(js)==1:return ((p.key_at(js[0]),points[js[0]][1]),)
    cols=np.arange(js[0],js[-1]+1);d=axis(p);mask=p.valid_mask
    from .interpolation import guide as interpolate
    guide=interpolate(cols,js,[points[j][1].value for j in js],interpolation)
    return tuple((p.key_at(int(j)),points[j][1] if j in points else
                  Pick.for_profile(p,float(v),Provenance.INTERPOLATED)
                  if _supported(d,mask,j,v,signed_time=signed_time_allowed(p)) else None)
                 for j,v in zip(cols,guide))

def seismic_smart(p,anchors,*,config=SeismicDetection(),max_traces=4000,max_cells=16_000_000,read_columns=None,check=None):
    if p.modality is not Modality.SEISMICS:
        raise ValueError("Seismic tracking requires a seismic profile.")
    return _waveform_smart(p, anchors, config, config.corridor_ms, max_traces, max_cells, read_columns, check=check)


GPR_DETECTION = RadarDetection(radius_samples=96)


def radar_smart(p, anchors, *, config=None, read_columns=None, check=None):
    if p.modality not in _RADAR:
        raise ValueError("Radar tracking requires a radar profile.")
    if config is None:
        config = GPR_DETECTION if p.modality is Modality.GPR else RadarDetection()
    if p.modality is Modality.GPR and config.polarity == "Auto":
        from .radar_reflector import track
        js, points = _anchors(p, anchors, 4000, 16_000_000)
        if len(js) < 2:
            raise ValueError("Choose at least two distinct traces.")
        config.radius_ns(p)
        cols = np.arange(js[0], js[-1] + 1)
        block = p.amplitudes[:, cols[0]:cols[-1] + 1] if read_columns is None else read_columns(cols)
        if block.shape != (p.shape[0], len(cols)):
            raise ValueError("Processing changed the radar sample grid.")
        if any(not np.isfinite(block[points[j][0], j - js[0]]) for j in js):
            raise ValueError("Choose anchors on samples visible in the processed radar profile.")
        mask = p.valid_mask[:, cols[0]:cols[-1] + 1]
        anchors = [(j - js[0], points[j][0]) for j in js]
        positions = track(block, mask, p.record_ids[cols], anchors, config.radius_samples,
                          config.contrast, config.smooth_traces, check)
        d = axis(p)
        native_samples = np.arange(len(d), dtype=float)
        return tuple((p.key_at(int(j)), points[j][1] if j in points else
                      Pick.for_profile(p, float(np.interp(i, native_samples, d)), Provenance.SMART)
                      if np.isfinite(i) else None)
                     for j, i in zip(cols, positions))
    return _waveform_smart(p, anchors, config, config.radius_ns(p), 4000, 16_000_000, read_columns, check=check)


def _waveform_smart(p, anchors, config, radius, max_traces, max_cells, read_columns=None, *, check=None):
    """Anchor-constrained sparse Viterbi on native signed wavelet extrema.

    Contrast is measured relative to the local median and anchor strength.
    No inferred tails, no interpolation across unsupported traces. The path
    minimizes lateral residual changes; candidates are limited to 32 per trace.
    Inspired by smartTrack288, not a bit-identical port of its FFT/onset detector.
    """
    js,points=_anchors(p,anchors,max_traces,max_cells)
    if len(js)<2:raise ValueError("Choose at least two distinct traces.")
    d=axis(p);mask=p.valid_mask
    if len(d)<3 or not np.isfinite(d).all() or not (np.all(np.diff(d)>0) or np.all(np.diff(d)<0)):
        raise ValueError("Smart Picking requires a complete monotonic TWT axis.")
    step=float(np.median(abs(np.diff(d))))
    block = None
    if read_columns is not None:
        block = read_columns(np.arange(js[0],js[-1]+1))
        if block.shape != (p.shape[0], js[-1]-js[0]+1):
            raise ValueError("Processing changed the radar sample grid.")
        if any(not np.isfinite(block[points[j][0], j - js[0]]) for j in js):
            raise ValueError("Choose anchors on samples visible in the processed radar profile.")
    def band(j,center):
        a=(p.amplitudes[:,j] if block is None else block[:,j-js[0]]).astype(float)
        good=mask[:,j]&np.isfinite(a)
        b=good&(abs(d-center)<=radius)
        if b.sum()<3:return a,good,b,0.,0.
        base=float(np.median(a[b]))
        sig=1.4826*float(np.median(abs(a[b]-base)))
        return a,good,b,base,sig
    contrasts=[]
    for j in js:
        i,pick=points[j];a,good,b,base,sig=band(j,pick.value)
        contrasts.append(float(a[i]-base))
    pol=config.polarity
    if pol=="Auto":
        pol="Positive" if all(v>0 for v in contrasts) else "Negative" if all(v<0 for v in contrasts) else "Absolute"
    def signed(a):
        return a if pol=="Positive" else -a if pol=="Negative" else abs(a)
    ref=float(np.median(signed(np.array(contrasts))))
    if ref<=np.finfo(float).tiny:raise ValueError("Anchors contain no matching reflection contrast.")
    cols=np.arange(js[0],js[-1]+1)
    guide=np.interp(cols,js,[points[j][1].value for j in js])
    candidates=[]; scores=[]
    for j,g in zip(cols,guide):
        if check is not None:check()
        if j in points:
            candidates.append(np.array([points[j][0]],dtype=int));scores.append(np.zeros(1));continue
        a,good,b,base,sig=band(j,g)
        v=signed(a-base)
        k=np.flatnonzero(b[1:-1]&good[:-2]&good[2:]&
            (v[1:-1]>=v[:-2])&(v[1:-1]>=v[2:])&
            (v[1:-1]>=max(config.contrast*ref,2*sig,np.finfo(float).tiny)))+1
        score=np.minimum(5.,v[k]/ref)-.8*((d[k]-g)/radius)**2
        if len(k)>32:
            ix=np.argsort(-score,kind="stable")[:32]; k,score=k[ix],score[ix]
        candidates.append(k);scores.append(score)
    raw=np.full(len(cols),np.nan)
    valid=np.array([i for i,k in enumerate(candidates) if len(k)],dtype=int)
    # Gap-separated runs, each containing fixed anchor candidates when present.
    # Transitions penalize changes in deviation from the anchor guide.
    scale=max(step,radius/8)
    breaks = np.diff(valid)>1
    if p.modality in _RADAR:
        breaks |= np.diff(p.record_ids[cols[valid]]) != 1
    runs = np.split(valid, np.flatnonzero(breaks)+1)
    for run in runs:
        if not len(run):continue
        score=scores[run[0]].copy();back=[]
        for prev,cur in zip(run[:-1],run[1:]):
            if check is not None:check()
            delta=(d[candidates[cur]][None,:]-guide[cur])-(d[candidates[prev]][:,None]-guide[prev])
            costs=score[:,None]-1.2*(delta/scale)**2
            b=np.argmax(costs,axis=0);back.append(b)
            score=costs[b,np.arange(len(b))]+scores[cur]
        k=int(np.argmax(score))
        for t in range(len(run)-1,-1,-1):
            i=run[t];raw[i]=d[candidates[i][k]]
            if t:k=int(back[t-1][k])
    out=raw.copy()
    for run in runs:
        win=min(config.smooth_traces,2*((len(run)-1)//2)+1)
        if win<5:continue
        sm=savgol_filter(median_filter(raw[run],size=5,mode="nearest"),win,2)
        for q,i in enumerate(run):
            if check is not None:check()
            j=int(cols[i])
            if j in points:continue
            lo=max(raw[i]-2*step,guide[i]-radius);hi=min(raw[i]+2*step,guide[i]+radius)
            v=float(np.clip(sm[q],lo,hi))
            signed_time = signed_time_allowed(p)
            if _supported(d,mask,j,v,signed_time=signed_time) and (block is None or _supported(
                    d,np.isfinite(block[:,i:i+1]),0,v,signed_time=signed_time)):
                out[i]=v
    return tuple((p.key_at(int(j)),points[j][1] if j in points else
                  Pick.for_profile(p,float(v),Provenance.SMART) if np.isfinite(v) else None)
                 for j,v in zip(cols,out))

def smart_anchors(p,anchors,*,sonar_config=rsd.Detection(),seismic_config=SeismicDetection()):
    if p.modality is Modality.SEISMICS:return seismic_smart(p,anchors,config=seismic_config)
    if p.modality in _RADAR:return radar_smart(p,anchors)
    return rsd.smart_anchors(p,anchors,config=sonar_config)

def apply_updates(catalog,horizon,updates):
    if catalog.profile.modality in _TIME:return catalog.edit(horizon,updates)
    return rsd.apply_updates(catalog,horizon,updates)


def reflector_segment(p,anchors,config,stack=None,*,check=None):
    """Track long intervals in bounded blocks joined at user-provided anchors."""
    if p.modality is not Modality.SEISMICS:
        raise ValueError('Reflector tracking requires a seismic profile.')
    ns=p.shape[0]
    js,points=_anchors(p,anchors,p.shape[1],p.shape[1]*ns)
    if len(js)<2:raise ValueError('Choose at least two distinct traces.')
    limit=min(4000,16_000_000//ns)
    if limit<2:raise ValueError('The samples per trace exceed the Smart Picking memory limit.')
    if any(b-a+1>limit for a,b in zip(js,js[1:])):
        raise ValueError(f'Add an intermediate anchor: adjacent anchors must be within {limit-1} traces.')
    groups=[];start=0
    while start<len(js)-1:
        end=start+1
        while end+1<len(js) and js[end+1]-js[start]+1<=limit:end+=1
        groups.append([(j,points[j][0]) for j in js[start:end+1]])
        start=end
    result=[]
    for group in groups:
        if check is not None:check()
        part=_reflector_block(p,group,config,stack,check=check)
        result.extend(part if not result else part[1:])
    return tuple(result)


def _reflector_block(p,anchors,config,stack=None,*,check=None):
    from .reflector import align_waveform, track
    from echodzpro.spatial import grid
    js,points=_anchors(p,anchors,4000,16_000_000)
    if len(js)<2:raise ValueError("Choose at least two distinct traces.")
    d=axis(p)
    dt=float(d[1]-d[0])
    if dt<=0 or not np.allclose(np.diff(d),dt):
        raise ValueError("Reflector tracking requires uniform increasing time.")
    cols=np.arange(js[0],js[-1]+1)
    ids=np.asarray(js)-js[0]
    times=np.asarray([points[j][1].value for j in js])-d[0]
    if stack is not None and any(layer.visible for layer in stack.layers):
        samples=grid(stack,p,np.arange(len(d)),cols,check=check)
    else:
        samples=p.amplitudes[:,js[0]:js[-1]+1]
    mask=p.valid_mask
    samples=np.where(mask[:,js[0]:js[-1]+1],samples,np.nan)
    values,weak=track(samples,dt,ids,times,config.smooth_traces,config.contrast,check=check)
    values=align_waveform(samples,dt,ids,times,values,weak,config.corridor_ms,config.smooth_traces,check=check)
    updates=[]
    for index,j in enumerate(cols):
        if check is not None:check()
        value=float(values[index]+d[0])
        pick=None
        if j in points:
            pick=points[j][1]
        elif (_supported(d,mask,j,value,signed_time=signed_time_allowed(p)) and _supported(d,np.isfinite(samples[:,index:index+1]),0,value,signed_time=signed_time_allowed(p))
              and np.any(np.nan_to_num(samples[:,index]))):
            pick=Pick.for_profile(p,value,Provenance.INTERPOLATED if weak[index] else Provenance.SMART)
        updates.append((p.key_at(int(j)),pick))
    return tuple(updates)
