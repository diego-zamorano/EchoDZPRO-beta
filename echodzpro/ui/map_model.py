"""Offline native-coordinate tracks; no inferred datum or cross-CRS overlay."""
import numpy as np
from echodzpro.georeference import native_track

TRACK_TYPES = {
    "RSD": "#00bde3",
    "Seismics": "#ffba08",
    "GPR": "#ed53b1",
    "Airborne radar": "#51d17a",
    "Other": "#9299a4",
}

# Lighter variants keep acquisition types recognizable while the active track
# retains the stronger color shown in the legend.
TRACK_SECONDARY = {
    "RSD": "#a0e9f6",
    "Seismics": "#ffe09a",
    "GPR": "#f6b7de",
    "Airborne radar": "#b4eac5",
    "Other": "#d0d4da",
}

def track_type(profile):
    stream=profile.source.stream
    if stream.startswith("rsd:"):return "RSD"
    if stream.startswith("air:"):return "Airborne radar"
    if stream.startswith("gpr:") or str(profile.modality)=="GPR":return "GPR"
    if str(profile.modality)=="Seismics":return "Seismics"
    return "Other"

def native_txt(profile):
    c = profile.coordinates
    return (profile.source.stream == "bubbles:txt" and c is not None
            and c.x_unit == c.y_unit == "deg" and c.crs is None)


def compatible(a,b):
    if a.coordinates is None or b.coordinates is None: return False
    x,y=a.coordinates,b.coordinates
    if (x.x_unit,x.y_unit,x.crs)!=(y.x_unit,y.y_unit,y.crs): return False
    if x.crs is not None: return True
    if native_txt(a) and native_txt(b):
        return True
    # RSD longitude/latitude share the native Garmin encoding, not a certified datum.
    return ((a.source.stream.startswith("rsd:") and b.source.stream.startswith("rsd:")
             and (x.x_unit,x.y_unit)==("deg","deg")) or a.source.sha256==b.source.sha256)

def tracks(entries,active):
    if active is None: return ()
    return tuple((e.id,t) for e in entries if compatible(active.profile,e.profile)
                 and (t:=native_track(e.profile)) is not None)

def visible_window(g,ranges):
    if g is None: return None
    axis=g.y if g.side else g.x
    return axis.window(ranges[int(g.side)])

def viewport_box(track,window):
    if track is None or window is None: return None
    a,b=window
    x,y=track.x[a:b],track.y[a:b]
    valid=np.isfinite(x)&np.isfinite(y)
    if not valid.any(): return None
    # Padding only for the visible annotation, never geographic measurement.
    result=[]
    for v,full in ((x,track.x),(y,track.y)):
        lo,hi=float(v[valid].min()),float(v[valid].max())
        pad=max(float(np.nanmax(full)-np.nanmin(full))*.007,abs(lo)*1e-10,1e-9)
        result.extend((lo-pad,hi+pad))
    return tuple(result)

def nearest_position(track,x,y):
    if track is None or not np.isfinite([x,y]).all(): return None
    valid=np.isfinite(track.x)&np.isfinite(track.y)
    if not valid.any(): return None
    # Native-coordinate proximity, not a geodesic distance.
    ids=np.flatnonzero(valid)
    return int(track.positions[ids[np.argmin(np.hypot(track.x[valid]-x,track.y[valid]-y))]])

def center_range(g,ranges,position):
    axis=g.y if g.side else g.x
    if not 0<=position<axis.count: raise ValueError("Invalid trace position.")
    i=int(g.side);lo,hi=axis.bounds
    width=min(hi-lo,ranges[i][1]-ranges[i][0])
    start=max(lo,min(hi-width,float(axis.coordinate(position))-width/2))
    out=list(map(tuple,ranges));out[i]=(start,start+width)
    return tuple(out)


def trace_at_cursor(g,x,y,pair=None,profile=None):
    """Trace identity follows the along-track axis, even over blank acoustic samples."""
    if g is None or profile is None or not np.isfinite([x,y]).all():
        return None
    if not all(lo<=v<hi for v,(lo,hi) in zip((x,y),g.bounds)):
        return None
    axis=g.y if g.side else g.x
    value=y if g.side else x
    row=int(np.floor(axis.position(value)+.5))
    if not 0<=row<axis.count or not axis.trace_has_position(row):return None
    if pair is None:return profile,row
    k=int(x>=0)
    # Prefer the actual side under the cursor; unmatched rows still have
    # a real along-track ping on the opposite side.
    if pair.rows[row,k]<0:k=1-k
    j=int(pair.rows[row,k])
    return (pair.profiles[k],j) if j>=0 else None

