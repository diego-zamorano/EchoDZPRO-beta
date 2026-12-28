import numpy as np
import pytest
from echodzpro.processing import Stack, Operation
from echodzpro.ui.viewer import geometry, render_frame
from echodzpro.ui.paired import PairView
from echodzpro.ui.sidevu import display_counts
from test_rsd_picking import synthetic
from test_paired_hotfix import build


@pytest.mark.parametrize("operation", [Operation.SONAR_MEAN, Operation.SONAR_MEDIAN])
def test_smoothing_keeps_missing_runs_and_native_values(operation):
    data = np.array([[0], [0], [99], [0], [0], [1000], [1000]], dtype=float)
    valid = np.array([[1], [1], [1], [1], [0], [1], [1]], dtype=bool)
    result = Stack().add(operation, (3,)).evaluate(data, valid)
    assert np.isnan(result[4, 0])
    assert result[5, 0] == 1000
    assert result[2, 0] == (33 if operation == Operation.SONAR_MEAN else 0)
    assert data[2, 0] == 99
    with pytest.raises(ValueError):
        Stack().add(operation, (4,)).validate_profile(synthetic())


@pytest.mark.parametrize("mode", ["Traditional", "ClearVu"])
def test_filter_before_variable_range_resampling(mode):
    p = synthetic(mode)
    stack = Stack().add(Operation.SONAR_MEAN, (3,))
    stack.validate_profile(p)
    before = p.amplitudes.tobytes()
    g = geometry(p)
    frame = render_frame(p, g, processing=stack)
    # Range 1 m corresponds to native index 10 of the first ping; filter the
    # native values 10, 2000, 10 before mapping the result to the display.
    row = np.argmin(abs(g.y.coordinate(frame.sample_indices)-1))
    assert frame.data[row, 0] == pytest.approx(2020/3)
    assert p.amplitudes.tobytes() == before


def test_paired_sides_filter_independently_and_preserve_unmatched(tmp_path):
    a, b = build(tmp_path)
    pair = PairView.create(a, b)
    stack = Stack().add(Operation.SONAR_MEAN, (3,))
    stack.validate_profile(a)
    plain = pair.frame()
    changed = pair.frame(processing=(stack, None))
    coords = pair.geometry.x.coordinate(changed.sample_indices)
    np.testing.assert_equal(changed.data[:, coords >= 0], plain.data[:, coords >= 0])
    assert np.isnan(changed.data)[pair.rows[changed.trace_indices, 0] < 0][:, coords < 0].all()
    for row in range(len(changed.trace_indices)):
        for col in np.flatnonzero(coords < 0):
            hit = pair.point(coords[col], changed.trace_indices[row])
            if hit is None:
                continue
            p, j, i, _, _ = hit
            raw = display_counts(p, np.arange(p.shape[0])[:, None], np.array([j]))
            expected = stack.evaluate(raw, p.valid_mask[:, [j]])[i, 0]
            assert changed.data[row, col] == pytest.approx(expected)


def test_seismic_operations_rejected_for_sonar():
    with pytest.raises(ValueError, match="sonar intensity"):
        Stack().add(Operation.FFT_BP, (100,700,10)).validate_profile(synthetic())
