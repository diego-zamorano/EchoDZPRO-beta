"""Bounded Esri tile retrieval; missing tiles remain transparent."""
from dataclasses import dataclass
from io import BytesIO
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import numpy as np
from PIL import Image, UnidentifiedImageError
from echodzpro.ui.basemap import tile_url, tile_rect
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class TileMosaic:
    rgba: np.ndarray
    bounds: tuple
    missing: tuple
    attribution: str


def fetch_mosaic(plan, *, check=None, opener=None, timeout=10, max_tile_bytes=2*1024**2):
    """Fetch only planned tiles, without sharing track coordinates or samples.

    Missing tiles are transparent; no geographic or image interpolation occurs.
    Network cancellation is checked between reads; a blocked read may take timeout.
    """
    check = check or (lambda: None)
    opener = opener or urlopen
    keys = tuple(plan.keys)
    if not keys or len(keys)>64 or timeout<=0 or not 1<=max_tile_bytes<=8*1024**2:
        raise SceneError('Invalid satellite tile request budget.')
    z=keys[0][0]
    if len(set(keys))!=len(keys) or any(k[0]!=z for k in keys):
        raise SceneError('Invalid satellite tile layout.')
    for k in keys: tile_url('satellite',*k)
    xs=[k[1] for k in keys]; ys=[k[2] for k in keys]
    width=max(xs)-min(xs)+1; height=max(ys)-min(ys)+1
    if width*height>64:
        raise SceneError('Satellite mosaic exceeds its memory budget.')
    atlas=np.zeros((height*256,width*256,4),dtype=np.uint8)
    missing=[]
    for key in keys:
        check()
        req=Request(tile_url('satellite',*key),headers={'User-Agent':'EchoDZPRO/3D'})
        try:
            with opener(req,timeout=timeout) as response:
                data=response.read(max_tile_bytes+1)
            check()
            if len(data)>max_tile_bytes: raise SceneError('Satellite tile exceeds byte budget.')
            with Image.open(BytesIO(data)) as image:
                if image.size != (256,256): raise SceneError('Unexpected satellite tile dimensions.')
                tile=np.asarray(image.convert('RGBA'))
            row=(key[2]-min(ys))*256; col=(key[1]-min(xs))*256
            atlas[row:row+256,col:col+256]=tile
        except (HTTPError, URLError, TimeoutError, OSError, UnidentifiedImageError):
            missing.append(key)
    check()
    atlas.setflags(write=False)
    left,bottom,step,_=tile_rect(z,min(xs),max(ys))
    bounds=(left,bottom,left+width*step,bottom+height*step)
    return TileMosaic(atlas,bounds,tuple(missing),plan.attribution)
