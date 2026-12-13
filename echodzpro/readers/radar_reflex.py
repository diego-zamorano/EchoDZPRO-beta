"""ReflexW radar header inspection.

Layout documentation: https://www.sandmeier-geo.de/Download/dataformat.pdf
The stored sample at index zero is retained. Its physical meaning is not assumed.
"""
import hashlib
import math
import shutil
import struct
import tempfile
from dataclasses import dataclass
import numpy as np

from .io import (ByteSource, CancellationToken, InvalidRecording, UnsupportedFormat,
                 BudgetExceeded, SourceChanged)
from .seismic_extended import canonical, reflex_header
from echodzpro.domain import Axis, Modality, NativeCoordinates, Profile, SourceIdentity
from echodzpro.domain.arrays import decode_grid, grid_snapshots
from echodzpro.projects import Entry, Project
from .traditional import TraditionalImport


def is_radar(path):
    """Distinguish nanosecond radar headers from seismic ReflexW pairs."""
    header = reflex_header(canonical(path))
    if header is None:
        return False
    source = ByteSource(header)
    if source.size < 14 * 21:
        return False
    field = source.read(13*21,21)
    return field[0] <= 20 and field[1:1+field[0]].strip().lower() == b"ns"


def radar_info(path):
    """Validate a radar pair without reading or changing the sample matrix."""
    path = canonical(path)
    header = reflex_header(path)
    if header is None:
        raise InvalidRecording("ReflexW radar requires a matching R header.")
    source = ByteSource(header)
    if not 532 <= source.size <= 1024**2:
        raise InvalidRecording("Unsupported ReflexW radar header size.")
    raw = source.read(0, source.size)

    def field(index):
        offset = (index - 1) * 21
        length = raw[offset]
        if length > 20:
            return ""
        return raw[offset + 1:offset + 1 + length].decode("ascii", "replace").strip().lower()

    if field(13) != "meter" or field(14) != "ns":
        raise UnsupportedFormat("Expected ReflexW radar in metres and nanoseconds.")
    found = []
    for fmt in ("<16h2i20f", "<16i2i20d"):
        if len(raw) < 420 + struct.calcsize(fmt):
            continue
        values = struct.unpack_from(fmt, raw, 420)
        n, nt, code = values[0], values[16], values[8]
        dt, end, start = values[19:22]
        if not (2 <= n <= 1000000 and 1 <= nt <= 1048576 and code == 3):
            continue
        if not all(math.isfinite(v) for v in (dt, end, start)) or dt <= 0:
            continue
        if not math.isclose(end - start, n * dt, rel_tol=1e-5, abs_tol=1e-5):
            continue
        if path.stat().st_size != nt * (154 + 4 * (n + 1)):
            continue
        found.append(dict(samples=n + 1, traces=nt, dt_ns=dt, start_ns=start,
                          header_sha256=hashlib.sha256(raw).hexdigest(), header=header))
    if len(found) != 1:
        raise InvalidRecording("Unsupported or inconsistent ReflexW radar geometry.")
    return found[0]


