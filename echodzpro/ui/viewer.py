"""Qt-independent affine display geometry and bounded viewport sampling.

Display arrays are derived copies, never scientific products. Nonuniform,
missing or decreasing axes fall back to explicit positional indices rather
than inventing an affine calibration.
"""
from dataclasses import dataclass
import math
import numpy as np
from .sidevu import side_of, display_counts
from echodzpro.domain import Profile, Modality, AxisKind

_NAMES = {AxisKind.TWO_WAY_TIME:"TWT", AxisKind.ONE_WAY_TIME:"OWT",
          AxisKind.ACQUISITION_TIME:"Acquisition time", AxisKind.DISTANCE:"Distance",
          AxisKind.DEPTH:"Depth", AxisKind.SLANT_RANGE:"Slant range",
          AxisKind.SAMPLE_INDEX:"Sample index"}

@dataclass(frozen=True, slots=True)
class DisplayAxis:
    count: int
    origin: float
    step: float
    label: str
    note: str = ""

    @property
    def bounds(self):
        return self.origin-self.step/2, self.origin+(self.count-.5)*self.step

    def edges(self, start, stop):
        return self.origin+(start-.5)*self.step, self.origin+(stop-.5)*self.step

    def coordinate(self, position):
        return self.origin + self.step * np.asarray(position)

    def position(self, coordinate):
        return (np.asarray(coordinate) - self.origin) / self.step

    def trace_has_position(self, position):
        return True

    def trace_coordinate(self, position):
        return self.coordinate(position)

    def window(self, bounds):
        low, high = bounds
        if not (math.isfinite(low) and math.isfinite(high) and low < high):
            raise ValueError("Viewport bounds must be finite and increasing.")
        left,right=self.bounds
        if high <= left or low >= right:
            return None
        return (max(0, math.floor((max(low,left)-left)/self.step)),
                min(self.count, math.ceil((min(high,right)-left)/self.step)))

class DistanceAxis:
    """Piecewise-linear mapping between native trace positions and metres."""

    label = "Distance (m)"

    def __init__(self, distance):
        distance = np.asarray(distance, dtype=float)
        self.valid = np.isfinite(distance)
        measured = np.flatnonzero(self.valid)
        anchors = measured[np.r_[True, np.diff(distance[measured]) > 0]]
        if len(anchors) < 2:
            raise ValueError("A nonzero track distance is required.")
        self.count = len(distance)
        self.note = ("Repeated GPS positions are interpolated between distinct fixes. "
                     "After the last distinct fix, the first trace is shown at that position. "
                     "Switch to Trace Number to inspect coincident traces."
                     if len(anchors) != len(measured) else "")
        self.centers = np.interp(np.arange(self.count), anchors, distance[anchors])
        self.last_fix = int(anchors[-1])
        self.step = float(np.min(np.diff(self.centers[:self.last_fix + 1])))
        end_step = self.centers[self.last_fix] - self.centers[self.last_fix - 1]
        self.boundaries = np.r_[self.centers[0] - (self.centers[1] - self.centers[0]) / 2,
                               (self.centers[:self.last_fix] + self.centers[1:self.last_fix + 1]) / 2,
                               self.centers[self.last_fix] + end_step / 2]
        self.bounds = tuple(self.boundaries[[0, -1]])
        self.knots = np.r_[-.5, np.arange(self.count), self.count - .5]
        self.metres = np.r_[self.bounds[0], self.centers, self.bounds[1]]
        self.inverse_metres = np.r_[self.bounds[0], self.centers[:self.last_fix + 1], self.bounds[1]]
        self.inverse_knots = np.r_[-.5, np.arange(self.last_fix + 1), self.last_fix + .5]
        self._missing_counts = (None if self.valid.all() else
                                np.r_[0, np.cumsum(~self.valid[:self.last_fix + 1])])

    def coordinate(self, position):
        return np.interp(position, self.knots, self.metres)

    def position(self, coordinate):
        return np.interp(coordinate, self.inverse_metres, self.inverse_knots)

    def trace_has_position(self, position):
        return position <= self.last_fix and bool(self.valid[position])

    def trace_coordinate(self, position):
        return np.where((np.asarray(position) <= self.last_fix) & self.valid[position],
                        self.coordinate(position), np.nan)

    def window(self, bounds):
        low, high = bounds
        if high <= self.bounds[0] or low >= self.bounds[1]:
            return None
        bounded = self.boundaries
        start = max(0, np.searchsorted(bounded, low, side="right") - 1)
        stop = min(self.last_fix + 1, np.searchsorted(bounded, high, side="left"))
        return start, self.count if stop == self.last_fix + 1 else stop

    def raster(self, bounds, window, max_traces):
        """Choose original trace columns on a bounded, uniform metre grid."""
        x0, x1 = max(bounds[0], self.bounds[0]), min(bounds[1], self.bounds[1])
        pixels = min(max_traces, max(256, 2 * (window[1] - window[0])))
        if pixels > 1:
            base = self.bounds[0]
            span = self.bounds[1] - base
            step = span / max(1., 2. ** np.floor(np.log2(span / ((x1 - x0) / (pixels - 1)))))
            start = math.floor((x0 - base) / step)
            stop = math.ceil((x1 - base) / step)
            x0, x1 = base + start * step, base + stop * step
            centers = base + (np.arange(start, stop) + .5) * step
        else:
            centers = np.array([(x0 + x1) / 2])
        indices = np.clip(np.searchsorted(self.boundaries, centers, side="right") - 1, 0, self.last_fix)
        if self._missing_counts is None:
            return indices, (x0, x1), np.zeros(len(indices), dtype=bool)
        edges = np.linspace(x0, x1, len(centers) + 1)
        starts = np.clip(np.searchsorted(self.boundaries, edges[:-1], side="right") - 1, 0, self.last_fix)
        ends = np.clip(np.searchsorted(self.boundaries, edges[1:], side="left"), 1, self.last_fix + 1)
        # Mark a pixel as unlocated even if only the edge overlaps a missing GPS cell.
        return indices, (x0, x1), self._missing_counts[ends] > self._missing_counts[starts]

