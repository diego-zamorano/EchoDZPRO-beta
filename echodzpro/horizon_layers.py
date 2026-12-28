"""Frozen seismic horizons keyed by original trace, in calibrated TWT ms."""
from dataclasses import dataclass
from functools import cached_property
from types import MappingProxyType
import math
import numpy as np

from .filters1d import sample_rate
def axis(profile):
    from .picking.unified import axis as twt
    return twt(profile)

TOP = "Top Mute"
MUTES = (TOP, "Mute Above", "Mute Below", "Mute Between", "Reflection Band")


@dataclass(frozen=True)
class Frozen:
    source: str
    stream: str
    ns: int
    t0: float
    dt: float
    ids: tuple
    rows: tuple
    taper: float
    width: float
    shape: str = "cosine"
    waiting: bool = False
    fixed_time: float | None = None

    def __post_init__(self):
        if (not isinstance(self.source, str) or not isinstance(self.stream, str)
                or type(self.ns) is not int or self.ns < 2
                or not all(type(v) in (float, int) and math.isfinite(v)
                           for v in (self.t0, self.dt, self.taper, self.width))
                or self.dt <= 0 or min(self.taper, self.width) < 0):
            raise ValueError("Invalid frozen horizon calibration.")
        object.__setattr__(self, "ids", tuple(self.ids))
        object.__setattr__(self, "rows", tuple(tuple(r) for r in self.rows))
        if (len(self.ids) not in (1, 2) or len(set(self.ids)) != len(self.ids)
                or any(type(i) is not int or i < 1 for i in self.ids)):
            raise ValueError("Select distinct reference horizons.")
        last = self.t0 + (self.ns-1)*self.dt
        if max(self.width, self.taper) > (self.ns-1)*self.dt:
            raise ValueError("Taper or width exceeds trace duration.")
        for row in self.rows:
            if (len(row) != len(self.ids)+1 or type(row[0]) is not int
                    or any(v is not None and (type(v) not in (int, float)
                           or not math.isfinite(v) or not self.t0-1e-7 <= v <= last+1e-7)
                           for v in row[1:])):
                raise ValueError("Invalid frozen trace or TWT.")
        if len(self.lookup) != len(self.rows) or not self.rows:
            raise ValueError("Missing or duplicate frozen records.")
        if self.shape not in ("direct","linear","cosine","exponential") or type(self.waiting) is not bool:
            raise ValueError("Invalid transition.")
        if self.shape == "direct" and self.taper != 0:
            raise ValueError("Direct mute cannot have a transition width.")
        if self.fixed_time is not None:
            if (type(self.fixed_time) not in (int,float) or not math.isfinite(self.fixed_time)
                    or not self.t0-1e-7 <= self.fixed_time <= last+1e-7
                    or self.ids != (1,) or self.waiting
                    or any(len(row)!=2 or row[1]!=self.fixed_time for row in self.rows)):
                raise ValueError("Invalid fixed-time mute.")
        if self.waiting and any(v is not None for r in self.rows for v in r[1:]):
            raise ValueError("Pending layer cannot hold picks.")
        if not self.waiting and not any(self.supported(r[1:]) for r in self.rows):
            raise ValueError("No non-crossing picked traces.")

    @staticmethod
    def supported(values):
        return None not in values and values[-1] >= values[0]

    @cached_property
    def lookup(self):
        return MappingProxyType({row[0]:row[1:] for row in self.rows})

    def dump(self):
        data={key:getattr(self,key) for key in self.__dataclass_fields__}
        if self.fixed_time is None:data.pop("fixed_time")
        return data

    @classmethod
    def capture(cls, catalog, ids, taper=0., width=0., *, shape="cosine", allow_empty=False):
        p = catalog.profile
        dt = 1000/sample_rate(p)
        columns = [catalog.project(i)[0] for i in ids]
        rows = tuple((int(record), *(None if np.isnan(c[j]) else float(c[j]) for c in columns))
                     for j,record in enumerate(p.record_ids))
        return cls(p.source.sha256,p.source.stream,p.shape[0],float(axis(p)[0]),dt,
                   tuple(ids),rows,taper,width,shape,
                   allow_empty and not any(cls.supported(r[1:]) for r in rows))

    @classmethod
    def capture_fixed(cls, profile, time_ms, taper=0., *, shape="cosine"):
        """Freeze one calibrated TWT boundary for all source trace IDs."""
        if type(time_ms) not in (int,float) or not math.isfinite(time_ms):
            raise ValueError("Fixed mute time must be finite.")
        dt=1000/sample_rate(profile)
        time_ms=float(time_ms)
        return cls(profile.source.sha256,profile.source.stream,profile.shape[0],
                   float(axis(profile)[0]),dt,(1,),
                   tuple((int(record),time_ms) for record in profile.record_ids),
                   taper,0.,shape,False,time_ms)

    def validate(self, profile):
        if (profile.source.sha256 != self.source or profile.source.stream != self.stream
                or profile.shape[0] != self.ns or not math.isclose(1000/sample_rate(profile), self.dt)
                or not math.isclose(float(axis(profile)[0]), self.t0, abs_tol=1e-9)
                or any(int(i) not in self.lookup for i in profile.record_ids)):
            raise ValueError("Frozen layer does not match source, records or sampling.")

    def apply(self, op, data, records):
        if records is None or len(records) != data.shape[1] or self.ns != len(data):
            raise ValueError("Original record IDs and full traces are required.")
        t = self.t0 + np.arange(self.ns)*self.dt
        def ramp(d):
            if not self.taper:
                return (d >= -1e-10).astype(float)
            return (1-np.cos(np.pi*np.clip(1+d/self.taper,0,1)))/2
        for j, record in enumerate(records):
            values = self.lookup[int(record)]
            if not self.supported(values):
                continue
            d = t-values[0]
            if op in (TOP, "Mute Above"):
                w = np.clip((d+self.taper)/self.taper,0.,1.) if self.taper else (d>=0).astype(float)
                if self.shape=="cosine":w=(1-np.cos(np.pi*w))/2
                if self.shape=="exponential":w=np.expm1(4*w)/np.expm1(4.)
                if op == TOP:
                    data[:,j] = data[:,j].astype(np.float32)*w.astype(np.float32)
                else:
                    data[:,j] *= w
                continue
            if op == "Mute Below":
                if not self.taper:
                    w = (d <= 1e-10).astype(float)
                else:
                    w = np.clip(1-d/self.taper,0.,1.)
                    if self.shape == "cosine":w=(1-np.cos(np.pi*w))/2
                    elif self.shape == "exponential":w=np.expm1(4*w)/np.expm1(4.)
            elif op == "Mute Between":
                w = ramp(d)*ramp(values[1]-t)
            elif op == "Reflection Band":
                w = 1-ramp(self.width-np.abs(d))
            else:
                raise ValueError("Unknown mute.")
            data[:,j] *= w
        return data

    def flatten(self, profile, cols, samples):
        """Preview on a relative time axis. Never interpolate across missing data."""
        self.validate(profile)
        t = self.t0 + np.arange(self.ns)*self.dt
        out = np.full((len(samples),len(cols)), np.nan)
        for j,i in enumerate(cols):
            value = self.lookup[int(profile.record_ids[i])][0]
            if value is not None:
                trace = np.where(profile.valid_mask[:,i], profile.amplitudes[:,i], np.nan)
                out[:,j] = np.interp(value+np.asarray(samples)*self.dt, t, trace,
                                     left=np.nan, right=np.nan)
        return out
