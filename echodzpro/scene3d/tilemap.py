"""Plan a bounded basemap request for an explicitly referenced 3D scene.

Only tile coordinates are returned; acquisition samples and filenames never
form part of a request. This module does not access the network.
"""
from dataclasses import dataclass
import math

import numpy as np
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError

from echodzpro.ui.basemap import MAX_LAT, WORLD, tile_rect, visible_tiles
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class TilePlan:
    keys: tuple
    bounds: tuple
    attribution: str = "Esri, Maxar, Earthstar Geographics, and the GIS User Community"


def plan_tiles(scene, *, width=1024, height=1024, cap=16, padding=0.12):
    """Return Web Mercator tile keys covering the displayed navigation.

    The relative scene must have an assigned geographic origin. Wrapped or
    polar extents are rejected rather than silently requesting the wrong area.
    Missing positions have already been excluded by the navigation builder.
    """
    if scene.origin_lon is None or scene.origin_lat is None:
        raise SceneError("A geographic reference is required for a basemap.")
    if (type(width) is not int or type(height) is not int or not 1 <= width <= 8192
            or not 1 <= height <= 8192 or type(cap) is not int or not 1 <= cap <= 64
            or not math.isfinite(padding) or not 0 <= padding <= 1):
        raise SceneError("Invalid basemap bounds or resource limit.")
    try:
        transformer = Transformer.from_crs(CRS.from_user_input(scene.local_crs), "EPSG:4326",
                                           always_xy=True, allow_ballpark=False, only_best=True)
        xy = np.concatenate([track.points[:, :2] for track in scene.tracks], axis=0)
        sx, sy = xy[:, 0], xy[:, 1]
        if len(xy) == 1:
            sx, sy = sx.item(), sy.item()
        lon, lat = transformer.transform(sx, sy, errcheck=True)
        lon, lat = np.atleast_1d(lon), np.atleast_1d(lat)
        if (not np.isfinite(lon).all() or not np.isfinite(lat).all()
                or np.any(np.abs(lat) > MAX_LAT) or np.ptp(lon) > 180):
            raise SceneError("The scene crosses the Web Mercator limits or the antimeridian.")
        to_map = Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
        sx, sy = (lon.item(), lat.item()) if len(lon) == 1 else (lon, lat)
        x, y = to_map.transform(sx, sy, errcheck=True)
    except (ValueError, TypeError, ProjError) as exc:
        if isinstance(exc, SceneError):
            raise
        raise SceneError(f"Cannot project the 3D basemap: {exc}") from exc
    x0, x1, y0, y1 = float(np.min(x)), float(np.max(x)), float(np.min(y)), float(np.max(y))
    # A narrow line still needs a visible background around it.
    span = max(x1-x0, y1-y0, 100.0)
    margin = max(span*padding, 50.0)
    x0, x1, y0, y1 = x0-margin, x1+margin, y0-margin, y1+margin
    if x0 <= -WORLD or x1 >= WORLD or y0 <= -WORLD or y1 >= WORLD:
        raise SceneError("The scene is too close to the Web Mercator boundary.")
    keys = visible_tiles(((x0, x1), (y0, y1)), width, height, cap=cap)
    if not keys:
        raise SceneError("No basemap tiles cover this scene.")
    rects = [tile_rect(*key) for key in keys]
    bounds = (min(r[0] for r in rects), min(r[1] for r in rects),
              max(r[0]+r[2] for r in rects), max(r[1]+r[3] for r in rects))
    return TilePlan(keys, bounds)
