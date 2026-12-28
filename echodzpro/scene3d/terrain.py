"""Bounded GeoTIFF elevation meshes in an existing geographic 3D scene.

Vertices correspond to pixel centres; an absent sample removes every adjacent
cell. No interpolation, vertical datum conversion, or modification of the
source is performed. Navigation's z=0 is not necessarily the DEM datum.
"""
from dataclasses import dataclass
from numbers import Integral

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError

from .geometry import SceneError


class EmptyTerrainError(SceneError):
    """The requested elevation tile contains no renderable terrain cells."""


@dataclass(frozen=True, slots=True)
class Terrain:
    vertices: np.ndarray
    faces: np.ndarray
    source: str
    vertical_reference: str
    warnings: tuple
    shape: tuple


def load_terrain(path, scene, *, vertical_unit=None, max_points=500_000,
                 max_work_bytes=256 * 1024**2, check=None):
    """Read band 1 of a local DEM as an immutable triangular mesh.

    The scene must have a known geographic reference, and the raster must have
    a horizontal CRS. ``vertical_unit`` may explicitly be ``'m'`` or ``'ft'``;
    otherwise an unambiguous band unit must be embedded in the GeoTIFF. Raster
    scale and offset are applied before conversion to metres. Height datum is
    reported as unknown: no relationship to the scene's z=0 is implied.

    Budgets reject oversized rasters before reading: resampling is deliberately
    avoided because it could bridge missing data. Renderer allocations are not
    included in the working-memory estimate. ``check`` may raise on cancellation.
    """
    if not isinstance(max_points, Integral) or isinstance(max_points, bool) or max_points < 4:
        raise SceneError('Terrain point budget must be an integer of at least 4.')
    if not isinstance(max_work_bytes, Integral) or isinstance(max_work_bytes, bool) or max_work_bytes < 4096:
        raise SceneError('Invalid terrain working-memory budget.')
    if scene.origin_lon is None or scene.origin_lat is None:
        raise SceneError('A geographic scene CRS is required to position a georeferenced DEM.')
    check = check or (lambda: None)
    check()
    try:
        with rasterio.open(path) as dataset:
            if dataset.count < 1 or not dataset.crs:
                raise SceneError('The DEM requires an elevation band and an assigned horizontal CRS.')
            h, w = dataset.height, dataset.width
            n = h * w
            if h < 2 or w < 2:
                raise SceneError('The DEM needs at least two rows and two columns.')
            if n > max_points or n * 200 > max_work_bytes:
                raise SceneError('The DEM exceeds the terrain point or working-memory budget; use a smaller DEM.')
            unit = vertical_unit if vertical_unit is not None else dataset.units[0]
            unit = str(unit or '').strip().lower()
            factors = {'m': 1.0, 'metre': 1.0, 'meter': 1.0, 'metres': 1.0,
                       'meters': 1.0, 'ft': 0.3048, 'foot': 0.3048, 'feet': 0.3048}
            if unit not in factors:
                raise SceneError('DEM vertical units are unknown; explicitly select metres or feet.')
            scale = float(dataset.scales[0])
            offset = float(dataset.offsets[0])
            if not np.isfinite(scale) or not np.isfinite(offset):
                raise SceneError('Invalid DEM band scale or offset.')
            check()
            values = dataset.read(1, masked=True).astype(np.float64)
            valid = ~np.ma.getmaskarray(values) & np.isfinite(values.data)
            z = (values.data * scale + offset) * factors[unit]
            valid &= np.isfinite(z)
            rows, cols = np.indices((h, w), dtype=np.float64)
            transform = dataset.transform
            x = transform.c + (cols + .5) * transform.a + (rows + .5) * transform.b
            y = transform.f + (cols + .5) * transform.d + (rows + .5) * transform.e
            check()
            transformer = Transformer.from_crs(CRS.from_user_input(dataset.crs),
                                               CRS.from_user_input(scene.local_crs), always_xy=True,
                                               allow_ballpark=False, only_best=True)
            x, y = transformer.transform(x, y, errcheck=False)
            valid &= np.isfinite(x) & np.isfinite(y)
            if not valid.any():
                raise EmptyTerrainError('The DEM contains no valid transformable elevation samples.')
            vertices = np.column_stack((np.asarray(x).ravel(), np.asarray(y).ravel(), z.ravel()))
            # Invalid vertices are retained only as unused placeholders; they can
            # never appear in a face and cannot accidentally be rendered as zero.
            vertices[~valid.ravel()] = np.nan
            cells = valid[:-1, :-1] & valid[1:, :-1] & valid[:-1, 1:] & valid[1:, 1:]
            rr, cc = np.nonzero(cells)
            a = rr * w + cc
            faces = np.empty((len(a) * 2, 3), dtype=np.int64)
            faces[0::2] = np.column_stack((a, a + w, a + 1))
            faces[1::2] = np.column_stack((a + 1, a + w, a + w + 1))
            if not len(faces):
                raise EmptyTerrainError('The DEM has no complete cells after masking NoData.')
            vertices.setflags(write=False)
            faces.setflags(write=False)
            check()
            return Terrain(vertices, faces, str(path), 'Unknown vertical datum; elevations in metres',
                           ('DEM vertical datum is unknown; its relation to navigation z=0 is unverified.',), (h, w))
    except (rasterio.errors.RasterioError, ProjError) as exc:
        raise SceneError(f'Cannot read or project DEM: {exc}') from exc
