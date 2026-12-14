import numpy as np
import pytest

from echodzpro.airborne_surface import SurfaceReference
from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.ui.airborne_surface_render import AirborneSurfaceView


def _profile(*, values=None, valid=None, instrument=(100., 110., 120., 130.)):
    if values is None:
        values = np.arange(16).reshape((4, 4))
    return Profile(
        source=SourceIdentity("1" * 64, "air:ad1"), modality="Airborne radar",
        amplitudes=values, valid_mask=valid, record_ids=[20, 3, 15, 7],
        amplitude_unit="counts", sample_axes=[Axis("two_way_time", instrument, "ns")],
    )


def _view(profile, surface):
    # References are keyed by original record, independently of presentation order.
    keys = [profile.key_at(j) for j in range(profile.shape[1])]
    return AirborneSurfaceView(profile, SurfaceReference(keys[::-1], surface[::-1]))


def test_surface_render_applies_native_processing_before_display():
    from echodzpro.processing import Stack
    from echodzpro.radar_filters import MANUAL
    from echodzpro.ui.viewer import TracePreviewCache
    p=_profile(valid=np.array([[1,1,1,1],[1,0,1,1],[1,1,1,1],[1,1,1,1]],dtype=bool))
    original=p.amplitudes.tobytes()
    view=_view(p,[110.,116.,np.nan,104.])
    baseline=view.render()
    stack=Stack().add(MANUAL,(3,))
    stack.validate_profile(p)
    filtered=view.render(processing=stack,preview_cache=TracePreviewCache())
    np.testing.assert_allclose(filtered.data,baseline.data*3,equal_nan=True)
    assert p.amplitudes.tobytes()==original
    hidden=stack.properties(stack.layers[0].id,visible=False)
    np.testing.assert_allclose(view.render(processing=hidden).data,baseline.data,equal_nan=True)


def test_surface_render_batches_native_traces_and_preserves_cursor(monkeypatch):
    from echodzpro.filters1d import sample_rate
    from echodzpro.processing import Stack
    from echodzpro.radar_filters import BAND, MANUAL
    from echodzpro.ui.viewer import TracePreviewCache

    ns, nt = 20, 53
    raw = np.arange(ns * nt, dtype=np.float32).reshape(ns, nt)
    valid = np.ones_like(raw, dtype=bool)
    valid[2:5, 0] = False  # The first two valid samples are too short for the band-pass.
    p = Profile(source=SourceIdentity("1" * 64, "air:ad1"), modality="Airborne radar",
                amplitudes=raw, valid_mask=valid, record_ids=np.arange(1, nt + 1),
                amplitude_unit="counts", sample_axes=[Axis("two_way_time", 10. * np.arange(ns), "ns")])
    surface = np.arange(nt, dtype=float) * 1.25
    surface[1] = np.nan
    view = _view(p, surface)
    stack = Stack().add(BAND, (4, 30, 2)).add(MANUAL, (3,))
    fs = sample_rate(p)
    expected = np.column_stack([
        stack.evaluate(raw[:, j:j + 1], valid[:, j:j + 1], fs=fs)[:, 0]
        for j in range(nt)
    ])
    calls = []
    evaluate = Stack.evaluate

    def measure(self, data, *args, **kwargs):
        calls.append(data.shape)
        return evaluate(self, data, *args, **kwargs)

    monkeypatch.setattr(Stack, "evaluate", measure)
    cache = TracePreviewCache()
    frame = view.render(processing=stack, preview_cache=cache)
    assert calls == [(ns, 48), (ns, 5)]
    assert np.isnan(frame.data[:, 1]).all()
    assert np.isfinite(frame.data).any()
    assert np.isnan(frame.data[7:9, 0]).all()
    x, y, width, height = frame.rect
    nr, nc = frame.data.shape
    for r, c in np.ndindex(frame.data.shape):
        inspected = view.native_value(x + (c + .5) * width / nc,
                                      y + (r + .5) * height / nr, frame)
        if inspected is None:
            assert np.isnan(frame.data[r, c])
        else:
            trace, sample, original, _ = inspected
            assert trace == frame.trace_indices[c]
            assert original == raw[sample, trace]
            np.testing.assert_equal(frame.data[r, c], expected[sample, trace])
    np.testing.assert_array_equal(view.render(processing=stack, preview_cache=cache).data, frame.data)
    assert calls == [(ns, 48), (ns, 5)]
    np.testing.assert_array_equal(p.amplitudes, raw)
    np.testing.assert_array_equal(p.valid_mask, valid)


