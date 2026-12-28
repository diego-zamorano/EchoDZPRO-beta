"""Build a bounded local-metric navigation scene without fabricating elevation.

This first 3D scene shows navigation on a zero-height *relative* plane. It does
not claim that the zero plane is water, ground, a datum, or an acquired height.
Every line is split at missing or invalid navigation. No amplitude data or
source coordinates are changed, resampled, or copied into the scene.
"""
from dataclasses import dataclass
from numbers import Integral
import numpy as np
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError


class SceneError(ValueError):
    """A scene cannot be made safely within its reference or memory budget."""


def navigation_work_budget(available=None):
    """Bound coordinate work by free system RAM, not a fixed workstation limit.

    The guard leaves a 512 MiB reserve and spends at most one eighth of the
    remainder, capped at 768 MiB. It does not budget original profile arrays
    or VTK, which are already resident or separately bounded.
    """
    if available is None:
        try:
            import sys
            if sys.platform == 'win32':
                import ctypes
                from ctypes import wintypes
                class MemoryStatus(ctypes.Structure):
                    _fields_=[('dwLength',wintypes.DWORD),('dwMemoryLoad',wintypes.DWORD),
                              ('ullTotalPhys',ctypes.c_ulonglong),('ullAvailPhys',ctypes.c_ulonglong),
                              ('ullTotalPageFile',ctypes.c_ulonglong),('ullAvailPageFile',ctypes.c_ulonglong),
                              ('ullTotalVirtual',ctypes.c_ulonglong),('ullAvailVirtual',ctypes.c_ulonglong),
                              ('ullAvailExtendedVirtual',ctypes.c_ulonglong)]
                status=MemoryStatus();status.dwLength=ctypes.sizeof(status)
                if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                    raise OSError('Cannot query available memory')
                available=int(status.ullAvailPhys)
            else:
                import os
                available=int(os.sysconf('SC_AVPHYS_PAGES')*os.sysconf('SC_PAGE_SIZE'))
        except (OSError,ValueError,AttributeError):
            return 256*1024**2
    if type(available) is not int or available<0:
        raise ValueError('Available memory must be a nonnegative byte count.')
    return min(768*1024**2,max(4096,(available-512*1024**2)//8))


@dataclass(frozen=True, slots=True)
class SceneTrack:
    entry_id: str
    source: object
    name: str
    modality: str
    points: np.ndarray
    positions: np.ndarray
    segments: tuple


@dataclass(frozen=True, slots=True)
class Scene:
    tracks: tuple
    origin_lon: float | None
    origin_lat: float | None
    local_crs: str
    warnings: tuple
    original_points: int
    displayed_points: int
    vertical_reference: str = "Relative navigation plane: z=0 m; not an elevation or datum"
    local_origin_xy: tuple | None = None


_UNITS = {
    "degree": "degree", "degrees": "degree", "deg": "degree", "°": "degree",
    "metre": "metre", "metres": "metre", "meter": "metre", "meters": "metre", "m": "metre",
    "foot": "foot", "feet": "foot", "ft": "foot",
    "us survey foot": "us survey foot", "us-ft": "us survey foot",
}


def _source_crs(profile, reference):
    if not reference:
        raise ValueError("Horizontal CRS is not assigned")
    c = profile.coordinates
    if c is None:
        raise ValueError("No navigation coordinates")
    crs = CRS.from_user_input(reference)
    if not (crs.is_geographic or crs.is_projected) or len(crs.axis_info) != 2:
        raise ValueError("A two-dimensional geographic or projected CRS is required")
    norm = lambda unit: _UNITS.get(unit.lower().strip(), unit.lower().strip())
    expected = [norm(axis.unit_name) for axis in crs.axis_info]
    if len(set(expected)) != 1 or any(norm(unit) != expected[0] for unit in (c.x_unit, c.y_unit)):
        raise ValueError("Coordinate units do not match the selected CRS")
    return crs


def _runs(mask):
    bounds = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(np.int8)))
    return tuple((int(a), int(b)) for a, b in bounds.reshape(-1, 2))


