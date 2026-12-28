"""Exact support comparison for alternative 3D curtain column partitions.

This experimental helper does not construct or change a scene. Both meshes
must use the same original sample-row partition; each boolean mask says which
rectangular faces survive *all* scientific and navigation validity checks.
Trace coordinates are original integer trace indices, and intervals are
half-open so that shared boundaries do not double-count an acquired cell.
"""
import numpy as np

from .geometry import SceneError


def preserves_visible_support(reference_traces, reference_keep, candidate_traces,
                              candidate_keep, *, max_intervals=2_000_000,
                              check=None):
    """Return whether every visible source cell remains visible in candidate.

    The same row boundaries, source, reference and NoData predicates must have
    been applied by the caller. A gap between navigation segments must appear
    as a false face in each mask. The comparison joins the column boundaries of
    both meshes, then compares the masks on each resulting elementary strip.
    Its result is exact for the supplied face masks, not a GPS or rendering
    accuracy estimate. The explicit work bound and callback support fallback
    and cancellation without touching either input.
    """
    check = check or (lambda: None)
    traces = []
    masks = []
    for values, mask in ((reference_traces, reference_keep),
                         (candidate_traces, candidate_keep)):
        a = np.asarray(values)
        m = np.asarray(mask)
        if (a.ndim != 1 or a.dtype.kind not in 'iu' or len(a) < 2
                or len(a) > 1_000_000 or np.any(a < 0)
                or np.any(a > np.iinfo(np.int64).max)
                or np.any(a[1:] <= a[:-1])
                or m.dtype != np.bool_ or m.ndim != 2
                or m.shape[0] < 1 or m.shape[1] != len(a)-1):
            raise SceneError('Invalid curtain support partition.')
        traces.append(a.astype(np.int64, copy=False))
        masks.append(m)
    a, b = traces
    left, right = masks
    if left.shape[0] != right.shape[0]:
        raise SceneError('Curtain support comparison requires identical row partitions.')
    if (type(max_intervals) is not int or max_intervals < 1
            or max_intervals > 100_000_000):
        raise SceneError('Invalid curtain support comparison budget.')
    # Include both source extents. Areas not covered by the candidate are
    # treated as absent rather than skipped, including a wholly missing run.
    boundaries = np.union1d(a, b)
    strips = len(boundaries)-1
    if strips * left.shape[0] > max_intervals:
        raise SceneError('Curtain support comparison exceeds its work budget.')
    x = boundaries[:-1]
    ai = np.searchsorted(a, x, side='right')-1
    bi = np.searchsorted(b, x, side='right')-1
    avalid = (ai >= 0) & (ai < left.shape[1])
    bvalid = (bi >= 0) & (bi < right.shape[1])
    ai = np.clip(ai, 0, left.shape[1]-1)
    bi = np.clip(bi, 0, right.shape[1]-1)
    # Chunk rows so the temporary arrays are bounded even near the work limit.
    for start in range(0, left.shape[0], max(1, 65536//max(1, strips))):
        check()
        end = min(left.shape[0], start + max(1, 65536//max(1, strips)))
        baseline = left[start:end, ai] & avalid
        candidate = right[start:end, bi] & bvalid
        if np.any(baseline & ~candidate):
            return False
    return True
