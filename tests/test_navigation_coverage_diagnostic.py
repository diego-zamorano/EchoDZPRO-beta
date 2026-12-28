from types import SimpleNamespace
import numpy as np
import pytest

from diagnostics.compare_navigation_coverage_06079 import face_coverage, max_error


def test_missing_sample_changes_coverage_when_column_partition_changes():
    mask = np.ones((3, 11), dtype=bool)
    mask[1, 3] = False
    profile = SimpleNamespace(valid_mask=mask,
        coordinates=SimpleNamespace(horizontal_valid=np.ones(11, dtype=bool)))
    track = SimpleNamespace(positions=np.arange(11), segments=((0, 11),),
        points=np.column_stack((np.arange(11), np.zeros((11, 2)))))
    rows = np.array([0, 2])
    uniform = np.array([0, 2, 5, 7, 10])
    adaptive = np.array([0, 1, 5, 9, 10])
    assert face_coverage(profile, track, rows, uniform) == (14, 20)
    assert face_coverage(profile, track, rows, adaptive) == (12, 20)
    assert max_error(track, uniform) == pytest.approx(0.)


def test_disconnected_navigation_never_adds_a_face_across_gap():
    profile = SimpleNamespace(valid_mask=np.ones((3, 6), dtype=bool),
        coordinates=SimpleNamespace(horizontal_valid=np.ones(6, dtype=bool)))
    track = SimpleNamespace(positions=np.arange(6), segments=((0, 3), (3, 6)),
        points=np.column_stack((np.arange(6), np.zeros((6, 2)))))
    assert face_coverage(profile, track, np.array([0, 2]), np.array([0, 2, 3, 5])) == (8, 10)