def _axis(axes, kinds, count, fallback):
    rejected=[]
    for kind in kinds:
        a=next((a for a in axes if a.kind==kind),None)
        if a is None:
            continue
        v=np.asarray(a.values,dtype=np.float64)
        if count>=2 and np.isfinite(v).all():
            step=float((v[-1]-v[0])/(count-1))
            # Tight tolerance relative to sample interval, not absolute origin.
            with np.errstate(over="ignore",invalid="ignore"):
                residual=(v-v[0])-np.arange(count)*step
            lo=v[0]-step/2
            hi=v[0]+(count-.5)*step
            if (math.isfinite(step) and step>0 and np.all(np.diff(v)>0)
                    and math.isfinite(lo) and math.isfinite(hi) and lo<hi
                    and np.max(np.abs(residual))<=step*1e-6):
                label=_NAMES[kind]+(f" ({a.unit})" if a.unit!="1" else "")
                return DisplayAxis(count,float(v[0]),step,label)
        rejected.append(_NAMES[kind])
    note=("Index fallback: "+", ".join(rejected)+" not uniformly increasing (or singleton)."
          if rejected else "")
    return DisplayAxis(count,0.,1.,fallback,note)

@dataclass(frozen=True, slots=True)
class Geometry:
    x: DisplayAxis
    y: DisplayAxis
    side: bool
    port: bool = False

    @property
    def bounds(self):
        return self.x.bounds,self.y.bounds

    @property
    def notes(self):
        return tuple(a.note for a in (self.x,self.y) if a.note)

def geometry(profile):
    if not isinstance(profile,Profile):
        raise TypeError("Expected Profile.")
    ns,nt=profile.shape
    side=profile.modality is Modality.SIDEVU
    kinds=({Modality.AIRBORNE:(AxisKind.TWO_WAY_TIME,),
            Modality.GPR:(AxisKind.TWO_WAY_TIME,),
            Modality.SEISMICS:(AxisKind.TWO_WAY_TIME,),
            Modality.SIDEVU:(AxisKind.SLANT_RANGE,),
            Modality.TRADITIONAL:(AxisKind.DEPTH,AxisKind.ONE_WAY_TIME,AxisKind.TWO_WAY_TIME),
            Modality.CLEARVU:(AxisKind.DEPTH,AxisKind.ONE_WAY_TIME,AxisKind.TWO_WAY_TIME)}
           [profile.modality])
    sample=_axis(profile.sample_axes,(*kinds,AxisKind.SAMPLE_INDEX),ns,"Sample index")
    ping=profile.ping_depth
    if ping is not None and np.isfinite(ping.start).any():
        lo,hi=float(np.nanmin(ping.start)),float(np.nanmax(ping.end))
        known=np.isfinite(ping.start)
        step=float(np.min((ping.end[known]-ping.start[known])/(ping.counts[known]-1)))
        n=max(2,int(min(1_000_000,np.ceil((hi-lo)/step)+1)))
        sample=DisplayAxis(n,lo,(hi-lo)/(n-1),"Acoustic range (m)",
                           "Per-ping range; nearest native sample display. Missing ranges blank.")
    elif ping is not None:
        sample=DisplayAxis(ns,0.,1.,"Sample index","No valid acoustic range.")
    port=side_of(profile)=="Port"
    if side and ping is not None:
        metric=sample.label=="Acoustic range (m)"
        label="Slant range (m)" if metric else "Sample index"
        sample=DisplayAxis(sample.count,-sample.origin-(sample.count-1)*sample.step if port else sample.origin,sample.step,label,sample.note)
    trace=_axis(profile.trace_axes,(AxisKind.DISTANCE,AxisKind.ACQUISITION_TIME),nt,"Trace position (0-based)")
    return Geometry(sample,trace,True,port) if side else Geometry(trace,sample,False)