def trace_blocks(path, *, token=None, progress=None):
    """Yield copied trace headers and samples in acquisition order.

    The 154-byte trace headers are preserved in full. In particular their
    per-trace time shifts are not silently applied to the recorded samples.
    """
    token = token or CancellationToken()
    path = canonical(path)
    info = radar_info(path)
    source = ByteSource(path)
    ns, nt = info["samples"], info["traces"]
    size = 154 + 4 * ns
    dtype = np.dtype([("header", "u1", (154,)), ("samples", "<f4", (ns,))])
    step = max(1, source.limits.block_bytes // size)
    for first in range(0, nt, step):
        token.check()
        count = min(step, nt-first)
        block = source.read(first * size, count * size, token=token)
        rows = np.frombuffer(block, dtype=dtype, count=count)
        headers = rows["header"].copy()
        samples = rows["samples"].copy()
        if not np.isfinite(samples).all():
            raise InvalidRecording("Nonfinite ReflexW radar amplitude.")
        sequence = np.ndarray((count,), dtype="<i4", buffer=headers, strides=(154,))
        declared = np.ndarray((count,), dtype="<i4", buffer=headers, offset=4, strides=(154,))
        if not np.array_equal(sequence, np.arange(first+1, first+count+1)) or np.any(declared != ns-1):
            raise InvalidRecording("Inconsistent ReflexW radar trace numbers or sample counts.")
        if progress:
            progress(first+count, nt)
        yield headers, samples


def trace_geometry(headers):
    """Decode trace-header fields without assigning a horizontal or vertical CRS."""
    headers = np.asarray(headers)
    if headers.dtype != np.uint8 or headers.ndim != 2 or headers.shape[1] != 154:
        raise ValueError("Expected a copied array of 154-byte trace headers.")
    if not headers.flags.c_contiguous:
        headers = np.ascontiguousarray(headers)
    fields = {
        "delay_ns": (34, "<f4"),
        "shot_elevation": (38, "<f8"),
        "distance": (46, "<f8"),
        "shot_x": (54, "<f8"),
        "shot_y": (62, "<f8"),
        "receiver_x": (70, "<f8"),
        "receiver_y": (78, "<f8"),
        "midpoint_x": (86, "<f8"),
        "midpoint_y": (94, "<f8"),
        "receiver_elevation": (102, "<f8"),
    }
    return {name: np.ndarray((len(headers),), dtype=dtype, buffer=headers,
                             offset=offset, strides=(154,)).copy()
            for name, (offset, dtype) in fields.items()}


@dataclass(frozen=True)
class RadarRecording:
    profile: Profile
    trace_headers: bytes
    header_sha256: str


def read_radar(path, *, token=None, progress=None, max_profile_bytes=1024**3,
               cache_directory=None):
    """Build a profile while retaining the complete per-trace headers."""
    token = token or CancellationToken()
    path = canonical(path)
    info = radar_info(path)
    ns, nt = info["samples"], info["traces"]
    source = ByteSource(path)
    required = 64*ns + 1024*nt + 2*source.limits.block_bytes
    if cache_directory is None:
        required += 12*ns*nt
    elif shutil.disk_usage(cache_directory).free < 10*ns*nt + source.limits.reserve_bytes:
        raise BudgetExceeded("Insufficient disk space for the ReflexW radar grid and validity mask.")
    if type(max_profile_bytes) is not int or required > max_profile_bytes:
        raise BudgetExceeded("ReflexW radar exceeds the remaining memory budget.")
    grid = decode_grid((ns,nt), "<f4", cache_directory)
    headers = np.empty((nt,154), dtype=np.uint8)
    digest = hashlib.sha256()
    first = 0
    for block_headers, samples in trace_blocks(path, token=token, progress=progress):
        count = len(samples)
        headers[first:first+count] = block_headers
        grid[:,first:first+count] = samples.T
        for header, sample in zip(block_headers,samples):
            digest.update(header.tobytes())
            digest.update(sample.tobytes())
        first += count
    if first != nt or ByteSource(path).sha256(token=token) != digest.hexdigest():
        raise SourceChanged("ReflexW radar changed during import.")
    if radar_info(path)["header_sha256"] != info["header_sha256"]:
        raise SourceChanged("ReflexW radar header changed during import.")
    geometry = trace_geometry(headers)
    x, y, z = (geometry[name] for name in ("receiver_x", "receiver_y", "receiver_elevation"))
    coordinates = None
    if np.isfinite(x).all() and np.isfinite(y).all() and np.any((x != 0) | (y != 0)):
        coordinates = NativeCoordinates(x,y,x_unit="m",y_unit="m",
            z=z if np.isfinite(z).all() else None, z_unit="m" if np.isfinite(z).all() else None)
    grid, valid = grid_snapshots(grid,None,cache_directory,max_profile_bytes,token.check)
    stream = "raw" if path.suffix.lower() == ".dat" else path.suffix[1:3].lower()
    profile = Profile(source=SourceIdentity(digest.hexdigest(),"air:reflex:" + stream),
        modality=Modality.AIRBORNE, amplitudes=grid, valid_mask=valid,
        record_ids=np.arange(1,nt+1), amplitude_unit="native Float32", coordinates=coordinates,
        sample_axes=[Axis("two_way_time", info["start_ns"] + np.arange(ns)*info["dt_ns"],
                          "ns", "ReflexW stored sample time")],
        trace_headers=headers.tobytes(), companion_sha256=info["header_sha256"])
    return RadarRecording(profile, profile.trace_headers, info["header_sha256"])


def import_radar(path, *, token=None, progress=None, cache_directory=None,
                 max_profile_bytes=1024**3):
    path = canonical(path)
    if cache_directory is None and path.stat().st_size >= 32*1024**2:
        cache_directory = tempfile.gettempdir()
    result = read_radar(path,token=token,cache_directory=cache_directory,
        max_profile_bytes=max_profile_bytes,
        progress=lambda done,total: progress("Reading ReflexW radar",done,total) if progress else None)
    p = result.profile
    entry = Entry.create(f"air-{p.source.sha256}:{p.source.stream}",path,p)
    headers = np.frombuffer(result.trace_headers,dtype="u1").reshape(-1,154)
    delays = trace_geometry(headers)["delay_ns"]
    warning = ("Per-trace time shifts are retained but not applied to the displayed sample axis.",) if np.any(delays != 0) else ()
    return TraditionalImport(Project([entry]),(),warning)
