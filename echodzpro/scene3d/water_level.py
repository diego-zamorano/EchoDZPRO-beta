"""A user-documented horizontal water-level reference, not a shoreline."""
from dataclasses import dataclass
import math
import numpy as np
from .geometry import SceneError


@dataclass(frozen=True,slots=True)
class WaterLevel:
    elevation_m: float
    datum: str
    provenance: str
    terrain_datum: str|None = None


def water_level(elevation_m,datum,provenance,*,terrain_datum=None):
    def known(value):
        return (isinstance(value,str) and 0<len(value.strip())<=1024 and
                value.strip().casefold() not in ('unknown','unassigned','relative','none','n/a','unknown vertical datum'))
    if isinstance(elevation_m,bool):raise SceneError('Enter a finite water elevation in metres.')
    try:height=float(elevation_m)
    except (ValueError,TypeError,OverflowError) as exc:raise SceneError('Enter a finite water elevation in metres.') from exc
    if not math.isfinite(height) or abs(height)>10_000_000:
        raise SceneError('Enter a finite water elevation within the display range.')
    if not known(datum) or not known(provenance):raise SceneError('Document the vertical datum and the source and time of the water level.')
    if terrain_datum is not None and (not known(terrain_datum) or terrain_datum.strip().casefold()!=datum.strip().casefold()):
        raise SceneError('The water and DEM vertical datums must match; no datum conversion is performed.')
    return WaterLevel(height,datum.strip(),provenance.strip(),None if terrain_datum is None else terrain_datum.strip())


def water_plane(tracks,level,*,padding=.1,minimum_span_m=100.,max_span_m=20_000_000.):
    """Return a small bounded display mesh around navigation, not a water polygon."""
    if not isinstance(level,WaterLevel):raise SceneError('An explicit water-level reference is required.')
    if not (0<=padding<=1 and 0<minimum_span_m<=max_span_m):raise SceneError('Invalid water-plane bounds.')
    lo=np.array([np.inf,np.inf]);hi=-lo;count=0
    for track in tracks:
        points=np.asarray(track,dtype=float)
        if points.ndim!=2 or points.shape[1]!=3 or not np.isfinite(points).all():raise SceneError('Navigation coordinates must be finite.')
        if len(points):lo=np.minimum(lo,points[:,:2].min(axis=0));hi=np.maximum(hi,points[:,:2].max(axis=0));count+=len(points)
    if not count:raise SceneError('Navigation is required to bound the water reference plane.')
    extent=float(np.max(hi-lo))
    if not math.isfinite(extent) or extent>max_span_m:raise SceneError('Water-plane extent exceeds its display budget.')
    margin=max(extent*padding,minimum_span_m/2)
    x0,y0=lo-margin;x1,y1=hi+margin
    if not np.isfinite([x0,x1,y0,y1]).all() or not (x0<x1 and y0<y1):
        raise SceneError('Water-plane bounds cannot be represented safely.')
    vertices=np.array([[x0,y0,level.elevation_m],[x1,y0,level.elevation_m],
                       [x0,y1,level.elevation_m],[x1,y1,level.elevation_m]])
    faces=np.array([[0,1,2],[1,3,2]],dtype=np.int64)
    vertices.setflags(write=False);faces.setflags(write=False)
    return vertices,faces