def _allocate(lengths, limit):
    """Keep both ends of each connected run; distribute remaining budget fairly."""
    lengths = np.asarray(lengths, dtype=np.int64)
    minimum = np.minimum(lengths, 2)
    if int(minimum.sum()) > limit:
        raise SceneError("Too many disconnected navigation segments for the 3D point budget.")
    extra = lengths - minimum
    available = min(limit - int(minimum.sum()), int(extra.sum()))
    if not available or not int(extra.sum()):
        return minimum
    exact = extra.astype(np.float64) * (available / int(extra.sum()))
    allocated = np.floor(exact).astype(np.int64)
    remaining = available - int(allocated.sum())
    if remaining:
        order = np.argsort(-(exact - allocated), kind="stable")
        allocated[order[:remaining]] += 1
    return minimum + allocated


def _assemble(projected, max_points, warnings, check):
    run_lengths = [b-a for _,_,_,runs in projected for a,b in runs]
    sizes = iter(_allocate(run_lengths, int(max_points)))
    tracks = []
    for entry, x, y, runs in projected:
        check()
        indexes = [np.linspace(a,b-1,int(next(sizes)),dtype=np.int64) for a,b in runs]
        positions = np.concatenate(indexes)
        points = np.column_stack((x[positions], y[positions], np.zeros(len(positions))))
        offsets = np.r_[0,np.cumsum([len(ids) for ids in indexes])]
        segments = tuple((int(a),int(b)) for a,b in zip(offsets[:-1],offsets[1:]))
        points.setflags(write=False)
        positions.setflags(write=False)
        tracks.append(SceneTrack(entry.id, entry.profile.source, entry.path.name,
                                 str(entry.profile.modality), points, positions, segments))
    displayed = sum(len(track.points) for track in tracks)
    original = sum(run_lengths)
    if displayed < original:
        warnings.append(f"Navigation preview reduced from {original:,} to {displayed:,} points; original data unchanged")
    return tuple(tracks), original, displayed


def _local_scene(entries, active, references, max_points, max_work_bytes, check):
    """Only an active unknown-CRS metric recording can define native XY."""
    candidates = [e for e in entries if e.profile.source.sha256 == active.profile.source.sha256
                  and not references.get(e.profile.source) and e.profile.coordinates is not None
                  and e.profile.coordinates.x_unit == e.profile.coordinates.y_unit == "m"]
    n = sum(e.profile.shape[1] for e in candidates)
    if n * 128 + int(max_points) * 40 > max_work_bytes:
        raise SceneError("3D navigation exceeds the working-memory budget; open fewer recordings.")
    c = active.profile.coordinates
    valid = c.horizontal_valid
    if not valid.any():
        raise SceneError("The active recording has no finite navigation coordinates.")
    first = int(np.flatnonzero(valid)[0])
    origin = (float(c.x[first]),float(c.y[first]))
    warnings = ["Unassigned local XY: only channels from the active recording are displayed; no geographic position is assumed"]
    if len(candidates) < len(entries):
        warnings.append("Other recordings were omitted because their relation to the active unassigned frame is unknown")
    projected = []
    for entry in candidates:
        check()
        c = entry.profile.coordinates
        valid = c.horizontal_valid
        runs = _runs(valid)
        if runs:
            projected.append((entry,np.asarray(c.x,dtype=float)-origin[0],
                              np.asarray(c.y,dtype=float)-origin[1],runs))
    if not projected:
        raise SceneError("No finite positions in the active unassigned local frame.")
    tracks, original, displayed = _assemble(projected,max_points,warnings,check)
    return Scene(tracks,None,None,"Unassigned local XY (m)",tuple(warnings),original,displayed,
                 local_origin_xy=origin)


