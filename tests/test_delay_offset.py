import numpy as np
from echodzpro.processing import Stack, Operation
from test_segy_delay_model import profile


def test_constant_offset_preserves_mask_and_native_samples():
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5)
    original=p.amplitudes.copy()
    stack=Stack().add(Operation.OFFSET,2.5)
    stack.validate_profile(p)
    out=stack.evaluate(p.amplitudes,p.valid_mask,profile=p)
    np.testing.assert_array_equal(np.isnan(out),~p.valid_mask)
    np.testing.assert_allclose(out[p.valid_mask],original[p.valid_mask]+2.5)
    np.testing.assert_array_equal(p.amplitudes,original)


def test_scalar_gain_preserves_mask_and_native_samples():
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5)
    original=p.amplitudes.copy()
    stack=Stack().add(Operation.GAIN,2.5)
    stack.validate_profile(p)
    out=stack.evaluate(p.amplitudes,p.valid_mask,profile=p)
    np.testing.assert_array_equal(np.isnan(out),~p.valid_mask)
    np.testing.assert_allclose(out[p.valid_mask],original[p.valid_mask]*2.5)
    np.testing.assert_array_equal(p.amplitudes,original)
