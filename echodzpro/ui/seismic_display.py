"""Display-only seismic calibration shared by all seismic readers.
Native TWT and trace positions remain the internal geometry.
"""
from dataclasses import dataclass
import numpy as np
from echodzpro.domain import AxisKind, Modality

TIME_MS={"s":1000.,"ms":1.,"us":.001,"ns":.000001}
from echodzpro.distances import cumulative_distance

@dataclass(frozen=True, slots=True)
class SeismicDisplay:
    water_velocity: float=1500.
    sediment_velocity: float=1800.
    bottom_id: int|None=None
    symmetric: bool=True
    percentile: float=99.
    reverse_polarity: bool=False
    distance_labels: bool=False

    def __post_init__(self):
        if not np.isfinite([self.water_velocity,self.sediment_velocity,self.percentile]).all() or not (0<self.water_velocity<=20000 and 0<self.sediment_velocity<=20000 and 50<=self.percentile<=100):
            raise ValueError("Invalid display calibration.")
        if self.bottom_id is not None and (type(self.bottom_id) is not int or self.bottom_id<1):
            raise ValueError("Invalid bottom horizon.")

    def depth(self,twt_ms,bottom_ms=None):
        t=np.asarray(twt_ms,dtype=float)
        if self.bottom_id is None:
            return np.where(t>=0,t*self.water_velocity/2000,np.nan)
        b=np.asarray(np.nan if bottom_ms is None else bottom_ms,dtype=float)
        return np.where((t>=0)&np.isfinite(b)&(b>=0),
            (np.minimum(t,b)*self.water_velocity+np.maximum(0,t-b)*self.sediment_velocity)/2000,np.nan)

def seismic_levels(data,config):
    a=np.asarray(data)
    a=a[np.isfinite(a)]
    if not a.size:return (-1.,1.) if config.symmetric else (0.,1.)
    if config.reverse_polarity:a=-a
    if config.symmetric:
        hi=float(np.percentile(np.abs(a),config.percentile))
        if hi<=0:hi=float(np.max(np.abs(a))) or 1.
        return -hi,hi
    q=(100-config.percentile)/2
    lo,hi=np.percentile(a,[q,100-q])
    if lo==hi:
        from .viewer import levels
        return levels(a)
    return float(lo),float(hi)

def time_factor(g):
    if g is None:return None
    return next((v for k,v in TIME_MS.items() if g.y.label==f"TWT ({k})"),None)

def bottom_values(catalog,config):
    if config.bottom_id is None or catalog is None:return None
    try:return catalog.project(config.bottom_id)[0]
    except (KeyError,ValueError):return None

def cursor_text(p,g,j,i,raw,config,bottom=None,distance=None):
    a=next((a for a in p.sample_axes if a.kind==AxisKind.TWO_WAY_TIME),None)
    out=[f"Trace {j+1}",f"Sample {i+1}"]
    if a is not None:
        t=float(a.values[i])*TIME_MS[a.unit]
        out.append(f"TWT {t:.3f} ms")
        d=float(config.depth(t,None if bottom is None else bottom[j]))
        if np.isfinite(d):out.append(f"Depth est. {d:.2f} m")
    if distance is not None:out.append(f"Distance {distance[j]:.2f} m")
    out.append(f"Raw {raw:.6g}")
    c=p.coordinates
    if c is not None and c.horizontal_valid[j]:
        out.append(f"X {c.x[j]:.7g} / Y {c.y[j]:.7g} {c.x_unit}")
    if c is not None and c.z is not None and np.isfinite(c.z[j]):out.append(f"Z {c.z[j]:.6g} {c.z_unit}")
    clock=next((a for a in p.trace_axes if a.kind==AxisKind.ACQUISITION_TIME),None)
    if clock is not None and np.isfinite(clock.values[j]):out.append(f"Acq. time {clock.values[j]:g} {clock.unit}")
    return " | ".join(out)

def seismic_measure(profile,config,first,second=None,*,bottom=None,distance=None,vertical_fallback=False):
    """Depth or AB in a trace-local velocity model, unfolded along track."""
    from echodzpro.measurements import Measurement
    axis=next((a for a in profile.sample_axes if a.kind==AxisKind.TWO_WAY_TIME),None)
    if axis is None:raise ValueError("No calibrated TWT axis.")
    def depth(pair):
        j,i=pair
        if not (0<=j<profile.shape[1] and 0<=i<profile.shape[0] and profile.valid_mask[i,j]):
            raise ValueError("Invalid native sample.")
        value=float(config.depth(float(axis.values[i])*TIME_MS[axis.unit],None if bottom is None else bottom[j]))
        if not np.isfinite(value):raise ValueError("No depth estimate at the selected trace.")
        return value
    a=depth(first)
    method="Estimated depth below acquisition time origin; velocity model, not elevation"
    if second is None:return Measurement("Estimated depth",a,None,a,method)
    b=depth(second)
    delta=abs(float(axis.values[first[1]])-float(axis.values[second[1]]))*TIME_MS[axis.unit]
    method=("One-layer" if config.bottom_id is None else "Two-layer")+f" | TWT difference {delta:.3f} ms"
    if first[0]==second[0]:dx=0.
    elif distance is not None:dx=abs(float(distance[second[0]]-distance[first[0]]))
    elif vertical_fallback:
        return Measurement("Estimated vertical",abs(a-b),None,abs(a-b),
                           method+" | No horizontal distance reference, AB unavailable")
    else:raise ValueError("AB across traces requires a valid distance reference.")
    dz=abs(a-b)
    return Measurement("Estimated AB",float(np.hypot(dx,dz)),dx,dz,method+f" | Along profile {dx:.2f} m | Vertical {dz:.2f} m")
