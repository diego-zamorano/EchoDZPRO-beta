"""Construct bounded curtain geometry from explicitly referenced samples.

The caller supplies physical vertical coordinates; this module never converts
time to depth or assumes a common datum between recordings.
"""
from dataclasses import dataclass
import numpy as np
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class Curtain:
    vertices: np.ndarray
    faces: np.ndarray
    amplitudes: np.ndarray
    vertical_reference: str
    trace_indices: np.ndarray | None = None


def build_curtain(xy, z, amplitudes, segments, *, vertical_reference,
                  max_vertices=500_000, max_work_bytes=256*1024**2, check=None,
                  trace_indices=None):
    """Build a triangulated display mesh without joining gaps.

    ``xy`` is N by 2 in the scene's metric frame; ``z`` and amplitudes are
    M by N, with Z positive upwards and in metres. The reference must describe
    the datum or explicitly identify an arbitrary relative plane. Each pair in
    segments is a half-open connected navigation run. Any invalid corner omits
    its complete cell. The input arrays are never modified.
    """
    if not isinstance(vertical_reference, str) or not vertical_reference.strip():
        raise SceneError('An explicit vertical reference is required.')
    xy, z, values = np.asarray(xy), np.asarray(z), np.asarray(amplitudes)
    if (xy.ndim != 2 or xy.shape[1] != 2 or z.ndim != 2 or values.shape != z.shape
            or z.shape[1] != len(xy) or min(z.shape) < 2):
        raise SceneError('Incompatible curtain array shapes.')
    m, n = z.shape
    traces=None
    if trace_indices is not None:
        traces=np.asarray(trace_indices)
        if (traces.shape!=(n,) or traces.dtype.kind not in 'iu' or
                np.any(traces<0) or np.any(traces>2147483647) or
                np.any(np.diff(traces.astype(np.int64))<=0)):
            raise SceneError('Curtain source trace indices must be nonnegative and increasing.')
    if (type(max_vertices) is not int or not 4 <= max_vertices <= 2_000_000
            or type(max_work_bytes) is not int or max_work_bytes < 4096
            or m*n > max_vertices or m*n*200 > max_work_bytes):
        raise SceneError('Curtain exceeds its display or working-memory budget.')
    check = check or (lambda: None)
    check()
    connected = np.zeros(n-1, dtype=bool)
    previous = 0
    for pair in segments:
        if (len(pair) != 2 or any(type(v) is not int for v in pair)
                or not previous <= pair[0] < pair[1] <= n):
            raise SceneError('Invalid navigation segment bounds.')
        connected[pair[0]:pair[1]-1] = True
        previous = pair[1]
    valid = np.isfinite(z) & np.isfinite(values) & np.isfinite(xy).all(axis=1)[None, :]
    cells = (valid[:-1,:-1] & valid[1:,:-1] & valid[:-1,1:] & valid[1:,1:]
             & connected[None,:])
    row, col = np.nonzero(cells)
    a = row*n+col
    faces = np.empty((2*len(a), 3), dtype=np.int64)
    faces[0::2] = np.column_stack((a,a+n,a+1))
    faces[1::2] = np.column_stack((a+1,a+n,a+n+1))
    vertices = np.empty((m*n,3), dtype=np.float64)
    vertices[:,0] = np.broadcast_to(xy[:,0],(m,n)).ravel()
    vertices[:,1] = np.broadcast_to(xy[:,1],(m,n)).ravel()
    vertices[:,2] = z.ravel()
    amplitude = np.array(values, dtype=np.float64, copy=True).ravel()
    vertex_traces=None if traces is None else np.tile(traces.astype(np.int64),m)
    for array in (vertices, faces, amplitude): array.setflags(write=False)
    if vertex_traces is not None:vertex_traces.setflags(write=False)
    check()
    return Curtain(vertices, faces, amplitude, vertical_reference.strip(),vertex_traces)
