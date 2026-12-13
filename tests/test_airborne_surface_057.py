from dataclasses import FrozenInstanceError

import numpy as np
import pytest

from echodzpro.airborne_surface import (
    SurfaceReference, instrument_to_surface_time, surface_to_instrument_time,
)
from echodzpro.domain import SourceIdentity, TraceKey


SOURCE = SourceIdentity("1" * 64, "air:ad1")
KEYS = tuple(TraceKey(SOURCE, record) for record in (20, 3, 15))


def test_signed_surface_transform_roundtrips_instrument_times_per_trace():
    # The two observed surface arrivals occur at different sample times.
    reference = SurfaceReference(KEYS, [110.25, np.nan, 132.5])
    original = np.array([[100., 100., 100.], [110.25, 110.25, 132.5], [130.5, 130.5, np.nan]])
    before = original.tobytes()
    relative = instrument_to_surface_time(reference, KEYS, original)
    np.testing.assert_array_equal(relative, [[-10.25, np.nan, -32.5],
                                            [0., np.nan, 0.], [20.25, np.nan, np.nan]])
    restored = surface_to_instrument_time(reference, KEYS, relative)
    np.testing.assert_array_equal(restored, [[100., np.nan, 100.],
                                            [110.25, np.nan, 132.5], [130.5, np.nan, np.nan]])
    assert original.tobytes() == before


def test_reference_is_immutable_and_reorders_by_original_record_key():
    picks = np.array([10., np.nan, 35.])
    keys = list(KEYS)
    reference = SurfaceReference(keys, picks)
    picks[:] = 99.
    keys.reverse()
    np.testing.assert_array_equal(reference.surface_ns, [10., np.nan, 35.])
    assert reference.trace_keys == KEYS
    with pytest.raises(ValueError):
        reference.surface_ns.setflags(write=True)
    with pytest.raises(FrozenInstanceError):
        reference.trace_keys = tuple(keys)
    selection = (KEYS[2], KEYS[0])
    offsets = instrument_to_surface_time(reference, selection, [20., 20.])
    np.testing.assert_array_equal(offsets, [-15., 10.])
    np.testing.assert_array_equal(surface_to_instrument_time(reference, selection, offsets), [20., 20.])


@pytest.mark.parametrize("picks", [
    [1., 2.], [[1., 2., 3.]], [1., np.inf, 3.], [1., -np.inf, 3.],
    [1., "2", 3.], [1., 2j, 3.], np.ma.array([1., 2., 3.], mask=[0, 1, 0]),
])
def test_surface_requires_one_explicit_real_time_or_nan_per_trace(picks):
    with pytest.raises(ValueError):
        SurfaceReference(KEYS, picks)


def test_rejects_duplicate_keys_foreign_sources_and_shape_mismatches():
    other_channel = TraceKey(SourceIdentity(SOURCE.sha256, "air:ad2"), KEYS[0].record)
    other_source = TraceKey(SourceIdentity("2" * 64, SOURCE.stream), KEYS[0].record)
    absent_record = TraceKey(SOURCE, 200)
    for invalid_keys in ((), (KEYS[0], KEYS[0]), (KEYS[0], other_channel), (KEYS[0], other_source), (20, 3)):
        with pytest.raises(ValueError):
            SurfaceReference(invalid_keys, [1., 2.])
    reference = SurfaceReference(KEYS, [1., 2., 3.])
    for convert in (instrument_to_surface_time, surface_to_instrument_time):
        for invalid_key in (other_channel, other_source, absent_record):
            with pytest.raises(ValueError, match="belong"):
                convert(reference, (invalid_key,), [1.])
        with pytest.raises(ValueError, match="dimension"):
            convert(reference, KEYS, [[1.], [2.], [3.]])
        with pytest.raises(ValueError, match="finite"):
            convert(reference, KEYS, [1., 2., np.inf])
