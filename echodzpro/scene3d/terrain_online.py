"""Prepare bounded Copernicus surface terrain for a referenced 3D scene."""
import math
import tempfile

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from rasterio.windows import from_bounds

from .copernicus import DEMError, acquire, extract_terrain, VERTICAL_REFERENCE
from .geometry import SceneError
from .terrain import EmptyTerrainError, Terrain, load_terrain


def scene_bounds(scene, *, padding=0.15, minimum_span_m=500.0, radius_km=None):
    """Return a WGS84 bounding box around scene tracks, without guessing CRS."""
    if scene.origin_lon is None or scene.origin_lat is None:
        raise SceneError('A geographic reference is required for online terrain.')
    if (not math.isfinite(padding) or padding < 0 or not math.isfinite(minimum_span_m)
            or minimum_span_m <= 0):
        raise SceneError('Invalid terrain bounds parameters.')
    if not scene.tracks:
        raise SceneError('Valid navigation is required for online terrain.')
    points = np.concatenate([np.asarray(t.points)[:, :2] for t in scene.tracks])
    if not len(points) or not np.isfinite(points).all():
        raise SceneError('Valid navigation is required for online terrain.')
    x0, y0 = np.min(points, axis=0)
    x1, y1 = np.max(points, axis=0)
    if radius_km is not None:
        if isinstance(radius_km,bool) or not math.isfinite(radius_km) or not 0.1<=radius_km<=100:
            raise SceneError('Terrain margin must be between 0.1 and 100 km.')
        margin=float(radius_km)*1000.
    else:
        margin = max(max(x1-x0, y1-y0)*padding, minimum_span_m/2)
    x = np.linspace(x0-margin, x1+margin, 17)
    y = np.linspace(y0-margin, y1+margin, 17)
    xx = np.r_[x, x, np.full(17,x[0]), np.full(17,x[-1])]
    yy = np.r_[np.full(17,y[0]), np.full(17,y[-1]), y, y]
    lon,lat = Transformer.from_crs(CRS.from_user_input(scene.local_crs),4326,
                                    always_xy=True,allow_ballpark=False,only_best=True).transform(xx,yy,errcheck=True)
    if not np.isfinite(lon).all() or not np.isfinite(lat).all() or np.ptp(lon)>180:
        raise SceneError('Online terrain bounds cross the antimeridian or cannot be projected.')
    return (float(np.min(lon)),float(np.min(lat)),float(np.max(lon)),float(np.max(lat)))


def _shape(tile, bounds, limit):
    with rasterio.open(tile.path) as src:
        left=max(bounds[0],src.bounds.left); bottom=max(bounds[1],src.bounds.bottom)
        right=min(bounds[2],src.bounds.right); top=min(bounds[3],src.bounds.top)
        if left>=right or bottom>=top:
            return None
        window=from_bounds(left,bottom,right,top,src.transform)
        width=min(src.width, math.ceil(window.col_off+window.width)-math.floor(window.col_off))
        height=min(src.height, math.ceil(window.row_off+window.height)-math.floor(window.row_off))
        if width<2 or height<2:
            return None
        scale=min(1.,math.sqrt(limit/(width*height)))
        width=max(2,int(width*scale)); height=max(2,int(height*scale))
        while width*height>limit:
            if width>=height: width-=1
            else: height-=1
        return height,width