def test_surface_render_at_integer_fractional_and_missing_offsets():
    p = _profile(valid=np.array([[1, 1, 1, 1], [1, 0, 1, 1],
                                 [1, 1, 1, 1], [1, 1, 1, 1]], dtype=bool))
    original = p.amplitudes.tobytes(), p.valid_mask.tobytes()
    view = _view(p, [110., 116., np.nan, 104.])
    frame = view.render()
    # Relative centers: -20, -10, 0, 10, 20, 30 ns.
    np.testing.assert_array_equal(frame.data, [
        [np.nan, 1, np.nan, np.nan],
        [0, np.nan, np.nan, np.nan],
        [4, 9, np.nan, 3],
        [8, 13, np.nan, 7],
        [12, np.nan, np.nan, 11],
        [np.nan, np.nan, np.nan, 15],
    ])
    assert frame.rect == (-.5, -25., 4., 60.)
    assert original == (p.amplitudes.tobytes(), p.valid_mask.tobytes())
    assert view.native_value(0., 0.) == (0, 1, 4, None)
    assert view.native_value(1., -10.) is None
    assert view.native_value(2., 0.) is None
    assert view.native_value(3., -10.) is None
    assert view.native_value(1., 35., frame) is None
    assert view.native_value(3.5, 0., frame) is None


def test_surface_render_rounds_half_sample_toward_larger_native_index():
    p = _profile()
    view = _view(p, [105.] * 4)
    frame = view.render()
    np.testing.assert_array_equal(frame.data[:, 0], [0, 4, 8, 12, np.nan])
    assert view.native_value(0., -10., frame) == (0, 0, 0, None)
    assert view.native_value(0., 0., frame) == (0, 1, 4, None)
    assert view.native_value(0., 30., frame) is None


def test_viewport_is_bounded_and_cursor_matches_each_representative_pixel():
    p = _profile()
    view = _view(p, [100., 120., 160., 110.])
    frame = view.render(((.25, 3.25), (-34., 28.)), max_samples=3, max_traces=2)
    assert frame.reduced
    assert frame.data.shape == (3, 2)
    x, y, width, height = frame.rect
    for row, col in np.ndindex(frame.data.shape):
        actual = view.native_value(
            x + (col + .2) * width / 2, y + (row + .8) * height / 3, frame,
        )
        expected = frame.data[row, col]
        if np.isnan(expected):
            assert actual is None
        else:
            j, i, raw, bottom = actual
            assert j == frame.trace_indices[col]
            assert raw == expected == p.amplitudes[i, j]
            assert bottom is None
    assert view.render(((10., 11.), (-10., 10.))) is None
    with pytest.raises(ValueError, match="pixel budget"):
        view.render(max_samples=4097)


def test_all_missing_is_blank_and_invalid_axis_is_rejected():
    p = _profile()
    view = _view(p, [np.nan] * 4)
    frame = view.render()
    assert frame.data.shape == p.shape
    assert np.isnan(frame.data).all()
    assert view.native_value(0., 0., frame) is None
    with pytest.raises(ValueError, match="uniformly increasing"):
        _view(_profile(instrument=(100., 110., 121., 130.)), [100.] * 4)


def test_large_surface_offset_does_not_allocate_the_logical_grid():
    p = _profile()
    view = _view(p, [100., 100_000_100., np.nan, 100.])
    assert view.geometry.y.count == 10_000_004
    overview = view.render(max_samples=8, max_traces=4)
    assert overview.data.shape == (8, 4)
    assert overview.reduced
    detail = view.render(((.5, 1.5), (-100_000_005., -99_999_965.)))
    np.testing.assert_array_equal(detail.data[:, 0], [1, 5, 9, 13])
