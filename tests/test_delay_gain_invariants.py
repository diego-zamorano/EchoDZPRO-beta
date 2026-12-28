import numpy as np
from echodzpro import gains
from echodzpro.processing import Stack
from test_segy_delay_model import profile
import pytest


def test_normalize_ignores_padding_and_preserves_mask():
    values=np.array([[np.nan,2.],[3.,4.],[4.,np.nan],[np.nan,np.nan]])
    result=gains.apply('Trace normalize',(10.,20.),1000,values)
    np.testing.assert_array_equal(np.isnan(result),np.isnan(values))
    for j in range(2):
        valid=np.isfinite(values[:,j]);reference=values[valid,j]
        expected=reference*min(20,10/np.sqrt(np.mean(reference**2)))
        np.testing.assert_allclose(result[valid,j],expected,rtol=1e-6)


def test_distance_gain_does_not_depend_on_time_padding():
    values=np.array([[np.nan,2.],[3.,4.],[4.,np.nan]])
    result=gains.apply('X-distance decay(db)',(-3.,),1000,values,distance=[0.,100.])
    np.testing.assert_array_equal(np.isnan(result),np.isnan(values))
    np.testing.assert_allclose(result[:,0],values[:,0],equal_nan=True)
    np.testing.assert_allclose(result[:,1],values[:,1]*10**(-3/20),rtol=1e-6,equal_nan=True)


def test_variable_delay_stack_and_missing_gps():
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5)
    Stack().add('Trace normalize',(10.,20.)).validate_profile(p)
    with pytest.raises(ValueError,match='distance'):
        Stack().add(gains.HORIZONTAL,(-3.,)).validate_profile(p)


def test_agc_uses_native_segments_and_bounds_window():
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5)
    x=np.full(p.shape,np.nan)
    x[0:5,0]=[1,2,3,4,5]
    x[2:7,1]=[1,2,3,4,5]
    x[4:9,2]=[1,2,3,4,5]
    stack=Stack().add('AGC-Gain',(3.,10.))
    stack.validate_profile(p)
    out=stack.evaluate(x,p.valid_mask,fs=1000,profile=p)
    ref=np.array([1.,2.,3.,4.,5.])
    rms=np.array([np.sqrt(np.mean(ref[max(0,i-1):min(5,i+2)]**2)) for i in range(5)])
    expected=ref*np.minimum(10.,np.median(rms)/np.maximum(rms,1e-6))
    for j,start in enumerate((0,2,4)):
        np.testing.assert_allclose(out[start:start+5,j],expected,rtol=1e-6)
    np.testing.assert_array_equal(np.isnan(out),~p.valid_mask)
    with pytest.raises(ValueError):
        Stack().add('AGC-Gain',(5.,10.)).validate_profile(p)