def prepare_online_terrain(scene, cache_dir, *, token, progress=None, max_points=300_000,
                           fetch=acquire, radius_km=None, resolution_m=30, fallback=True,
                           water_mask_path=None):
    """Acquire and mesh tiles without closing gaps or changing original data.

    Missing tiles remain absent and are listed in warnings. The caller controls
    when to invoke this network operation and owns the persistent cache. Cached
    tiles use EGM2008; no relationship to navigation's relative plane is implied.
    """
    if type(max_points) is not int or not 64 <= max_points <= 400_000:
        raise SceneError('Invalid online terrain point budget.')
    if resolution_m not in (30,90) or type(fallback) is not bool:
        raise SceneError('Choose a supported Copernicus resolution and fallback option.')
    bounds=scene_bounds(scene,radius_km=radius_km)
    token.check()
    if progress:progress(0,100,'Planning Copernicus DEM')
    automatic_water=water_mask_path=='copernicus'
    def transfer(done,total,message):
        if progress:progress(int((60 if automatic_water else 70)*done/max(1,total)),100,message)
    acquired=fetch(bounds,cache_dir,token=token,progress=transfer,
                   resolution_m=resolution_m,fallback=fallback)
    if not acquired.tiles:
        raise DEMError('No Copernicus terrain tiles are available for this area.')
    masks={}
    if automatic_water:
        from .copernicus_water import acquire_water_masks
        masks=acquire_water_masks(acquired.tiles,cache_dir,token=token,
            progress=lambda done,total,msg:progress(60+int(10*done/max(total,1)),100,msg) if progress else None)
    limit=max_points//len(acquired.tiles)
    if limit < 4:
        raise SceneError('Too many terrain tiles for the point budget.')
    meshes=[]
    sources=[]
    resolutions=set()
    empty_tiles=0
    with tempfile.TemporaryDirectory(prefix='echodzpro-dem-') as temporary:
        for tile_index,tile in enumerate(acquired.tiles):
            token.check()
            shape=_shape(tile,bounds,limit)
            if shape is None:
                continue
            extracted=extract_terrain(tile,bounds,temporary,output_shape=shape,token=token)
            try:
                mesh=load_terrain(extracted.path,scene,vertical_unit='m',
                                  max_points=limit,check=token.check)
                if automatic_water:
                    from .terrain_water_mask import remove_water_from_terrain
                    mask=masks[(tile.south,tile.west,tile.resolution_m)]
                    mesh=remove_water_from_terrain(mesh,scene,mask,check=token.check,official=True,allow_empty=True)
                    if not len(mesh.faces):
                        empty_tiles+=1
                        continue
                meshes.append(mesh);sources.append((tile,extracted,mesh))
                resolutions.add(tile.resolution_m)
            except EmptyTerrainError:
                empty_tiles += 1
            if progress:progress(70+int(25*(tile_index+1)/len(acquired.tiles)),100,'Building terrain')
        if not meshes:
            raise DEMError('No complete terrain cells are available for this view.')
        token.check()
        offsets=np.cumsum([0]+[len(m.vertices) for m in meshes[:-1]])
        vertices=np.concatenate([m.vertices for m in meshes])
        faces=np.concatenate([m.faces+offset for m,offset in zip(meshes,offsets)])
        from .terrain_seams import connect_tile_borders
        if automatic_water:
            seam_faces=np.empty((0,3),dtype=np.int64);unjoined=0
        else:
            seam_faces,unjoined=connect_tile_borders(
                [(tile,extract,mesh,int(offset)) for (tile,extract,mesh),offset in zip(sources,offsets)],
                check=token.check)
        if len(seam_faces):faces=np.concatenate((faces,seam_faces))
        vertices.setflags(write=False); faces.setflags(write=False)
        warnings=['Copernicus DSM is a surface model, not bathymetry; EGM2008 is not the navigation reference.']
        if automatic_water:
            warnings.append('Copernicus WBM ocean and lake classes are excluded; rivers are retained. '
                            'Mask classification and resolution limit accuracy; conservative cell bounds may also hide land. '
                            'Tile seams are left empty to avoid crossing water.')
        if len(seam_faces):
            warnings.append('Aligned tile borders use display triangles between valid pixel centres; no new elevations are measured.')
        if acquired.missing:
            warnings.append(f'{len(acquired.missing)} terrain tiles unavailable; gaps remain empty.')
        if empty_tiles:
            warnings.append(f'{empty_tiles} terrain tiles contain no complete cells; gaps remain empty.')
        if unjoined:
            warnings.append(f'{unjoined} adjacent tile boundaries could not be aligned; seams remain empty.')
        source='Copernicus DEM ' + '/'.join(f'GLO-{value}' for value in sorted(resolutions))
        terrain=Terrain(vertices,faces,source,VERTICAL_REFERENCE,tuple(warnings),(0,0))
        if water_mask_path is not None and not automatic_water:
            from .terrain_water_mask import remove_water_from_terrain
            terrain=remove_water_from_terrain(terrain,scene,water_mask_path,check=token.check)
        token.check()
        if progress:progress(100,100,'Terrain ready')
        return terrain
