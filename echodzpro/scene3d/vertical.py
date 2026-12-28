"""Explicit vertical references for placing relative navigation in 3D."""
from dataclasses import dataclass
import math
import numpy as np

from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class VerticalPlacement:
    points: np.ndarray
    reference: str
    provenance: str


def place_navigation(points, *, elevation_m, navigation_datum, terrain_datum, provenance):
    """Place a relative navigation plane at a documented absolute elevation.

    No CRS or datum transformation is performed. Both datums must be explicitly
    supplied and identical, and the source of the plane height documented. This
    is a display placement, not an assertion of measured per-ping elevation.
    """
    def known(value):
        return isinstance(value, str) and bool(value.strip()) and value.strip().lower() not in {
            'unknown', 'unassigned', 'relative', 'none', 'unknown vertical datum'}
    if not known(navigation_datum) or not known(terrain_datum):
        raise SceneError('Both vertical datums must be explicitly known.')
    if navigation_datum.strip().casefold() != terrain_datum.strip().casefold():
        raise SceneError('Vertical datums differ; an independently validated transformation is required.')
    if not known(provenance):
        raise SceneError('Document the source of the navigation plane elevation.')
    if isinstance(elevation_m, bool):
        raise SceneError('Invalid navigation plane elevation.')
    try:
        elevation = float(elevation_m)
    except (ValueError, TypeError) as exc:
        raise SceneError('Invalid navigation plane elevation.') from exc
    if not math.isfinite(elevation):
        raise SceneError('Invalid navigation plane elevation.')
    array = np.asarray(points, dtype=float)
    if array.ndim != 2 or array.shape[1] != 3 or not np.isfinite(array).all() or np.any(array[:, 2] != 0):
        raise SceneError('Expected finite navigation on the relative zero plane.')
    result = array.copy()
    result[:, 2] = elevation
    result.setflags(write=False)
    return VerticalPlacement(result, terrain_datum.strip(), provenance.strip())