def build_scene(entries, references, active_id=None, *, max_points=200_000,
                max_work_bytes=256 * 1024**2, check=None):
    """Prepare local east/north navigation, retaining acquisition gaps.

    ``references`` maps SourceIdentity to an explicitly assigned horizontal
    CRS. A missing, invalid, or unit-incompatible CRS is never guessed: that
    track is omitted and explained in ``warnings``. A local azimuthal
    equidistant CRS is centered on the active eligible profile (otherwise the
    first eligible profile). Vertices carry their original zero-based trace
    positions. ``segments`` are half-open slices into each track's points;
    independent segments must never be connected by a renderer.

    Memory budget estimates temporary coordinate and mask arrays, not the
    renderer's additional allocations. Downsampling affects display only.
    """
    if not isinstance(max_points, Integral) or isinstance(max_points, bool) or not 2 <= max_points <= 1_000_000:
        raise SceneError("Point budget must be an integer between 2 and 1,000,000.")
    if not isinstance(max_work_bytes, Integral) or isinstance(max_work_bytes, bool) or max_work_bytes < 4096:
        raise SceneError("Invalid 3D working-memory budget.")
    entries = tuple(entries)
    if not entries:
        raise SceneError("Open at least one recording with navigation.")
    if not hasattr(references, "get"):
        raise TypeError("Expected a mapping of source identities to CRS references.")
    check = (lambda: None) if check is None else check
    active = next((e for e in entries if e.id == active_id),None)
    if (active is not None and not references.get(active.profile.source)
            and active.profile.coordinates is not None
            and active.profile.coordinates.x_unit == active.profile.coordinates.y_unit == "m"):
        return _local_scene(entries,active,references,max_points,max_work_bytes,check)
    candidates, warnings = [], []
    for entry in entries:
        check()
        p = entry.profile
        try:
            crs = _source_crs(p, references.get(p.source))
            if not p.coordinates.horizontal_valid.any():
                raise ValueError("No finite navigation coordinates")
        except (ValueError, TypeError, ProjError) as exc:
            warnings.append(f"{entry.path.name}: {exc}")
            continue
        candidates.append((entry, crs))
    if not candidates:
        raise SceneError("No usable navigation with an assigned horizontal CRS.")
    input_count = sum(e.profile.shape[1] for e, _ in candidates)
    if input_count * 128 + int(max_points) * 40 > max_work_bytes:
        raise SceneError("3D navigation exceeds the working-memory budget; open fewer recordings.")

    # Transform full navigation first, so invalid coordinates can split a run
    # even if the later display sampling would otherwise skip them.
    geographic = []
    for entry, crs in candidates:
        check()
        c = entry.profile.coordinates
        valid = c.horizontal_valid.copy()
        if crs.is_geographic:
            valid &= (np.abs(c.x) <= 180) & (np.abs(c.y) <= 90)
        try:
            transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True,
                                                allow_ballpark=False, only_best=True)
            lon, lat = np.full(len(c.x), np.nan), np.full(len(c.y), np.nan)
            lon[valid], lat[valid] = transformer.transform(c.x[valid], c.y[valid], errcheck=False)
            valid &= np.isfinite(lon) & np.isfinite(lat) & (np.abs(lon) <= 180) & (np.abs(lat) <= 90)
            lon[~valid] = lat[~valid] = np.nan
            if not valid.any():
                raise ValueError("No transformable navigation coordinates")
            if np.count_nonzero(valid) < np.count_nonzero(c.horizontal_valid):
                warnings.append(f"{entry.path.name}: invalid coordinates are left as gaps")
            geographic.append((entry, lon, lat, valid))
        except (ValueError, TypeError, ProjError) as exc:
            warnings.append(f"{entry.path.name}: {exc}")
    if not geographic:
        raise SceneError("No navigation could be transformed without a guessed CRS.")
    anchor = next((t for t in geographic if t[0].id == active_id), geographic[0])
    first = int(np.flatnonzero(anchor[3])[0])
    origin_lon, origin_lat = float(anchor[1][first]), float(anchor[2][first])
    local = CRS.from_proj4(f"+proj=aeqd +lat_0={origin_lat:.14g} +lon_0={origin_lon:.14g} +datum=WGS84 +units=m +type=crs")
    local_transform = Transformer.from_crs("EPSG:4326", local, always_xy=True,
                                           allow_ballpark=False, only_best=True)
    projected = []
    for entry, lon, lat, valid in geographic:
        check()
        x, y = np.full(len(lon), np.nan), np.full(len(lat), np.nan)
        x[valid], y[valid] = local_transform.transform(lon[valid], lat[valid], errcheck=False)
        final = valid & np.isfinite(x) & np.isfinite(y)
        runs = _runs(final)
        if not runs:
            warnings.append(f"{entry.path.name}: no coordinates in the local scene")
            continue
        if np.count_nonzero(final) < np.count_nonzero(valid):
            warnings.append(f"{entry.path.name}: projection failures are left as gaps")
        projected.append((entry, x, y, runs))
    if not projected:
        raise SceneError("No navigation coordinates could be placed in the local scene.")
    tracks, original, displayed = _assemble(projected,max_points,warnings,check)
    return Scene(tracks, origin_lon, origin_lat, local.to_string(), tuple(warnings), original, displayed)
