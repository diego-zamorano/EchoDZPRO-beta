"""Display-only GPR references. All native sample positions remain in ns."""
from dataclasses import dataclass
from math import isfinite
import numpy as np

ICE_VELOCITY_M_NS = .168


@dataclass(frozen=True)
class RadarDisplay:
    zero_ns: float | None = None
    velocity: float | None = ICE_VELOCITY_M_NS
    offset_m: float = 0.
    distance: bool = True

    def __post_init__(self):
        for v in (self.zero_ns,self.velocity,self.offset_m):
            if v is not None and (type(v) not in (int,float) or not isfinite(v)):
                raise ValueError("Use finite numeric values.")
        if self.offset_m is None or not 0 <= self.offset_m <= 1e6:
            raise ValueError("Enter a nonnegative antenna separation in metres.")
        if self.velocity is not None:
            if not 0 < self.velocity <= .3:
                raise ValueError("Velocity must be positive and at most 0.3 m/ns.")
        if self.offset_m and (self.velocity is None or self.zero_ns is None):
            raise ValueError("Confirm time zero and velocity before setting antenna separation.")

    def corrected(self,instrument_ns):
        if self.zero_ns is None:
            raise ValueError("Time zero is unknown.")
        return np.asarray(instrument_ns,dtype=float)-self.zero_ns

    def depth(self,instrument_ns):
        if self.velocity is None:
            raise ValueError("Radar velocity is unknown.")
        path = self.corrected(instrument_ns)*self.velocity
        # Flat reflector, homogeneous medium, symmetric ray about midpoint.
        m = np.where(path >= self.offset_m,path,np.nan)
        return .5*np.sqrt(m-self.offset_m)*np.sqrt(m+self.offset_m)

    def equivalent_distance(self, time_ns):
        """Convert two-way time relative to its displayed origin."""
        if self.velocity is None:
            raise ValueError("Radar velocity is unknown.")
        time = np.asarray(time_ns, dtype=float)
        return np.where(time >= 0, time * (self.velocity / 2), np.nan)

    def cursor(self,t):
        fields = [f"Instrument {t:g} ns"]
        if self.zero_ns is not None:
            fields.append(f"TWT {self.corrected(t):g} ns")
        if self.velocity is not None and self.zero_ns is not None:
            z = self.depth(t)
            fields.append(f"Depth est. {z:.3f} m" if np.isfinite(z) else "Depth unavailable")
        return " | ".join(fields)
