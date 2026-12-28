import numpy as np
import pytest
from types import SimpleNamespace
from pyproj import Geod
from echodzpro.domain import NativeCoordinates
from echodzpro.gains import profile_distance


def test_single_geodesic_pair_preserves_vector_results_without_deprecation():
    import warnings
    from echodzpro.distances import geodesic_inverse
    geod=Geod(ellps='WGS84')
    args=([-73.],[-50.],[-72.999],[-50.])
    with warnings.catch_warnings():
        warnings.simplefilter('error',DeprecationWarning)
        result=geodesic_inverse(geod,*args)
    expected=geod.inv(-73.,-50.,-72.999,-50.)
    for actual, value in zip(result, expected, strict=True):
        assert actual.shape==(1,)
        np.testing.assert_allclose(actual,[value],rtol=0,atol=1e-10)


def test_explicit_geographic_reference_and_missing_gps():
    c=NativeCoordinates([-73.,-72.999,-72.998],[-50.,-50.,-50.],x_unit='deg',y_unit='deg')
    p=SimpleNamespace(shape=(2,3),trace_axes=(),coordinates=c)
    with pytest.raises(ValueError):profile_distance(p)
    d=profile_distance(p,'EPSG:4326')
    _,_,step=Geod(ellps='WGS84').inv(-73.,-50.,-72.999,-50.)
    np.testing.assert_allclose(d,[0,step,2*step],rtol=1e-9)
    p.coordinates=NativeCoordinates([-73.,np.nan,-72.998],[-50.,np.nan,-50.],x_unit='deg',y_unit='deg')
    with pytest.raises(ValueError):profile_distance(p,'EPSG:4326')


def test_reference_units_must_match():
    c=NativeCoordinates([-73.,-72.999],[-50.,-50.],x_unit='deg',y_unit='deg')
    p=SimpleNamespace(shape=(2,2),trace_axes=(),coordinates=c)
    with pytest.raises(ValueError,match='geographic'):profile_distance(p,'EPSG:32718')
    p.coordinates=NativeCoordinates([500000.,500001.],[5500000.,5500000.],x_unit='m',y_unit='m')
    np.testing.assert_allclose(profile_distance(p,'EPSG:32718'),[0,1])
    with pytest.raises(ValueError,match='projected'):profile_distance(p,'EPSG:4326')


def test_referenced_gain_recipe_roundtrip():
    from echodzpro.processing import Stack,Operation
    from test_segy_delay_model import profile
    c=NativeCoordinates([-73.,-72.999,-72.998],[-50.,-50.,-50.],x_unit='deg',y_unit='deg')
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,coordinates=c)
    stack=Stack().add(Operation.REFERENCED_DISTANCE,(-3,4326))
    stack.validate_profile(p)
    assert Stack.load(stack.dump())==stack
    d=stack.distance(p)
    result=stack.evaluate(p.amplitudes,p.valid_mask,fs=1000,distance=d,profile=p)
    np.testing.assert_allclose(result[p.valid_mask],np.broadcast_to(10**(-3*d/100/20),p.shape)[p.valid_mask],rtol=1e-6)
