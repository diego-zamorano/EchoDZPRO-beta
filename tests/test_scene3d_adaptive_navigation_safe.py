import numpy as np
import pytest

from echodzpro.scene3d.adaptive_navigation_safe import preserves_visible_support
from echodzpro.scene3d.geometry import SceneError


def test_equal_total_coverage_is_not_enough():
    # Both masks expose six trace intervals but in different places.
    a = np.array([0, 2, 5, 7, 10])
    b = np.array([0, 1, 5, 9, 10])
    ref = np.array([[True, False, True, True]])
    cand = np.array([[False, True, False, True]])
    assert not preserves_visible_support(a, ref, b, cand)


def test_more_coverage_passes_but_gps_gaps_must_remain_masked():
    a = np.array([0, 2, 5, 7, 10])
    b = np.array([0, 1, 2, 5, 7, 9, 10])
    ref = np.array([[True, False, True, True], [True, False, False, True]])
    cand = np.array([[True, True, False, True, True, True],
                     [True, True, False, False, True, True]])
    assert preserves_visible_support(a, ref, b, cand)
    cand[0, 3] = False
    assert not preserves_visible_support(a, ref, b, cand)


def test_missing_extent_or_segment_is_a_loss():
    a = np.array([0, 2, 3, 5])
    ref = np.array([[True, False, True]])
    assert not preserves_visible_support(a, ref, np.array([0, 2]), np.array([[True]]))
    assert preserves_visible_support(a, ref, a, ref)
    assert not preserves_visible_support(a, ref, a, np.array([[True, False, False]]))


def test_randomized_against_exhaustive_original_trace_cells():
    rng = np.random.default_rng(620)
    for _ in range(200):
        a = np.unique(np.r_[0, rng.integers(1, 20, 5), 20])
        b = np.unique(np.r_[0, rng.integers(1, 20, 5), 20])
        aa = rng.integers(0, 2, size=(4, len(a)-1)).astype(bool)
        bb = rng.integers(0, 2, size=(4, len(b)-1)).astype(bool)
        visible_a = np.repeat(aa, np.diff(a), axis=1)
        visible_b = np.repeat(bb, np.diff(b), axis=1)
        expected = not np.any(visible_a & ~visible_b)
        assert preserves_visible_support(a, aa, b, bb) == expected


def test_invalid_or_over_budget_inputs_are_rejected_and_cancellation_propagates():
    a = np.array([0, 3, 6])
    keep = np.array([[True, True]])
    with pytest.raises(SceneError, match='budget'):
        preserves_visible_support(a, keep, a, keep, max_intervals=1)
    with pytest.raises(SceneError, match='row partitions'):
        preserves_visible_support(a, keep, a, np.vstack((keep, keep)))
    with pytest.raises(SceneError, match='partition'):
        preserves_visible_support(np.array([0, 3, 3]), keep, a, keep)
    def stop():
        raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError, match='cancelled'):
        preserves_visible_support(a, keep, a, keep, check=stop)
