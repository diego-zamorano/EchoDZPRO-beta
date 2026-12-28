"""Experimental, display-only seismic texture preparation (not integrated).

The consuming mesh MUST discard cells whose navigation edges are disconnected;
texture alpha alone does not prevent geometry from spanning a GPS gap.
"""
from dataclasses import dataclass
import numpy as np
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class SeismicTexture:
    rgba: np.ndarray
    sample_rows: np.ndarray
    trace_columns: np.ndarray
    connected: np.ndarray
    clip: float


def prepare_seismic_texture(amplitudes, valid_mask, navigation_valid, segments, colors, *,
                            max_pixels=1_000_000, max_work_bytes=64*1024**2,
                            max_inspected_samples=100_000_000, check=None):
    """Create a bounded RGB texture using per-source P99 symmetric scaling.

    Each output pixel represents a source block. Its color is from the center
    source sample; alpha is zero unless the whole block is valid. Navigation
    edges are valid only within one input segment, and only if every intervening
    original GPS position is valid. No amplitudes are mutated. The caller must
    split/mask geometry at false `connected` edges and use nearest-neighbor
    texture sampling to avoid bleeding across missing-data boundaries.
    """
    check = check or (lambda: None)
    a, mask, gps, lut = map(np.asarray, (amplitudes, valid_mask, navigation_valid, colors))
    if (a.ndim != 2 or min(a.shape) < 2 or a.dtype.kind not in 'iuf'
            or mask.shape != a.shape or mask.dtype.kind != 'b'
            or gps.shape != (a.shape[1],) or gps.dtype.kind != 'b'
            or lut.dtype != np.uint8 or lut.ndim != 2 or lut.shape[1] != 3
            or not 2 <= len(lut) <= 4096):
        raise SceneError('Invalid seismic texture inputs.')
    if (type(max_pixels) is not int or max_pixels < 4 or
            type(max_work_bytes) is not int or max_work_bytes < 4096 or
            type(max_inspected_samples) is not int or max_inspected_samples < 4):
        raise SceneError('Invalid seismic texture budgets.')
    ns, nt = a.shape
    # Bound all temporary arrays conservatively before allocation. Sampling for
    # P99 is bounded by the output pixel count; no full-resolution copy is made.
    # A navigation-run array and one temporary boolean source block coexist
    # with the output. Reserve their worst-case size before choosing the grid.
    reserve = nt * 8 + ns * nt
    limit = min(max_pixels, max(0, max_work_bytes - reserve) // 96)
    if limit < 4 or ns * nt > max_inspected_samples:
        raise SceneError('Seismic texture exceeds its working budget.')
    nr = min(ns, max(2, int(np.sqrt(limit * ns / nt))))
    nc = min(nt, max(2, limit // nr))
    if nr * nc > limit:
        nr = limit // nc
    re = np.linspace(0, ns, nr + 1, dtype=np.int64)
    ce = np.linspace(0, nt, nc + 1, dtype=np.int64)
    rows = (re[:-1] + re[1:] - 1) // 2
    cols = (ce[:-1] + ce[1:] - 1) // 2
    run = np.full(nt, -1, dtype=np.int64)
    previous = 0
    for pair in segments:
        if (len(pair) != 2 or any(type(v) is not int for v in pair)
                or not previous <= pair[0] < pair[1] <= nt):
            raise SceneError('Invalid navigation segment bounds.')
        run[pair[0]:pair[1]] = pair[0]
        previous = pair[1]
    check()
    rgba = np.zeros((nr, nc, 4), dtype=np.uint8)
    values = np.zeros((nr, nc), dtype=np.float64)
    good = np.zeros((nr, nc), dtype=bool)
    for i in range(nr):
        check()
        for j in range(nc):
            check()
            # Reject the whole texel if any source sample in its footprint is
            # missing. In particular do not create values across a GPS gap.
            sl = np.s_[re[i]:re[i+1], ce[j]:ce[j+1]]
            block = a[sl]
            valid = (gps[ce[j]:ce[j+1]].all() and
                     np.all(run[ce[j]:ce[j+1]] == run[ce[j]]) and
                     run[ce[j]] >= 0 and mask[sl].all() and np.isfinite(block).all())
            if valid:
                good[i, j] = True
                values[i, j] = a[rows[i], cols[j]]
    check()
    finite_values = np.abs(values[good])
    clip = float(np.percentile(finite_values, 99)) if finite_values.size else 1.0
    if not np.isfinite(clip) or clip <= 0:
        clip = 1.0
    indices = np.rint((np.clip(values / clip, -1., 1.) + 1.) * ((len(lut)-1)/2)).astype(np.int64)
    rgba[..., :3] = lut[indices]
    rgba[..., 3] = good.astype(np.uint8) * 255
    connected = np.zeros(nc-1, dtype=bool)
    for j in range(nc-1):
        check()
        left, right = int(cols[j]), int(cols[j+1])
        connected[j] = (run[left] >= 0 and run[left] == run[right]
                        and gps[left:right+1].all() and np.all(run[left:right+1] == run[left]))
    for array in (rgba, rows, cols, connected):
        array.setflags(write=False)
    check()
    return SeismicTexture(rgba, rows, cols, connected, clip)
