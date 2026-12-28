"""Bounded, opt-in retrieval of public Copernicus DEM tiles.

Only the integer-degree geographic tile identifiers are sent to AWS. Heights
are metres relative to the EGM2008 geoid; they are not ellipsoidal heights or
bathymetry. Downloaded files are a cache, never acquisition data.
"""
from dataclasses import dataclass
import math
import os
from pathlib import Path
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from echodzpro.readers.io import CancellationToken


VERTICAL_REFERENCE = "EGM2008 geoid (metres)"


class DEMError(RuntimeError):
    """Acquisition failed or the requested data are invalid."""


@dataclass(frozen=True, slots=True)
class DEMLimits:
    max_tiles: int = 16
    max_tile_bytes: int = 128 * 1024**2
    max_total_bytes: int = 512 * 1024**2
    timeout_seconds: float = 20.0
    max_transfer_seconds: float = 120.0

    def __post_init__(self):
        if (not isinstance(self.max_tiles, int) or isinstance(self.max_tiles, bool)
                or not 1 <= self.max_tiles <= 256):
            raise ValueError("max_tiles must be between 1 and 256")
        for value in (self.max_tile_bytes, self.max_total_bytes):
            if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 2**30:
                raise ValueError("Byte budgets must be between 1 and 1 GiB")
        if not math.isfinite(self.timeout_seconds) or not 0 < self.timeout_seconds <= 120:
            raise ValueError("Timeout must be between 0 and 120 seconds")
        if not math.isfinite(self.max_transfer_seconds) or not 0 < self.max_transfer_seconds <= 600:
            raise ValueError("Transfer deadline must be between 0 and 600 seconds")


@dataclass(frozen=True, slots=True)
class DEMTile:
    south: int
    west: int
    resolution_m: int
    path: Path
    url: str
    from_cache: bool
    vertical_reference: str = VERTICAL_REFERENCE


@dataclass(frozen=True, slots=True)
class DEMAcquisition:
    tiles: tuple[DEMTile, ...]
    missing: tuple[tuple[int, int], ...]
    vertical_reference: str = VERTICAL_REFERENCE


def tiles_for_bounds(bounds, max_tiles=16):
    """Return (south, west) integer cells for (west, south, east, north).

    West > east means a bounding box crossing the antimeridian. The upper
    bounds are exclusive so an edge exactly on an integer is not overfetched.
    """
    try:
        west, south, east, north = map(float, bounds)
    except (TypeError, ValueError) as exc:
        raise ValueError("Bounds must contain west, south, east, north") from exc
    if (not all(map(math.isfinite, (west, south, east, north)))
            or not (-180 <= west <= 180 and -180 <= east <= 180)
            or not (-90 <= south < north <= 90) or west == east):
        raise ValueError("Invalid geographic bounds")
    if not isinstance(max_tiles, int) or isinstance(max_tiles, bool) or max_tiles < 1:
        raise ValueError("Invalid tile limit")
    ranges = [(west, east)] if west < east else [(west, 180), (-180, east)]
    latitudes = range(math.floor(south), math.ceil(north))
    out = []
    for left, right in ranges:
        if left >= right:
            continue
        longitudes = range(math.floor(left), math.ceil(right))
        if len(out) + len(latitudes) * len(longitudes) > max_tiles:
            raise DEMError("Requested coverage exceeds tile limit")
        out.extend((lat, lon) for lat in latitudes for lon in longitudes)
    if not out:
        raise ValueError("Bounds have zero width")
    return tuple(out)


def tile_name(south, west, resolution_m):
    if (type(south) is not int or type(west) is not int
            or not -90 <= south <= 89 or not -180 <= west <= 179
            or resolution_m not in (30, 90)):
        raise ValueError("Invalid Copernicus tile")
    lat = f"{'N' if south >= 0 else 'S'}{abs(south):02d}"
    lon = f"{'E' if west >= 0 else 'W'}{abs(west):03d}"
    return f"Copernicus_DSM_COG_{10 if resolution_m == 30 else 30:02d}_{lat}_00_{lon}_00_DEM"


def tile_url(south, west, resolution_m):
    name = tile_name(south, west, resolution_m)
    return f"https://copernicus-dem-{resolution_m}m.s3.amazonaws.com/{name}/{name}.tif"


