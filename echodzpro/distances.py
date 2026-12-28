"""Calibrated cumulative trace distance; no GUI dependencies."""
import numpy as np
from echodzpro.domain import AxisKind
METRES={"m":1.,"km":1000.,"ft":.3048}


def geodesic_inverse(geod, x1, y1, x2, y2):
    """Keep the vector contract for a single coordinate pair without scalar coercion warnings."""
    arrays = tuple(np.asarray(a, dtype=float) for a in (x1, y1, x2, y2))
    if all(a.shape == (1,) for a in arrays):
        return tuple(np.asarray([v]) for v in geod.inv(*(float(a[0]) for a in arrays)))
    return geod.inv(*arrays)

def cumulative_distance(profile,source_crs=None):
    """Return distances only when the complete ordered track is known.
    No interpolation across missing GPS. Native projected distances are planar.
    """
    n=profile.shape[1]
    for a in profile.trace_axes:
        if a.kind==AxisKind.DISTANCE:
            d=np.asarray(a.values,dtype=float)*METRES[a.unit]
            if np.isfinite(d).all() and np.all(np.diff(d)>=0):
                return d-d[0],"Native distance axis"
    c=profile.coordinates
    if c is None or not c.horizontal_valid.all():return None,"Incomplete or missing coordinates"
    return _coordinates_distance(c, np.arange(n), source_crs)


def display_distance_with_gaps(profile, source_crs=None):
    """Estimate only the display separation of fixes bounding missing GPS."""
    c = profile.coordinates
    if c is None:
        return None, "Missing navigation"
    observed = np.flatnonzero(c.horizontal_valid)
    if len(observed) < 2 or observed[0] != 0 or observed[-1] != profile.shape[1] - 1:
        return None, "A GPS gap at either end has no measured extent."
    distance, note = _coordinates_distance(c, observed, source_crs)
    if distance is None:
        return None, note
    if np.any((np.diff(observed) > 1) & (np.diff(distance) <= 0)):
        return None, "A GPS gap between coincident fixes has no measured extent."
    result = np.full(profile.shape[1], np.nan)
    result[observed] = distance
    return result, ("Blank GPS gaps use the direct separation between bounding fixes as a lower "
                    "bound. Path length through gaps is unknown. " + note)


def _coordinates_distance(c, selected, source_crs):
    x,y=np.asarray(c.x,dtype=float)[selected],np.asarray(c.y,dtype=float)[selected]
    if c.x_unit==c.y_unit and c.x_unit in METRES:
        ds=np.hypot(np.diff(x),np.diff(y))*METRES[c.x_unit]
        note="Native planar XY distance"
    elif c.x_unit==c.y_unit=="deg" and (source_crs or c.crs):
        from pyproj import CRS
        try:crs=CRS.from_user_input(source_crs or c.crs)
        except (ValueError,RuntimeError):return None,"Invalid geographic CRS"
        if not crs.is_geographic or np.any(abs(x)>180) or np.any(abs(y)>90):return None,"Invalid geographic coordinates"
        try:_,_,ds=geodesic_inverse(crs.get_geod(),x[:-1],y[:-1],x[1:],y[1:])
        except (ValueError,RuntimeError):return None,"Invalid geographic distance"
        note="Geodesic distance on "+crs.to_string()
    else:return None,"No usable horizontal distance reference"
    d=np.r_[0.,np.cumsum(ds)]
    return (d,note) if np.isfinite(d).all() and len(d)==len(selected) else (None,"Invalid distances")

