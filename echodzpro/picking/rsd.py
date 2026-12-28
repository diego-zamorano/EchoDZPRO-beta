"""Downward-looking sonar interpretation on native samples.

First persistent positive echo above robust noise and relative peak threshold.
This is a heuristic, not a calibrated bottom classifier. Smart search uses
multiple native anchors, local reflection contrast and a metric corridor. No cross-channel propagation.
"""
from dataclasses import dataclass
import math
import numpy as np
from echodzpro.domain import Modality, AxisKind
from echodzpro.domain.identity import index
from echodzpro.readers.io import CancellationToken, report
from .catalog import Pick, Provenance

@dataclass(frozen=True, slots=True)
class Detection:
    min_depth_m: float = 0.5
    relative: float = 0.30
    noise_sigma: float = 4.
    min_run: int = 3
    corridor_m: float = 0.5
    smart_contrast: float = 0.25
    smooth_traces: int = 21
    def __post_init__(self):
        for v in (self.min_depth_m,self.relative,self.noise_sigma,self.corridor_m,self.smart_contrast):
            if isinstance(v,(bool,np.bool_)) or not math.isfinite(v): raise ValueError("Invalid detection parameters.")
        if not 0<=self.min_depth_m or not 0<self.relative<=1 or self.noise_sigma<0 or self.corridor_m<=0:
            raise ValueError("Invalid detection parameters.")
        if not 0 <= self.smart_contrast <= 1 or type(self.smooth_traces) is not int or self.smooth_traces not in range(3,102,2):
            raise ValueError("Invalid Smart Picking contrast or smoothing window.")
        if type(self.min_run) is not int or not 1<=self.min_run<=128:
            raise ValueError("Minimum run must be 1–128 samples.")

def require(p):
    if p.modality not in (Modality.TRADITIONAL,Modality.CLEARVU):
        raise ValueError("RSD picking is only available for Traditional and ClearVu.")
    if p.ping_depth is None and not any(a.kind==AxisKind.DEPTH for a in p.sample_axes):
        raise ValueError("No metric acoustic geometry.")

def depths(p,j):
    d=p.ping_depth
    if d is not None:
        n=int(d.counts[j])
        if not np.isfinite(d.start[j]): return np.full(n,np.nan)
        return np.linspace(d.start[j],d.end[j],n)
    a=next(a for a in p.sample_axes if a.kind==AxisKind.DEPTH)
    return a.values.astype(float)*{"m":1.,"km":1000.,"ft":.3048}[a.unit]

def native_pick(p,j,i):
    require(p)
    j,i=index(j,"Trace position"),index(i,"Sample position")
    if j>=p.shape[1]: raise ValueError("Trace outside profile.")
    d=depths(p,j)
    if i>=len(d) or not p.valid_mask[i,j] or not np.isfinite(d[i]) or d[i]<0:
        raise ValueError("Select a valid native metric sample.")
    return p.key_at(j),Pick(float(d[i]))


def recorded_bottom_updates(catalog, *, token=None, progress=None):
    """Load supported instrument bottom depths into otherwise empty P1 traces.

    Recorded depths are instrument metadata, not a new bottom detection. Existing
    picks are retained regardless of provenance; missing and unsupported depths
    remain gaps. The caller publishes the updates through the usual undo history.
    """
    from .catalog import PickingCatalog
    if not isinstance(catalog, PickingCatalog):
        raise TypeError("Expected a picking catalog.")
    p = catalog.profile
    require(p)
    bottom = catalog.get(1)
    if bottom.locked:
        raise ValueError("Unlock P1 before loading the recorded bottom.")
    if p.ping_depth is None:
        raise ValueError("This recording has no per-ping bottom metadata.")
    token=token or CancellationToken()
    mask = p.valid_mask
    updates = []
    for j, value in enumerate(p.ping_depth.bottom):
        if j % 128 == 0:report(token, progress, j, p.shape[1])
        key = p.key_at(j)
        if key in bottom.picks or not np.isfinite(value):
            continue
        value = float(value)
        if catalog._supports(j, value, mask):
            updates.append((key, Pick(value, Provenance.IMPORTED)))
    report(token, progress, p.shape[1], p.shape[1])
    return tuple(updates)

