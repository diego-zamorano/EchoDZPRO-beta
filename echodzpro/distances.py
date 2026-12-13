"""Calibrated cumulative trace distance; no GUI dependencies."""
import numpy as np
from echodzpro.domain import AxisKind
METRES={"m":1.,"km":1000.,"ft":.3048}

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
    x,y=np.asarray(c.x,dtype=float),np.asarray(c.y,dtype=float)
    if c.x_unit==c.y_unit and c.x_unit in METRES:
        ds=np.hypot(np.diff(x),np.diff(y))*METRES[c.x_unit]
        note="Native planar XY distance"
    elif c.x_unit==c.y_unit=="deg" and (source_crs or c.crs):
        from pyproj import CRS
        try:crs=CRS.from_user_input(source_crs or c.crs)
        except (ValueError,RuntimeError):return None,"Invalid geographic CRS"
        if not crs.is_geographic or np.any(abs(x)>180) or np.any(abs(y)>90):return None,"Invalid geographic coordinates"
        try:_,_,ds=crs.get_geod().inv(x[:-1],y[:-1],x[1:],y[1:])
        except (ValueError,RuntimeError):return None,"Invalid geographic distance"
        note="Geodesic distance on "+crs.to_string()
    else:return None,"No usable horizontal distance reference"
    d=np.r_[0.,np.cumsum(ds)]
    return (d,note) if np.isfinite(d).all() and len(d)==n else (None,"Invalid distances")

