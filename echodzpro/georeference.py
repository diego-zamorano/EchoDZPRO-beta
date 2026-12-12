"""Native XY preview. CRS and units are never inferred; missing points break lines."""
from dataclasses import dataclass
import numpy as np
from echodzpro.domain import Profile

@dataclass(frozen=True,slots=True)
class Track:
    x: np.ndarray
    y: np.ndarray
    positions: np.ndarray
    x_label: str
    y_label: str
    reference: str

def native_track(profile):
    if not isinstance(profile,Profile):
        raise TypeError("Expected Profile.")
    c=profile.coordinates
    if c is None:
        return None
    x=np.array(c.x,dtype=float,copy=True);y=np.array(c.y,dtype=float,copy=True)
    valid=c.horizontal_valid
    x[~valid]=np.nan;y[~valid]=np.nan
    if not valid.any():
        return None
    for a in (x,y): a.setflags(write=False)
    pos=np.arange(len(x));pos.setflags(write=False)
    return Track(x,y,pos,f"X ({c.x_unit})",f"Y ({c.y_unit})",
                 c.crs if c.crs is not None else "Native XY — CRS unknown")

def geographic_track(profile):
    """Explicit optional 2D transformation to WGS84, always x=lon/y=lat.

    Require source CRS and matching declared horizontal units. No vertical
    transform or coordinate assignment, no invented geographic fallback.
    """
    from pyproj import CRS, Transformer
    t=native_track(profile)
    if t is None: return None
    c=profile.coordinates
    if c.crs is None: raise ValueError("Source CRS unknown.")
    crs=CRS.from_user_input(c.crs)
    if not (crs.is_geographic or crs.is_projected) or len(crs.axis_info)!=2:
        raise ValueError("Expected a two-dimensional horizontal CRS.")
    # Match unit names explicitly; both horizontal axes must use same units.
    aliases={"m":"metre","meter":"metre","metres":"metre","meters":"metre",
             "deg":"degree","degrees":"degree","°":"degree","ft":"foot"}
    norm=lambda u:aliases.get(u.lower(),u.lower())
    if len({norm(a.unit_name) for a in crs.axis_info})!=1 or any(norm(u)!=norm(crs.axis_info[0].unit_name) for u in (c.x_unit,c.y_unit)):
        raise ValueError("Coordinate units do not match source CRS.")
    v=np.isfinite(t.x)&np.isfinite(t.y)
    x=np.full(t.x.shape,np.nan);y=x.copy()
    if crs.is_geographic and norm(c.x_unit)!="degree":
        raise ValueError("Geographic transformation requires degrees.")
    if crs.is_geographic and (np.any(abs(t.y[v])>90) or np.any(abs(t.x[v])>180)):
        raise ValueError("Geographic coordinates outside longitude/latitude bounds.")
    x[v],y[v]=Transformer.from_crs(crs,"EPSG:4326",always_xy=True,allow_ballpark=False).transform(t.x[v],t.y[v],errcheck=True)
    if not np.isfinite(x[v]).all() or not np.isfinite(y[v]).all():
        raise ValueError("Invalid transformed coordinates.")
    x.setflags(write=False);y.setflags(write=False)
    return Track(x,y,t.positions,"Longitude (deg)","Latitude (deg)","EPSG:4326")