def _echo(p,j,cfg,center=None):
    d=depths(p,j)
    a=p.amplitudes[:len(d),j].astype(float)
    good=p.valid_mask[:len(d),j]&np.isfinite(d)&np.isfinite(a)&(d>=cfg.min_depth_m)
    if good.sum()<cfg.min_run: return None
    # Compute baseline on entire valid trace (not only the smart corridor).
    base=float(np.median(a[good]))
    sigma=1.4826*float(np.median(np.abs(a[good]-base)))
    if center is not None: good &= abs(d-center)<=cfg.corridor_m
    if good.sum()<cfg.min_run: return None
    # A single saturated sample must not set the relative threshold for
    # a sustained echo. Use the strongest minimum over contiguous runs.
    eligible=np.where(good,a,-np.inf)
    peak=float(np.max(np.lib.stride_tricks.sliding_window_view(eligible,cfg.min_run).min(axis=1)))
    if peak<=base: return None
    threshold=base+max(cfg.noise_sigma*sigma,cfg.relative*(peak-base))
    hit=good&(a>=threshold)
    # Work in increasing depth regardless of axis direction.
    if len(d)>1 and d[0]>d[-1]:
        hit=hit[::-1]; d=d[::-1]; a=a[::-1]
    runs=np.flatnonzero(np.convolve(hit.astype(np.int32),np.ones(cfg.min_run,dtype=np.int32),mode="valid")==cfg.min_run)
    if not len(runs): return None
    if center is None: k=int(runs[0])
    else:
        # Smart picks select the strongest valid sustained run; ties favor
        # proximity to the anchor line and then the shallower sample.
        # Candidate at peak of each supported run. Bounded by native trace size.
        candidates=runs+np.argmax(np.lib.stride_tricks.sliding_window_view(a,cfg.min_run)[runs],axis=1)
        k=int(min(candidates,key=lambda q:(-a[q],abs(d[q]-center),d[q])))
    return Pick(float(d[k]),Provenance.AUTOMATIC if center is None else Provenance.SMART)

def detect_bottom(p,*,config=Detection(),start=0,stop=None,token=None,progress=None):
    require(p)
    start=index(start,"Start"); stop=p.shape[1] if stop is None else index(stop,"Stop")
    if not start<stop<=p.shape[1]: raise ValueError("Invalid detection interval.")
    token=token or CancellationToken()
    out=[]
    for j in range(start,stop):
        token.check()
        out.append((p.key_at(j),_echo(p,j,config)))
        if (j-start)%64==0: report(token,progress,j-start,stop-start)
    report(token,progress,stop-start,stop-start)
    return tuple(out)

def _anchors(p, anchors, max_traces, max_cells):
    require(p)
    by_trace={}
    for j,i in anchors:
        j,i=index(j,"Trace position"),index(i,"Sample position")
        by_trace[j]=native_pick(p,j,i)[1]
    js=sorted(by_trace)
    if not js: raise ValueError("Choose at least one anchor.")
    if js[-1]-js[0]+1>max_traces or (js[-1]-js[0]+1)*p.shape[0]>max_cells:
        raise ValueError("Picking interval too large; choose closer anchors.")
    return js,by_trace

def _supported(p,j,v,processed=None):
    d=depths(p,j)
    if not len(d) or not np.isfinite(v) or not np.isfinite(d).all() or v<0:
        return False
    mask=p.valid_mask[:len(d),j]
    if processed is not None:
        mask=mask & np.isfinite(processed[:len(d)])
    if len(d)>1 and d[0]>d[-1]: d,mask=d[::-1],mask[::-1]
    k=int(np.searchsorted(d,v))
    # Account for roundoff at native sample positions, not at missing gaps.
    tol=1e-10*max(1.,abs(v))
    for i in (k,k-1):
        if 0<=i<len(d) and abs(d[i]-v)<=tol: return bool(mask[i])
    return bool(0<k<len(d) and mask[k-1] and mask[k])

