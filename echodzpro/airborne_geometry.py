"""Explicit nadir estimates for airborne radar picks, without modifying samples."""
import numpy as np
from dataclasses import dataclass


def surface_relative_time(target_ns, surface_ns):
    """Return two-way time below a picked surface; preserve missing picks."""
    target, surface = np.broadcast_arrays(np.asarray(target_ns,dtype=float),
                                           np.asarray(surface_ns,dtype=float))
    valid = np.isfinite(target) & np.isfinite(surface) & (target >= surface)
    return np.where(valid,target-surface,np.nan)


def nadir_surface_elevation(aircraft_elevation_m, surface_ns, time_zero_ns,
                            air_velocity_m_per_ns):
    """Estimate surface elevation from a declared time zero and vertical datum.

    This assumes a vertical, coincident transmitter/receiver path and a common
    elevation reference. Off-nadir and antenna-separation corrections are not
    represented. Inputs are explicit and no vertical datum is inferred.
    """
    speed = float(air_velocity_m_per_ns)
    if not np.isfinite(speed) or speed <= 0:
        raise ValueError("Air velocity must be finite and positive.")
    aircraft, surface, zero = np.broadcast_arrays(
        np.asarray(aircraft_elevation_m,dtype=float),
        np.asarray(surface_ns,dtype=float),np.asarray(time_zero_ns,dtype=float))
    air_time = surface_relative_time(surface,zero)
    valid = np.isfinite(aircraft) & np.isfinite(air_time)
    return np.where(valid,aircraft-air_time*speed/2,np.nan)


@dataclass(frozen=True)
class AirReference:
    """User-declared reference for the vertical nadir approximation."""
    time_zero_ns: float
    air_velocity_m_per_ns: float
    vertical_reference: str

    def __post_init__(self):
        from numbers import Real
        if isinstance(self.time_zero_ns,bool) or not isinstance(self.time_zero_ns,Real) or not np.isfinite(self.time_zero_ns):
            raise ValueError("Time zero must be finite.")
        if isinstance(self.air_velocity_m_per_ns,bool) or not isinstance(self.air_velocity_m_per_ns,Real) or not np.isfinite(self.air_velocity_m_per_ns) or self.air_velocity_m_per_ns <= 0:
            raise ValueError("Air velocity must be finite and positive.")
        if not isinstance(self.vertical_reference,str) or not self.vertical_reference.strip():
            raise ValueError("An explicit vertical reference is required.")

    def surface_elevation(self, aircraft_elevation_m, surface_ns):
        return nadir_surface_elevation(aircraft_elevation_m,surface_ns,self.time_zero_ns,
                                       self.air_velocity_m_per_ns)

    def dump(self):
        return dict(time_zero_ns=float(self.time_zero_ns),
                    air_velocity_m_per_ns=float(self.air_velocity_m_per_ns),
                    vertical_reference=self.vertical_reference)

    @classmethod
    def load(cls, data):
        if not isinstance(data,dict) or set(data)!={"time_zero_ns","air_velocity_m_per_ns","vertical_reference"}:
            raise ValueError("Invalid airborne reference.")
        return cls(**data)
