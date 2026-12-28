"""Bounded satellite imagery on a clearly nonphysical relative plane."""
import numpy as np
from .geometry import SceneError
from .terrain import Terrain
from .tilemap import plan_tiles
from .esri_tiles import fetch_mosaic
from .esri_terrain import sample_mosaic_on_terrain


def prepare_basemap_plane(scene,*,check=None,fetch=fetch_mosaic,grid_size=128,cap=4,include_face_coverage=False):
    """Sample satellite imagery on a fixed relative plane, never a DEM.

    The tiny negative Z is solely a display offset so tracks on Z=0 remain
    visible. No altitude, water level, datum or terrain height is inferred.
    By default, missing tiles reject the image. With face coverage requested,
    affected faces remain neutral instead of being painted as satellite data.
    """
    check=check or (lambda:None);check()
    if scene.origin_lon is None or scene.origin_lat is None:
        raise SceneError('A geographic reference is required for satellite imagery.')
    if type(grid_size) is not int or not 8<=grid_size<=256:
        raise SceneError('Invalid satellite plane resolution.')
    tracks=[np.asarray(track.points,dtype=float) for track in scene.tracks]
    if not tracks or any(p.ndim!=2 or p.shape[1]!=3 or not np.isfinite(p).all() for p in tracks):
        raise SceneError('Satellite plane requires finite navigation.')
    points=np.concatenate(tracks);lo=points[:,:2].min(axis=0);hi=points[:,:2].max(axis=0)
    span=max(float(np.max(hi-lo)),100.);margin=max(span*.08,25.)
    x=np.linspace(lo[0]-margin,hi[0]+margin,grid_size)
    y=np.linspace(lo[1]-margin,hi[1]+margin,grid_size)
    xx,yy=np.meshgrid(x,y);vertices=np.column_stack((xx.ravel(),yy.ravel(),np.full(xx.size,-.01)))
    a=np.arange((grid_size-1)*grid_size).reshape(grid_size-1,grid_size)[:,:-1].ravel()
    faces=np.concatenate((np.column_stack((a,a+1,a+grid_size)),
                          np.column_stack((a+1,a+grid_size+1,a+grid_size))))
    vertices.setflags(write=False);faces.setflags(write=False)
    terrain=Terrain(vertices,faces,'Esri satellite — relative display plane',
        'Relative plane with −0.01 m display offset; not elevation or vertical datum',
        ('Satellite imagery is visual only; the plane is not terrain or bathymetry.',),(grid_size,grid_size))
    plan=plan_tiles(scene,cap=cap);mosaic=fetch(plan,check=check,timeout=2.)
    result=sample_mosaic_on_terrain(mosaic,terrain,scene,check=check,include_face_coverage=include_face_coverage)
    check()
    if include_face_coverage:
        colors,coverage=result
        return terrain,colors,coverage
    return terrain,result