def track_point(track,position):
    """Return a real GPS pair only, never snap to a different trace."""
    if track is None or position<0:return None
    # Native Track arrays are in positional order; support subsets too.
    if position<len(track.positions) and track.positions[position]==position:
        i=position
    else:
        ids=np.flatnonzero(track.positions==position)
        if len(ids)!=1:return None
        i=int(ids[0])
    x,y=float(track.x[i]),float(track.y[i])
    return (x,y) if np.isfinite([x,y]).all() else None

def union_boxes(boxes):
    boxes=tuple(b for b in boxes if b is not None)
    if not boxes:return None
    return (min(b[0] for b in boxes),max(b[1] for b in boxes),
            min(b[2] for b in boxes),max(b[3] for b in boxes))

def follow_bounds(box,*,factor=2.5,minimum=0.):
    """Symmetric view around the red rectangle, with a margin for context."""
    if box is None:return None
    x0,x1,y0,y1=map(float,box)
    if not np.isfinite([x0,x1,y0,y1,factor,minimum]).all() or x1<x0 or y1<y0 or factor<1 or minimum<0:
        raise ValueError("Invalid map follow bounds.")
    # Minimum is in the coordinate units of the displayed map, not a
    # scientific estimate of ground resolution.
    cx,cy=(x0+x1)/2,(y0+y1)/2
    w=max((x1-x0)*factor,minimum,abs(cx)*1e-12,1e-9)
    h=max((y1-y0)*factor,minimum,abs(cy)*1e-12,1e-9)
    return ((cx-w/2,cx+w/2),(cy-h/2,cy+h/2))


def project_tracks(entries, active, project, cache=None, txt_wgs84=(), *, references=None):
    """One map frame at a time. Explicitly referenced tracks may share
    Web Mercator; unreferenced tracks remain in their own native frame.
    Unknown coordinates must never be interpreted as a known CRS.
    Cache is optional and scoped to the current session's immutable profiles.
    """
    from .basemap import projected_track
    from echodzpro.rsd_crs import effective_rsd_crs
    entries=tuple(entries)
    cache={} if cache is None else cache
    def map_crs(p):
        if references is not None:return references[p]
        native = effective_rsd_crs(p, project)
        if (not native and p.source.stream == "bubbles:txt" and p.source.sha256 in txt_wgs84
                and p.coordinates is not None and p.coordinates.x_unit == p.coordinates.y_unit == "deg"):
            return "EPSG:4326"
        return native
    keys={(e.profile,map_crs(e.profile)) for e in entries}
    for k in tuple(cache):
        if k not in keys:cache.pop(k)
    def get(e):
        p=e.profile
        key=(p,map_crs(p))
        if key not in cache:
            native=native_track(p)
            mapped=None
            if native is not None and key[1] is not None:
                try:mapped=projected_track(native,p,project,crs=key[1])
                except Exception as exc:
                    from pyproj.exceptions import ProjError
                    if not isinstance(exc,(ValueError,RuntimeError,ProjError)):raise
            cache[key]=(native,mapped)
        return cache[key]
    if active is None:return (),False
    # Show the complete native TXT group even with mixed remembered settings.
    # No unconfirmed station is projected or used to fetch tiles.
    if native_txt(active.profile) and map_crs(active.profile) is None:
        group = [e for e in entries if native_txt(e.profile)]
        if any(map_crs(e.profile) is None and get(e)[0] is not None for e in group):
            return tuple((e.id,t) for e in group if (t:=get(e)[0]) is not None),False
    native,mapped=get(active)
    if mapped is not None or native is None:
        result=tuple((e.id,t) for e in entries if (t:=get(e)[1]) is not None)
        if result:return result,True
    result=tuple((e.id,t) for e in entries if compatible(active.profile,e.profile) and map_crs(active.profile)==map_crs(e.profile)
                 and (t:=get(e)[0]) is not None)
    return result,False

def nearest_track(tracks, active_id, x, y, *, units_per_pixel, radius=12.):
    """Screen-space hit test; empty map clicks cannot switch recordings.
    Tie-break toward the active profile, then stable project order.
    """
    sx,sy=map(float,units_per_pixel)
    if not np.isfinite([x,y,sx,sy,radius]).all() or min(sx,sy,radius)<=0:return None
    best=None
    for order,(id,t) in enumerate(tracks):
        valid=np.isfinite(t.x)&np.isfinite(t.y)
        if not valid.any():continue
        ids=np.flatnonzero(valid)
        d=np.hypot((t.x[ids]-x)/sx,(t.y[ids]-y)/sy)
        j=int(np.argmin(d))
        if d[j]>radius:continue
        candidate=(float(d[j]),id!=active_id,order,id,int(t.positions[ids[j]]))
        if best is None or candidate<best:best=candidate
    return None if best is None else best[3:]
