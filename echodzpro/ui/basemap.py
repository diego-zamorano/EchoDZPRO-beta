"""Bounded Web Mercator tile selection, independent of Qt."""
import math
import numpy as np
from pyproj import Transformer
from echodzpro.georeference import Track
from echodzpro.rsd_crs import effective_rsd_crs

WORLD=math.pi*6378137
MAX_LAT=85.05112878

def projected_track(track,profile,project,*,crs=None):
    """Project explicitly referenced native track for map only; do not alter profile."""
    crs=crs or effective_rsd_crs(profile,project)
    if not crs:return None
    from pyproj import CRS
    source=CRS.from_user_input(crs)
    if not (source.is_geographic or source.is_projected) or len(source.axis_info)!=2:
        return None
    aliases={"m":"metre","meter":"metre","deg":"degree","ft":"foot"}
    norm=lambda u:aliases.get(u.lower(),u.lower())
    if any(norm(u)!=norm(a.unit_name) for u,a in zip((profile.coordinates.x_unit,profile.coordinates.y_unit),source.axis_info)):
        return None
    valid=np.isfinite(track.x)&np.isfinite(track.y)
    if not valid.any():return None
    tx, ty = track.x[valid], track.y[valid]
    if tx.size == 1:
        # pyproj's scalar fast path must not cast a one-element ndarray.
        tx, ty = tx.item(), ty.item()
    lon,lat=Transformer.from_crs(source,4326,always_xy=True,allow_ballpark=False).transform(tx,ty,errcheck=True)
    if not np.isfinite(lon).all() or not np.isfinite(lat).all() or np.any(abs(np.asarray(lat))>MAX_LAT) or np.any(abs(np.asarray(lon))>180):
        return None
    x=np.full(track.x.shape,np.nan);y=x.copy()
    x[valid],y[valid]=Transformer.from_crs(4326,3857,always_xy=True).transform(lon,lat,errcheck=True)
    x.setflags(write=False);y.setflags(write=False)
    return Track(x,y,track.positions,"Web Mercator X (m)","Web Mercator Y (m)","EPSG:3857")

def tile_rect(z,x,y):
    size=2*WORLD/(1<<z)
    return (-WORLD+x*size,WORLD-(y+1)*size,size,size)

def visible_tiles(bounds,width,height,cap=16):
    """Choose an adaptive zoom with at most cap visible tiles; no prefetch."""
    (x0,x1),(y0,y1)=bounds
    if not all(math.isfinite(v) for v in (x0,x1,y0,y1,width,height)) or x1<=x0 or y1<=y0 or width<=0 or height<=0 or cap<1:
        return ()
    if x1<=-WORLD or x0>=WORLD or y1<=-WORLD or y0>=WORLD:return ()
    scale=max((x1-x0)/width,(y1-y0)/height)
    z=max(0,min(19,math.floor(math.log2(2*WORLD/256/scale))))
    for level in range(z,-1,-1):
        n=1<<level;step=2*WORLD/n
        a=max(0,min(n-1,math.floor((x0+WORLD)/step)))
        b=max(0,min(n-1,math.ceil((x1+WORLD)/step)-1))
        c=max(0,min(n-1,math.floor((WORLD-y1)/step)))
        d=max(0,min(n-1,math.ceil((WORLD-y0)/step)-1))
        if (b-a+1)*(d-c+1)<=cap:
            return tuple((level,i,j) for i in range(a,b+1) for j in range(c,d+1))
    return ()

BASEMAP_NAMES={"satellite":"Satellite (Esri World Imagery)","street":"Street map (OpenStreetMap)","none":"Track only"}
BASEMAP_CREDITS={
    "satellite":'<a href="https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9">Esri, Maxar, Earthstar Geographics, and GIS User Community</a>',
    "street":'<a href="https://www.openstreetmap.org/copyright">© OpenStreetMap contributors</a>',
    "none":""}
def tile_url(provider,z,x,y):
    if type(z) is not int or not 0<=z<=19 or any(type(i) is not int or not 0<=i<1<<z for i in (x,y)):
        raise ValueError("Invalid tile")
    if provider=="satellite":
        return f"https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
    if provider=="street":return f"https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    raise ValueError("No tile provider")
