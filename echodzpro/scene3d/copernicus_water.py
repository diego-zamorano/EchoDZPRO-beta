"""Fetch the matching official Copernicus Water Body Mask for each DEM tile.

The public AWS tile's AUXFILES/WBM raster uses 0=non-water, 1=ocean,
2=lake, 3=river. Missing masks are errors, never guessed from elevation.
"""
import os,tempfile,time
from pathlib import Path
from urllib.request import Request,build_opener
from urllib.error import HTTPError
import rasterio
from .copernicus import DEMError, DEMLimits, _SameHostRedirect, _validate, tile_name


def acquire_water_masks(tiles,cache_dir,*,token,progress=None,limits=None,opener=None):
    limits=limits or DEMLimits();cache=Path(cache_dir);cache.mkdir(parents=True,exist_ok=True)
    opener=opener or build_opener(_SameHostRedirect());result={};downloaded=0
    for index,tile in enumerate(tiles):
        token.check();name=tile_name(tile.south,tile.west,tile.resolution_m)
        mask_name=name[:-4]+'_WBM';target=cache/(mask_name+'.tif')
        def validate(path):
            _validate(path,tile.south,tile.west,limits.max_tile_bytes)
            with rasterio.open(path) as src:
                if src.dtypes[0]!='uint8':raise DEMError('Copernicus water mask must be uint8 categorical data.')
        if target.exists():validate(target)
        else:
            url=f'https://copernicus-dem-{tile.resolution_m}m.s3.amazonaws.com/{name}/AUXFILES/{mask_name}.tif'
            temp=None
            try:
                try:response=opener.open(Request(url,headers={'User-Agent':'EchoDZPRO DEM viewer','Accept':'image/tiff'}),timeout=limits.timeout_seconds)
                except HTTPError as exc:raise DEMError(f'Copernicus water mask unavailable (HTTP {exc.code}); terrain was not changed.') from exc
                deadline=time.monotonic()+limits.max_transfer_seconds
                with response, tempfile.NamedTemporaryFile(prefix='.copernicus-wbm-',suffix='.part',dir=cache,delete=False) as stream:
                    temp=Path(stream.name);size=0
                    length=response.headers.get('Content-Length')
                    if length is not None:
                        try:length=int(length)
                        except ValueError as exc:raise DEMError('Invalid water mask content length.') from exc
                        if length<0 or length>limits.max_tile_bytes or downloaded+length>limits.max_total_bytes:raise DEMError('Water mask exceeds byte budget.')
                    while True:
                        token.check()
                        if time.monotonic()>=deadline:raise DEMError('Water mask download timed out.')
                        chunk=getattr(response,'read1',response.read)(256*1024)
                        if time.monotonic()>=deadline:raise DEMError('Water mask download timed out.')
                        if not chunk:break
                        size+=len(chunk)
                        if size>limits.max_tile_bytes or downloaded+size>limits.max_total_bytes:raise DEMError('Water mask exceeds byte budget.')
                        stream.write(chunk)
                    if length is not None and size!=length:raise DEMError('Incomplete water mask download.')
                token.check();validate(temp)
                try:os.link(temp,target)
                except FileExistsError:validate(target)
                downloaded+=size
            finally:
                if temp is not None:temp.unlink(missing_ok=True)
        result[(tile.south,tile.west,tile.resolution_m)]=target
        if progress:progress(index+1,len(tiles),'Copernicus water mask')
        token.check()
    return result
