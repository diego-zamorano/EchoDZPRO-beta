"""Per-trace coordinate transforms for airborne two-way times in nanoseconds."""

from dataclasses import dataclass
from types import MappingProxyType

import numpy as np

from echodzpro.domain import TraceKey
from echodzpro.domain.arrays import FrozenArray


def _trace_keys(trace_keys):
    keys = tuple(trace_keys)
    if not keys or any(not isinstance(key, TraceKey) for key in keys):
        raise ValueError("Provide at least one explicit trace key.")
    if len(set(keys)) != len(keys):
        raise ValueError("Trace keys must be unique.")
    return keys


def _times_ns(times):
    if np.ma.isMaskedArray(times):
        raise ValueError("Use NaN for missing times.")
    values = np.asarray(times)
    if values.dtype.kind not in "iuf":
        raise ValueError("Times must be real numbers in nanoseconds.")
    with np.errstate(over="ignore"):
        values = values.astype(np.float64, copy=False)
    if np.isinf(values).any():
        raise ValueError("Times must be finite or NaN.")
    return values


@dataclass(frozen=True, slots=True, eq=False, init=False)
class SurfaceReference:
    """Explicit surface picks in the same instrument coordinates as the data.

    Each key identifies a source, channel and original record. A NaN pick
    leaves that trace without a surface reference.
    """

    trace_keys: tuple[TraceKey, ...]
    _surface: FrozenArray
    _positions: MappingProxyType

    def __init__(self, trace_keys, surface_ns):
        keys = _trace_keys(trace_keys)
        if any(key.source != keys[0].source for key in keys):
            raise ValueError("A surface reference requires a single source stream.")
        values = _times_ns(surface_ns)
        if values.shape != (len(keys),):
            raise ValueError("Provide one explicit surface time per trace.")
        object.__setattr__(self, "trace_keys", keys)
        object.__setattr__(self, "_surface", FrozenArray(values, ndim=1, kinds="f"))
        object.__setattr__(self, "_positions", MappingProxyType({key: i for i, key in enumerate(keys)}))

    @property
    def surface_ns(self):
        return self._surface.values

    def _aligned_times(self, trace_keys, times_ns):
        keys = _trace_keys(trace_keys)
        values = _times_ns(times_ns)
        if values.ndim == 0 or values.shape[-1] != len(keys):
            raise ValueError("The final time dimension must match the trace keys.")
        try:
            positions = [self._positions[key] for key in keys]
        except KeyError as exc:
            raise ValueError("Every requested trace must belong to the surface reference.") from exc
        return values, self.surface_ns[positions]


def instrument_to_surface_time(reference, trace_keys, instrument_ns):
    """Subtract the picked surface time per trace, keeping signed offsets.

    The last axis identifies traces. Times above the surface become negative.
    Missing times or surface picks stay NaN. No sampling grid is changed.
    """
    values, surface = reference._aligned_times(trace_keys, instrument_ns)
    with np.errstate(over="raise"):
        return np.subtract(values, surface)


def surface_to_instrument_time(reference, trace_keys, relative_ns):
    """Add the picked surface time per trace in the instrument coordinates."""
    values, surface = reference._aligned_times(trace_keys, relative_ns)
    with np.errstate(over="raise"):
        return np.add(values, surface)
