"""Apply an explicitly supplied georeferenced categorical water mask.

Band 1 must use 0=land and positive integer=water, and cover the terrain.
No automatic classification or assumption about bathymetry is made.
"""
from dataclasses import replace
from pathlib import Path
import numpy as np
import rasterio
from rasterio.windows import Window
from pyproj import CRS,Transformer
from .geometry import SceneError


def remove_water_from_terrain(terrain,scene,path,*,check=None,max_pixels=8_000_000,official=False,allow_empty=False):
    check=check or (lambda:None);check()
    vertices=np.asarray(terrain.vertices);faces=np.asarray(terrain.faces)
    if vertices.ndim!=2 or vertices.shape[1]!=3 or faces.ndim!=2 or faces.shape[1]!=3 or not len(faces):
        raise SceneError('The terrain mesh has no valid triangles to mask.')
    if not np.isfinite(vertices[faces]).all():raise SceneError('Terrain faces contain invalid coordinates.')
    try:
        with rasterio.open(Path(path)) as src:
            if not src.crs or src.count<1 or src.dtypes[0] not in ('uint8','uint16','uint32','int8','int16','int32'):
                raise SceneError('Water mask requires an integer georeferenced raster: 0=land; positive=water.')
            transformer=Transformer.from_crs(CRS.from_user_input(scene.local_crs),src.crs,always_xy=True,allow_ballpark=False,only_best=True)
            used=np.unique(faces.ravel());xy=vertices[used,:2]
            x,y=transformer.transform(xy[:,0],xy[:,1],errcheck=False)
            inverse=~src.transform
            cols=inverse.a*np.asarray(x)+inverse.b*np.asarray(y)+inverse.c
            rows=inverse.d*np.asarray(x)+inverse.e*np.asarray(y)+inverse.f
            if not np.isfinite(cols).all() or not np.isfinite(rows).all():raise SceneError('Cannot project terrain into the mask CRS.')
            ci=np.floor(cols).astype(np.int64);ri=np.floor(rows).astype(np.int64)
            if (ci<0).any() or (ri<0).any() or (ci>=src.width).any() or (ri>=src.height).any():
                raise SceneError('The water mask does not cover the full terrain; no terrain was changed.')
            lo_c,hi_c=int(ci.min()),int(ci.max())+1;lo_r,hi_r=int(ri.min()),int(ri.max())+1
            if (hi_c-lo_c)*(hi_r-lo_r)>max_pixels:raise SceneError('Water mask window exceeds the memory budget.')
            check();data=src.read(1,window=Window(lo_c,lo_r,hi_c-lo_c,hi_r-lo_r),masked=True)
            if np.ma.getmaskarray(data).any() or (np.asarray(data.data)<0).any():
                raise SceneError('Water mask has NoData or negative classes in the terrain area; no terrain was changed.')
            raw=np.asarray(data.data)
            if official and (raw>3).any():raise SceneError('Copernicus water mask contains an unknown category; no terrain was changed.')
            water=np.isin(raw,(1,2)) if official else raw>0
            integral=np.zeros((water.shape[0]+1,water.shape[1]+1),dtype=np.int64)
            integral[1:,1:]=water
            np.cumsum(integral,axis=0,out=integral);np.cumsum(integral,axis=1,out=integral)
            by_index=np.full((len(vertices),2),-1,dtype=np.int64);by_index[used]=np.column_stack((ri-lo_r,ci-lo_c))
            corners=by_index[faces];r0=corners[:,:,0].min(1);r1=corners[:,:,0].max(1)+1
            c0=corners[:,:,1].min(1);c1=corners[:,:,1].max(1)+1
            overlap=integral[r1,c1]-integral[r0,c1]-integral[r1,c0]+integral[r0,c0]
            kept=faces[overlap==0].copy();check()
            if not len(kept) and not allow_empty:raise SceneError('Water mask removes all terrain triangles.')
            kept.setflags(write=False)
            label=('Copernicus WBM: 1=ocean, 2=lake; rivers retained' if official else
                   'user-supplied 0=land, positive=water raster')
            warning=('Water excluded using '+label+'; '
                     'conservative projected triangle bounding boxes may also hide nearby land; '
                     'mask resolution and classification govern shoreline accuracy.')
            return replace(terrain,faces=kept,warnings=tuple(terrain.warnings)+(warning,),shape=(0,0))
    except rasterio.errors.RasterioError as exc:
        raise SceneError('Cannot read the georeferenced water mask: '+str(exc)) from exc