class _SameHostRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if new.scheme != "https" or new.netloc.lower() != old.netloc.lower():
            raise DEMError("DEM server redirect left the original HTTPS host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _validate(path, south, west, max_bytes):
    import rasterio
    from rasterio.windows import Window
    if not path.is_file() or not 0 < path.stat().st_size <= max_bytes:
        raise DEMError("Invalid or oversized DEM cache file")
    try:
        with rasterio.open(path) as src:
            if (src.driver != "GTiff" or src.count != 1 or not src.width or not src.height
                    or not src.crs or src.crs.to_epsg() != 4326):
                raise DEMError("DEM tile must be a single-band WGS84 GeoTIFF")
            # Copernicus raster pixels are registered at centres, resulting in
            # half-pixel offsets around the nominal one-degree cell bounds.
            b = src.bounds
            if (abs(b.left - west) > 0.02 or abs(b.right - (west + 1)) > 0.02
                    or abs(b.bottom - south) > 0.02 or abs(b.top - (south + 1)) > 0.02):
                raise DEMError("DEM bounds do not match requested tile")
            src.read(1, window=Window(0, 0, min(8, src.width), min(8, src.height)))
    except DEMError:
        raise
    except Exception as exc:
        raise DEMError("Unreadable DEM tile") from exc


def acquire(bounds, cache_dir, *, resolution_m=30, fallback=True, limits=None,
            token=None, progress=None, opener=None):
    """Download validated tiles; 404/410 may fall back from GLO-30 to 90.

    ``progress(done, total, message)`` is optional. Cancellation is checked
    between reads; the transfer deadline is checked between reads and a blocked
    socket may take up to timeout_seconds to return.
    Missing cells are reported explicitly. Existing cache files are never
    replaced. Successful tiles can remain cached after a later failure.
    """
    if resolution_m not in (30, 90):
        raise ValueError("Resolution must be 30 or 90 metres")
    limits = limits or DEMLimits()
    token = token or CancellationToken()
    cells = tiles_for_bounds(bounds, limits.max_tiles)
    token.check()
    cache = Path(cache_dir)
    cache.mkdir(parents=True, exist_ok=True)
    opener = opener or build_opener(_SameHostRedirect())
    tiles, missing = [], []
    downloaded = 0
    for cell_no, (south, west) in enumerate(cells):
        token.check()
        candidates = (30, 90) if resolution_m == 30 and fallback else (resolution_m,)
        found = None
        for res in candidates:
            name = tile_name(south, west, res)
            url = tile_url(south, west, res)
            target = cache / (name + ".tif")
            if target.exists():
                _validate(target, south, west, limits.max_tile_bytes)
                found = DEMTile(south, west, res, target, url, True)
                break
            tmp = None
            try:
                deadline = time.monotonic() + limits.max_transfer_seconds
                request = Request(url, headers={"User-Agent": "EchoDZPRO DEM viewer", "Accept": "image/tiff"})
                try:
                    response = opener.open(request, timeout=limits.timeout_seconds)
                except HTTPError as exc:
                    if exc.code in (404, 410):
                        continue
                    raise DEMError(f"DEM server returned HTTP {exc.code}") from exc
                with response:
                    length = response.headers.get("Content-Length")
                    if length is not None:
                        try:
                            length = int(length)
                        except ValueError as exc:
                            raise DEMError("Invalid DEM Content-Length") from exc
                        if length < 0 or length > limits.max_tile_bytes or downloaded + length > limits.max_total_bytes:
                            raise DEMError("DEM download exceeds byte budget")
                    with tempfile.NamedTemporaryFile(prefix=".copernicus-", suffix=".part", dir=cache, delete=False) as stream:
                        tmp = Path(stream.name)
                        size = 0
                        while True:
                            token.check()
                            if time.monotonic() >= deadline:
                                raise DEMError("DEM transfer deadline exceeded")
                            # HTTPResponse.read1 returns currently available data,
                            # so slow senders cannot postpone deadline checks by
                            # drip-feeding a complete read() buffer.
                            reader = getattr(response, "read1", response.read)
                            chunk = reader(256 * 1024)
                            if time.monotonic() >= deadline:
                                raise DEMError("DEM transfer deadline exceeded")
                            if not chunk:
                                break
                            size += len(chunk)
                            if size > limits.max_tile_bytes or downloaded + size > limits.max_total_bytes:
                                raise DEMError("DEM download exceeds byte budget")
                            stream.write(chunk)
                        if length is not None and size != length:
                            raise DEMError("Incomplete DEM download")
                token.check()
                _validate(tmp, south, west, limits.max_tile_bytes)
                token.check()
                try:
                    os.link(tmp, target)  # atomic create, cannot replace another cache file
                except FileExistsError:
                    _validate(target, south, west, limits.max_tile_bytes)
                downloaded += size
                found = DEMTile(south, west, res, target, url, False)
                break
            finally:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)
        if found is None:
            missing.append((south, west))
        else:
            tiles.append(found)
        if progress is not None:
            progress(cell_no + 1, len(cells), "Copernicus DEM")
        token.check()
    return DEMAcquisition(tuple(tiles), tuple(missing))


@dataclass(frozen=True, slots=True)
class TerrainExtract:
    path: Path
    bounds: tuple[float, float, float, float]
    shape: tuple[int, int]
    pixel_size_degrees: tuple[float, float]
    vertical_reference: str = VERTICAL_REFERENCE


