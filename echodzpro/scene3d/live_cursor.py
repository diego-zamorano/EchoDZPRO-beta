"""Exact 2D trace navigation projected into an existing 3D snapshot."""
import numpy as np
from pyproj import Transformer
from .geometry import _source_crs


def cursor_position(profile,index,reference,scene,*,cache=None):
    """Return actual GPS XY on a relative plane, never an acoustic depth.

    The caller must verify that the profile belongs to the frozen snapshot.
    Missing coordinates or unassigned incompatible frames are never snapped.
    """
    if type(index) is not int or not 0<=index<profile.shape[1]:return None
    c=profile.coordinates
    if c is None or not c.horizontal_valid[index]:return None
    try:
        if scene.get('origin_lon') is None:
            origin=scene.get('local_origin_xy')
            if reference is not None or origin is None or c.x_unit!='m' or c.y_unit!='m':return None
            x=float(c.x[index])-origin[0];y=float(c.y[index])-origin[1]
        else:
            crs=_source_crs(profile,reference);target=scene['local_crs']
            key=(crs.to_string(),target)
            transformer=cache.get(key) if cache is not None else None
            if transformer is None:
                transformer=Transformer.from_crs(crs,target,always_xy=True,allow_ballpark=False,only_best=True)
                if cache is not None:cache[key]=transformer
            x,y=transformer.transform(float(c.x[index]),float(c.y[index]),errcheck=True)
        return [float(x),float(y),0.] if np.isfinite([x,y]).all() else None
    except (ValueError,TypeError,RuntimeError,OverflowError,KeyError):return None
