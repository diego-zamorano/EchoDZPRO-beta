"""Metric 3D measurements independent of vertical display exaggeration."""
from dataclasses import dataclass
import math
import numpy as np
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class Measurement3D:
    start_m: tuple[float, float, float]
    end_m: tuple[float, float, float]
    horizontal_m: float
    vertical_m: float
    distance_m: float
    vertical_reference: str
    provenance: str


def measure_points(start, end, *, vertical_reference, provenance, vertical_exaggeration=1.,
                   display_coordinates=False, vertical_origin_m=0.):
    """Measure in metres; optionally undo vertical scaling of display coordinates.

    Coordinates must be in one common metric horizontal frame and one common
    documented vertical frame. ``vertical_reference`` may describe an explicit
    relative plane; ``provenance`` must disclose whether elevations are measured,
    modelled, or approximate. The function does not transform datums or establish
    a water level. The vertical component is signed from start to end.
    """
    def explicit(value):
        return isinstance(value,str) and bool(value.strip()) and value.strip().casefold() not in ('unknown','unassigned','none')
    if not explicit(vertical_reference) or not explicit(provenance):
        raise SceneError('Document the common vertical reference and measurement provenance.')
    if isinstance(vertical_exaggeration,bool) or isinstance(vertical_origin_m,bool):
        raise SceneError('Invalid vertical display scale.')
    try:
        ve=float(vertical_exaggeration);origin=float(vertical_origin_m)
        a=np.asarray(start,dtype=np.float64);b=np.asarray(end,dtype=np.float64)
    except (ValueError,TypeError) as exc:
        raise SceneError('Invalid metric measurement coordinates.') from exc
    if a.shape!=(3,) or b.shape!=(3,) or not np.isfinite(a).all() or not np.isfinite(b).all():
        raise SceneError('Measurement endpoints must be finite 3D coordinates.')
    if not math.isfinite(ve) or ve<=0 or not math.isfinite(origin) or type(display_coordinates) is not bool:
        raise SceneError('Invalid vertical display scale.')
    a=a.copy();b=b.copy()
    if display_coordinates:
        a[2]=origin+(a[2]-origin)/ve
        b[2]=origin+(b[2]-origin)/ve
    delta=b-a
    horizontal=float(np.hypot(delta[0],delta[1]));vertical=float(delta[2])
    distance=float(np.hypot(horizontal,vertical))
    if not np.isfinite([horizontal,vertical,distance]).all():
        raise SceneError('Measurement exceeds finite numeric range.')
    return Measurement3D(tuple(map(float,a)),tuple(map(float,b)),horizontal,vertical,distance,
                         vertical_reference.strip(),provenance.strip())