def manual_segment(p, anchors, *, bottom=False, max_traces=None, max_cells=None, interpolation='Linear'):
    """Linear segments through manual anchors; never extrapolate.
    With two anchors the guide is linear. Invalid sampled support is a gap.
    """
    max_traces=p.shape[1] if max_traces is None else max_traces
    max_cells=p.shape[0]*p.shape[1] if max_cells is None else max_cells
    js,points=_anchors(p,anchors,max_traces,max_cells)
    if len(js)==1:return ((p.key_at(js[0]),points[js[0]]),)
    cols=np.arange(js[0],js[-1]+1)
    positions,knots=cols,js
    if bottom:
        clock=next((a.values for a in p.trace_axes if a.kind=="acquisition_time"),None)
        if clock is not None and np.isfinite(clock[cols]).all() and np.all(np.diff(clock[cols])>0):
            positions,knots=clock[cols],clock[js]
    from .interpolation import guide as interpolate
    guide=interpolate(positions,knots,[points[j].value for j in js],interpolation)
    return tuple((p.key_at(int(j)),points[j] if j in points else
                  Pick(float(v),Provenance.INTERPOLATED) if _supported(p,j,v) else None)
                 for j,v in zip(cols,guide))

def _smart_trace(p,j,center,radius,processed=None):
    d=depths(p,j)
    a=(p.amplitudes[:len(d),j] if processed is None else processed[:len(d)]).astype(float)
    good=p.valid_mask[:len(d),j]&np.isfinite(d)&np.isfinite(a)
    if len(d)>1 and d[0]>d[-1]:d,a,good=d[::-1],a[::-1],good[::-1]
    band=good&(abs(d-center)<=radius)
    if band.sum()<3:return d,a,good,band,np.nan
    return d,a,good,band,float(np.median(a[band]))

def _recorded_guide(p, cols, js, points, manual, radius, check=None):
    """Use locally plausible recorded bottom only for anchors close to it.

    Recorded depths are a guide, not picks. No values are filled through
    missing metadata; unreliable samples fall back to the manual guide.
    """
    if p.ping_depth is None:
        return manual
    recorded=np.asarray(p.ping_depth.bottom,dtype=float)
    anchor_values=recorded[js]
    tolerance=min(.20,.4*radius)
    if not np.isfinite(anchor_values).all() or any(abs(points[j].value-recorded[j])>tolerance for j in js):
        return manual
    values=recorded[cols].copy()
    finite=np.isfinite(values)
    if finite.sum()<max(11,int(.6*len(cols))):
        return manual
    from scipy.ndimage import median_filter
    # Interpolation is used only to estimate the local median. Invalid source
    # values remain invalid and never become guide values.
    filled=np.interp(np.arange(len(cols)),np.flatnonzero(finite),values[finite])
    baseline=median_filter(filled,size=11,mode='nearest')
    plausible=finite & (np.abs(values-baseline)<=max(.12,.3*radius))
    apos=np.asarray(js,dtype=int)-int(cols[0])
    if not plausible[apos].all():return manual
    if check:check()
    correction=np.interp(cols,js,[points[j].value-baseline[pos] for j,pos in zip(js,apos)])
    candidate=baseline+correction
    result=manual.copy()
    for i in np.flatnonzero(plausible):
        if check and i%64==0:check()
        j=int(cols[i])
        if _supported(p,j,float(candidate[i])):
            result[i]=candidate[i]
    return result


