import numpy as np
import pytest
from echodzpro.airborne_geometry import AirReference, surface_relative_time, nadir_surface_elevation


def test_surface_relative_time():
    result=surface_relative_time([1100.,1200.,900.,np.nan],[1000.,np.nan,1000.,1000.])
    np.testing.assert_allclose(result,[100.,np.nan,np.nan,np.nan],equal_nan=True)


def test_nadir_geometry_with_explicit_time_zero():
    # 1000 ns in air at 0.3 m/ns gives 150 m antenna clearance.
    actual=nadir_surface_elevation([1200.,1300.,1400.],[1100.,100.,np.nan],100.,.3)
    np.testing.assert_allclose(actual,[1050.,1300.,np.nan],equal_nan=True)
    for speed in (0.,-1.,np.nan,np.inf):
        with pytest.raises(ValueError):
            nadir_surface_elevation(1200.,1100.,100.,speed)


def test_explicit_reference_roundtrip_and_invalid():
    reference=AirReference(100.,.3,"WGS 84 ellipsoidal height")
    restored=AirReference.load(reference.dump())
    assert restored==reference
    assert restored.surface_elevation(1200.,1100.)==1050.
    for values in ((0.,.3,""),(np.nan,.3,"datum"),(0.,0.,"datum")):
        with pytest.raises(ValueError):
            AirReference(*values)
    with pytest.raises(ValueError):
        AirReference.load({"time_zero_ns":0})
    for zero,speed in (([100.],.3),(100.,[.3]),(True,.3),(100.,True)):
        with pytest.raises(ValueError):
            AirReference(zero,speed,"datum")