def extract_terrain(tile, bounds, output_dir, *, output_shape, token=None,
                    max_source_pixels=8_000_000, max_output_pixels=500_000):
    """Create a temporary, bounded view of one cached tile without modifying it.

    Bounds are WGS84 (west, south, east, north). The actual bounds are aligned
    to source pixels and returned to the caller. ``output_shape=(rows, cols)``
    explicitly controls view resolution; upsampling and antimeridian-crossing
    requests are rejected. Nearest elevations are selected, while a conservative
    minimum mask prevents a NoData pixel being hidden by downsampling. The
    caller owns the returned temporary GeoTIFF and should delete it when done.
    No datum conversion is performed.
    """
    import numpy as np
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.transform import from_bounds
    from rasterio.warp import reproject
    from rasterio.windows import Window, bounds as window_bounds, from_bounds as from_window_bounds

    if not isinstance(tile, DEMTile):
        raise ValueError("A validated Copernicus DEMTile is required")
    token = token or CancellationToken()
    try:
        west, south, east, north = map(float, bounds)
        height, width = output_shape
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid extraction bounds or shape") from exc
    if (not all(map(math.isfinite, (west, south, east, north)))
            or west >= east or south >= north):
        raise ValueError("Extraction bounds must be finite and non-crossing")
    if (type(height) is not int or type(width) is not int or height < 2 or width < 2
            or type(max_output_pixels) is not int or not 4 <= max_output_pixels <= 500_000
            or height * width > max_output_pixels
            or type(max_source_pixels) is not int or not 4 <= max_source_pixels <= 16_000_000):
        raise ValueError("Invalid or oversized extraction dimensions")
    token.check()
    _validate(tile.path, tile.south, tile.west, 2**30)
    path = None
    try:
        with rasterio.open(tile.path) as src:
            if src.transform.b != 0 or src.transform.d != 0 or src.transform.a <= 0 or src.transform.e >= 0:
                raise DEMError("Rotated or nonstandard Copernicus tile")
            left, bottom = max(west, src.bounds.left), max(south, src.bounds.bottom)
            right, top = min(east, src.bounds.right), min(north, src.bounds.top)
            if left >= right or bottom >= top:
                raise DEMError("Requested area does not overlap this tile")
            raw = from_window_bounds(left, bottom, right, top, src.transform)
            col0 = max(0, math.floor(raw.col_off))
            row0 = max(0, math.floor(raw.row_off))
            col1 = min(src.width, math.ceil(raw.col_off + raw.width))
            row1 = min(src.height, math.ceil(raw.row_off + raw.height))
            sw, sh = col1 - col0, row1 - row0
            if sw < 2 or sh < 2 or width > sw or height > sh:
                raise DEMError("Requested view resolution would upsample or has too few source pixels")
            if sw * sh > max_source_pixels:
                raise DEMError("Requested source window exceeds memory budget")
            window = Window(col0, row0, sw, sh)
            aligned = window_bounds(window, src.transform)
            source_transform = src.window_transform(window)
            output_transform = from_bounds(*aligned, width, height)
            token.check()
            values = src.read(1, window=window, masked=True).astype(np.float32)
            valid = (~np.ma.getmaskarray(values) & np.isfinite(values.data)).astype(np.uint8)
            data = values.filled(np.nan)
            output = np.full((height, width), np.nan, dtype=np.float32)
            output_mask = np.zeros((height, width), dtype=np.uint8)
            token.check()
            options = dict(src_transform=source_transform, src_crs=src.crs,
                           dst_transform=output_transform, dst_crs=src.crs)
            reproject(data, output, src_nodata=np.nan, dst_nodata=np.nan,
                      resampling=Resampling.nearest, **options)
            token.check()
            reproject(valid, output_mask, src_nodata=None, dst_nodata=0,
                      resampling=Resampling.min, **options)
            output[output_mask == 0] = np.nan
            token.check()
            output_dir = Path(output_dir)
            output_dir.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(prefix="echodzpro-terrain-", suffix=".tif",
                                             dir=output_dir, delete=False) as handle:
                path = Path(handle.name)
            with rasterio.open(path, "w", driver="GTiff", height=height, width=width,
                               count=1, dtype="float32", crs=src.crs,
                               transform=output_transform, nodata=np.nan) as dst:
                dst.write(output, 1)
                dst.scales = src.scales
                dst.offsets = src.offsets
                dst.set_band_unit(1, "m")
                dst.update_tags(VERTICAL_REFERENCE=VERTICAL_REFERENCE,
                                SOURCE="Copernicus DEM; display-only nearest resampling")
            token.check()
            return TerrainExtract(path, tuple(aligned), (height, width),
                                  (abs(output_transform.a), abs(output_transform.e)))
    except BaseException:
        if path is not None:
            path.unlink(missing_ok=True)
        raise