def smart_anchors(p, anchors, *, config=Detection(),max_traces=2000,max_cells=4_000_000,check=None,read_columns=None):
    """Native positive-peak tracker based on smartHorizon3102.m.

    Local median contrast relative to manual anchors, distance penalty,
    continuity prior, then bounded robust quadratic smoothing. No gap fill,
    no extrapolation; the proposal itself contains the smoothed coordinates.
    """
    from scipy.ndimage import median_filter
    from scipy.signal import savgol_filter
    anchors=tuple(anchors)
    js,points=_anchors(p,anchors,max_traces,max_cells)
    if len(js)<2:raise ValueError("Choose at least two distinct pings.")
    cols=np.arange(js[0],js[-1]+1)
    block=None
    if read_columns is not None:
        if check:check()
        block=np.asarray(read_columns(cols))
        if block.shape != (p.shape[0],len(cols)):
            raise ValueError("Processing changed the sonar sample grid.")
        effective={int(j):int(i) for j,i in anchors}
        if any(not np.isfinite(block[effective[j],j-js[0]]) for j in js):
            raise ValueError("Choose anchors on samples visible in the processed sonar profile.")
        if check:check()
    def processed(j):
        return None if block is None else block[:,j-js[0]]
    radius=config.corridor_m
    support=[];fallback=[]
    for j in js:
        if check:check()
        center=points[j].value
        d,a,good,band,base=_smart_trace(p,j,center,radius,processed(j))
        if not np.isfinite(base):continue
        k=int(np.argmin(abs(d-center)))
        support.append(max(0.,a[k]-base))
        fallback.append(max(0.,float(np.max(a[band])-base)))
    ref=float(np.median(support)) if support else 0.
    if ref<=np.finfo(float).eps:ref=float(np.median(fallback)) if fallback else 0.
    if ref<=np.finfo(float).eps:raise ValueError("Anchors contain no measurable reflection contrast.")
    manual_guide=np.interp(cols,js,[points[j].value for j in js])
    guide=_recorded_guide(p,cols,js,points,manual_guide,radius,check)
    raw=np.full(len(cols),np.nan); spacing=np.full(len(cols),np.nan)
    last=None
    for i,(j,g) in enumerate(zip(cols,guide)):
        if check and i%32==0:check()
        j=int(j)
        if j in points:
            raw[i]=points[j].value;last=0.;continue
        d,a,good,band,base=_smart_trace(p,j,g,radius,processed(j))
        if len(d)<3 or not np.isfinite(base):last=None;continue
        prom=a-base
        peaks=np.flatnonzero(band[1:-1]&good[:-2]&good[2:]&
                             (a[1:-1]>=a[:-2])&(a[1:-1]>=a[2:])&
                             (prom[1:-1]>0)&(a[1:-1]>0)&
                             (prom[1:-1]>=config.smart_contrast*ref))+1
        if not len(peaks):last=None;continue
        residual=(d[peaks]-g)/radius
        guide_penalty=3.0 if abs(g-manual_guide[i])>1e-8 else .8
        score=np.minimum(5,prom[peaks]/ref)-guide_penalty*residual**2
        if last is not None:score-=.8*(residual-last)**2
        k=int(peaks[np.argmax(score)])
        raw[i]=d[k];last=(d[k]-g)/radius
        spacing[i]=min(d[k]-d[k-1],d[k+1]-d[k])
    # Smooth independently within supported contiguous runs. No smoothing
    # across gaps. Anchors fixed; limit inferred displacement to two native
    # samples and to the search corridor; reject moves into missing support.
    out=raw.copy()
    valid=np.flatnonzero(np.isfinite(raw))
    for run in np.split(valid,np.flatnonzero(np.diff(valid)>1)+1):
        if check:check()
        if len(run)<5:continue
        win=min(config.smooth_traces,2*((len(run)-1)//2)+1)
        if win<5:continue
        smooth=savgol_filter(median_filter(raw[run],size=5,mode="nearest"),win,2,mode="interp")
        for ii in run:
            j=int(cols[ii])
            if j in points:
                # Taper anchor correction near the anchor, but apply the
                # physical displacement bound after all corrections.
                q=np.flatnonzero(abs(run-ii)<=10)
                smooth[q]+=(raw[ii]-smooth[np.flatnonzero(run==ii)[0]])*.5*(1+np.cos(np.pi*abs(run[q]-ii)/11))
        for q,i in enumerate(run):
            if check and q%64==0:check()
            j=int(cols[i])
            if j in points:continue
            delta=min(2*spacing[i],radius)
            v=float(np.clip(smooth[q],max(raw[i]-delta,guide[i]-radius),min(raw[i]+delta,guide[i]+radius)))
            if _supported(p,j,v,processed(j)):out[i]=v
    return tuple((p.key_at(int(j)),points[j] if j in points else
                  Pick(float(v),Provenance.SMART) if np.isfinite(v) else None)
                 for j,v in zip(cols,out))

def smart_segment(p,first,last,*,config=Detection(),max_traces=2000,max_cells=4_000_000,check=None):
    return smart_anchors(p,(first,last),config=config,max_traces=max_traces,max_cells=max_cells,check=check)

def apply_updates(catalog,horizon,updates):
    require(catalog.profile)
    h=catalog.get(horizon)
    return catalog.edit_bottom(updates) if h.protected else catalog.edit(h.id,updates)


def preserve_interpreted_bottom(catalog,updates):
    """Auto reruns may replace auto picks only, never interpreted points."""
    require(catalog.profile)
    existing=catalog.get(1).picks
    return tuple((k,v) for k,v in updates if k not in existing or existing[k].provenance==Provenance.AUTOMATIC)