@dataclass(frozen=True, slots=True)
class Frame:
    data: np.ndarray
    rect: tuple[float,float,float,float]
    sample_indices: np.ndarray
    trace_indices: np.ndarray
    reduced: bool

def _indices(start,stop,cap):
    n=stop-start
    k=min(n,cap)
    # Representative center of each equal-sized display bin.
    return start+((2*np.arange(k,dtype=np.int64)+1)*n)//(2*k)


def _stable_bins(window, count, cap):
    """Keep display bins fixed in profile coordinates at a given resolution."""
    start, stop = window
    width = stop - start
    if cap == 1:
        return _indices(start, stop, cap), window
    stride = 1
    # A viewport can straddle two partial bins. Account for their alignment
    # independently of its position so horizontal motion keeps the same stride.
    while stride < count and (width + stride - 2) // stride + 1 > cap:
        stride *= 2
    first, last = start // stride, (stop - 1) // stride + 1
    spare = cap - (last - first)
    margin = min(spare // 2, (last - first) // 8)
    first = max(0, first - margin)
    last = min((count + stride - 1) // stride, last + margin)
    starts = np.arange(first, last, dtype=np.int64) * stride
    centers = starts + np.minimum(stride, count - starts) // 2
    # Complete the last display bin to preserve pixel spacing. The view is
    # clipped to the profile bounds and the representative remains in bounds.
    return centers, (first * stride, last * stride)


class TracePreviewCache:
    """Bounded LRU for complete, independently processed display traces."""

    def __init__(self, max_bytes=64*1024**2):
        from collections import OrderedDict
        self.max_bytes=max_bytes
        self.traces=OrderedDict()
        self.clear()

    def clear(self):
        self.traces.clear()
        self.profile=self.stack=self.distance=self.radar_result=None
        self.used=0

    def bind(self, profile, stack):
        if self.profile is not profile or self.stack != stack:
            self.clear()
            self.distance=stack.distance(profile)
            self.profile=profile
            self.stack=stack

    def get(self, column):
        trace=self.traces.get(column)
        if trace is not None:
            self.traces.move_to_end(column)
        return trace

    def remember(self,column,trace):
        if trace.nbytes > self.max_bytes:
            return
        while self.used+trace.nbytes > self.max_bytes:
            _,old=self.traces.popitem(last=False)
            self.used-=old.nbytes
        self.traces[column]=trace.copy()
        self.used+=trace.nbytes


def render_frame(profile,g,viewport=None,*,max_samples=1024,max_traces=2048,processing=None,preview_cache=None,
                 stable_bins=False,check=None):
    if check:check()
    if not all(type(n) is int and 1<=n<=4096 for n in (max_samples,max_traces)):
        raise ValueError("Invalid render pixel budget.")
    sa=g.x if g.side else g.y
    ta=g.y if g.side else g.x
    metric_ping=profile.ping_depth is not None and sa.label==("Slant range (m)" if g.side else "Acoustic range (m)")
    if (metric_ping and ta.count!=profile.shape[1]) or (not metric_ping and (g.x.count,g.y.count)!= (profile.shape if g.side else profile.shape[::-1])):
        raise ValueError("Display geometry does not match profile.")
    x,y=g.bounds if viewport is None else viewport
    wx,wy=g.x.window(x),g.y.window(y)
    if wx is None or wy is None:
        return None
    sw,tw=(wx,wy) if g.side else (wy,wx)
    if isinstance(ta, DistanceAxis):
        si, sample_edges = _stable_bins(sw, sa.count, max_samples)
        ti, (x0, x1), blank = ta.raster(x, tw, max_traces)
        columns, inverse = np.unique(ti, return_inverse=True)
        data = sample_grid(profile, g, si, columns, processing=processing, preview_cache=preview_cache,check=check)
        data = data[:, inverse]
        data[:, blank] = np.nan
        y0, y1 = sa.edges(*sample_edges)
        return Frame(data, (x0, y0, x1 - x0, y1 - y0), si, ti,
                     len(columns) < tw[1] - tw[0] or len(si) < sw[1] - sw[0])
    if stable_bins:
        si, sample_edges = _stable_bins(sw, sa.count, max_samples)
        ti, trace_edges = _stable_bins(tw, ta.count, max_traces)
        wx, wy = (sample_edges, trace_edges) if g.side else (trace_edges, sample_edges)
        reduced = len(si) < sample_edges[1] - sample_edges[0] or len(ti) < trace_edges[1] - trace_edges[0]
    else:
        si,ti=_indices(*sw,max_samples),_indices(*tw,max_traces)
        reduced = len(si)<sw[1]-sw[0] or len(ti)<tw[1]-tw[0]
    data=sample_grid(profile,g,si,ti,processing=processing,preview_cache=preview_cache,check=check)
    x0,x1=g.x.edges(*wx)
    y0,y1=g.y.edges(*wy)
    return Frame(data.T if g.side else data,(x0,y0,x1-x0,y1-y0),si,ti,reduced)

def sample_grid(profile,g,si,ti,processing=None,*,preview_cache=None,check=None):
    """Bounded display samples at explicit grid and trace positions."""
    sa=g.x if g.side else g.y
    metric_ping=profile.ping_depth is not None and sa.label==("Slant range (m)" if g.side else "Acoustic range (m)")
    if not metric_ping and processing is not None:
        native_si=profile.shape[0]-1-si if g.port else si
        if profile.modality in (Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU) and processing.full_trace:
            indices = np.broadcast_to(native_si[:, None], (len(native_si), len(ti)))
            valid = profile.valid_mask[np.ix_(native_si, ti)]
            return sonar_filtered_samples(profile, processing, indices, ti, valid, check=check)
        if profile.modality is Modality.GPR and preview_cache is not None:
            preview_cache.bind(profile,processing)
            if preview_cache.radar_result is not None:
                return preview_cache.radar_result[np.ix_(native_si,ti)]
        if processing.radar_grid:
            from echodzpro.filters1d import sample_rate
            result = None
            if preview_cache is not None:
                preview_cache.bind(profile,processing)
                result = preview_cache.radar_result
            if result is None:
                result = processing.evaluate(profile.amplitudes,profile.valid_mask,
                                             fs=sample_rate(profile),records=profile.record_ids,check=check,profile=profile)
                if preview_cache is not None and result.nbytes<=preview_cache.max_bytes:
                    result.setflags(write=False)
                    preview_cache.radar_result = result
                    preview_cache.used = result.nbytes
            return result[np.ix_(native_si,ti)]
        if processing.spatial_grid:
            from echodzpro.spatial import grid
            return grid(processing,profile,native_si,ti,check=check)
        if processing.full_trace:
            return _filtered_traces(profile,processing,native_si,ti,preview_cache,check=check)
    if metric_ping:
        ping=profile.ping_depth
        depth=sa.origin+si[:,None]*sa.step
        if g.port: depth=-depth
        depth=np.where(si[:,None]==(0 if g.port else sa.count-1),np.nanmax(ping.end),depth)
        depth=np.where(si[:,None]==(sa.count-1 if g.port else 0),np.nanmin(ping.start),depth)
        a,b=ping.start[ti],ping.end[ti]
        with np.errstate(invalid="ignore",divide="ignore"):
            pos=(depth-a)/(b-a)*(ping.counts[ti]-1)
        valid=np.isfinite(pos)&(depth>=a)&(depth<=b)
        native=np.clip(np.floor(np.where(valid,pos,0)+.5).astype(np.int64),0,profile.shape[0]-1)
        valid &= profile.valid_mask[native,ti]
        if processing is not None and processing.layers and processing.full_trace:
            return sonar_filtered_samples(profile, processing, native, ti, valid, check=check)
        raw=display_counts(profile,native,ti)
    else:
        native_si=profile.shape[0]-1-si if g.port else si
        raw=display_counts(profile,native_si[:,None],ti)
        valid=profile.valid_mask[np.ix_(native_si,ti)]
    if processing is not None and processing.layers:
        data=processing.evaluate(raw,valid,check=check)
    else:
        data=raw.astype(np.float64,copy=False)
        data[~valid]=np.nan
    return data


def sonar_filtered_samples(profile, stack, indices, columns, valid, *, check=None):
    """Filter full native pings before mapping them to the displayed range grid."""
    output = np.full(indices.shape, np.nan, dtype=float)
    width = max(1, min(48, 1000000 // profile.shape[0]))
    samples = np.arange(profile.shape[0])[:, None]
    for start in range(0, len(columns), width):
        if check:
            check()
        stop = min(start + width, len(columns))
        selected = columns[start:stop]
        raw = display_counts(profile, samples, selected)
        filtered = stack.evaluate(raw, profile.valid_mask[:, selected],
                                  records=profile.record_ids[selected],profile=profile,check=check)
        output[:, start:stop] = np.take_along_axis(filtered, indices[:, start:stop], axis=0)
    output[~valid] = np.nan
    return output

def _filtered_traces(profile,processing,si,ti,cache,*,check=None):
    from echodzpro.filters1d import sample_rate

    fs=sample_rate(profile)
    if cache is None:
        distance=processing.distance(profile)
    else:
        cache.bind(profile,processing)
        distance=cache.distance
    data=np.empty((len(si),len(ti)),dtype=float)
    missing={}
    for position,column in enumerate(ti):
        trace=None if cache is None else cache.get(column)
        if trace is None:
            missing.setdefault(column,[]).append(position)
        else:
            data[:,position]=trace[si]

    columns=np.asarray(list(missing),dtype=np.intp)
    width=max(1,min(48,1000000//profile.shape[0]))
    for start in range(0,len(columns),width):
        if check:check()
        cols=columns[start:start+width]
        result=processing.evaluate(profile.amplitudes[:,cols],profile.valid_mask[:,cols],
                                   fs=fs,records=profile.record_ids[cols],
                                   distance=None if distance is None else distance[cols],profile=profile,check=check)
        for column,trace in zip(cols,result.T):
            data[:,missing[column]]=trace[si,None]
            if cache is not None:cache.remember(column,trace)
    return data


def levels(data):
    finite=data[np.isfinite(data)]
    if not finite.size:
        return 0.,1.
    lo,hi=float(finite.min()),float(finite.max())
    if lo==hi:
        delta=max(.5,abs(lo)*1e-6)
        with np.errstate(over="ignore"):
            return max(-np.finfo(float).max,lo-delta),min(np.finfo(float).max,hi+delta)
    return lo,hi

def navigate(g,viewport,*,pan=(0.,0.),zoom=(1.,1.),allow_margins=(False,False)):
    """Navigate in screen axes; optional margins retain all data when zoomed out."""
    if len(allow_margins)!=2 or any(type(x) is not bool for x in allow_margins):
        raise ValueError('Expected a boolean margin flag for each screen axis.')
    result=[]
    for axis,old,shift,factor,allow in zip((g.x,g.y),viewport,pan,zoom,allow_margins,strict=True):
        lo,hi=axis.bounds
        a,b=old
        if not all(math.isfinite(v) for v in (a,b,shift,factor)) or a>=b or factor<=0:
            raise ValueError("Invalid navigation parameters.")
        span=hi-lo
        width=min(span*(16 if allow else 1),max(axis.step,(b-a)/factor))
        center=a+(b-a)*(.5+shift)
        if width>span:
            start=max(hi-width,min(lo,center-width/2))
        else:
            start=max(lo,min(hi-width,center-width/2))
        result.append((start,start+width))
    return tuple(result)

def native_value(profile,g,x,y):
    """Return (trace position, native sample index, raw value, bottom m)."""
    if profile is None or g is None or not np.isfinite([x,y]).all(): return None
    if not all(lo<=v<hi for v,(lo,hi) in zip((x,y),g.bounds)): return None
    s,t=(x,y) if g.side else (y,x)
    sa,ta=(g.x,g.y) if g.side else (g.y,g.x)
    j=int(np.floor(ta.position(t)+.5))
    if not 0<=j<profile.shape[1] or not ta.trace_has_position(j): return None
    ping=profile.ping_depth
    if ping is not None and sa.label in ("Acoustic range (m)","Slant range (m)"):
        pos=ping.sample_position(j,-s if g.port else s)
        if pos is None: return None
        i=int(np.floor(pos+.5))
    else:
        i=int(np.floor((s-sa.origin)/sa.step+.5))
        if g.port:i=profile.shape[0]-1-i
    if not 0<=i<profile.shape[0] or not profile.valid_mask[i,j]: return None
    bottom=None if ping is None or not np.isfinite(ping.bottom[j]) else float(ping.bottom[j])
    return j,i,profile.amplitudes[i,j].item(),bottom
