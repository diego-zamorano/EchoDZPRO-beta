import numpy as np
import pytest
from echodzpro.domain import Profile, SourceIdentity, NativeCoordinates
from echodzpro.georeference import native_track, geographic_track

def profile(coords):
    return Profile(source=SourceIdentity("a"*64,"test"),modality="Seismics",
                   amplitudes=np.ones((2,3)),record_ids=[10,20,30],amplitude_unit="counts",coordinates=coords)

def test_native_no_crs():
    c=NativeCoordinates([100,np.nan,200],[10,20,30],x_unit="m",y_unit="m")
    p=profile(c);t=native_track(p)
    assert t.reference=="Native XY — CRS unknown"
    np.testing.assert_equal(t.y,[10,np.nan,30])
    np.testing.assert_equal(t.positions,[0,1,2])
    assert np.isfinite(c.y).all()
    with pytest.raises(ValueError,match="unknown"):geographic_track(p)

def test_missing():
    assert native_track(profile(None)) is None
    assert native_track(profile(NativeCoordinates([np.nan]*3,[1,2,3],x_unit="m",y_unit="m"))) is None

def test_wgs84():
    p=profile(NativeCoordinates([-70,np.nan,-71],[-33,-34,-35],x_unit="deg",y_unit="deg",crs="EPSG:4326"))
    t=geographic_track(p)
    np.testing.assert_allclose(t.x,[-70,np.nan,-71]);np.testing.assert_allclose(t.y,[-33,np.nan,-35])
    assert t.reference=="EPSG:4326"

def test_utm_known():
    p=profile(NativeCoordinates([500000,500000,500000],[10000000,9000000,8000000],x_unit="m",y_unit="m",crs="EPSG:32719"))
    t=geographic_track(p)
    np.testing.assert_allclose(t.x,[-69]*3,atol=1e-8)
    np.testing.assert_allclose(t.y,[0,-9.04656246,-18.08870894],atol=1e-6)

@pytest.mark.parametrize("crs,unit,x,y",[("EPSG:4326","m",0,0),("EPSG:4326","deg",0,100),("EPSG:4326","deg",200,0),("EPSG:4978","m",1,2)])
def test_invalid(crs,unit,x,y):
    p=profile(NativeCoordinates([x]*3,[y]*3,x_unit=unit,y_unit=unit,crs=crs))
    with pytest.raises(ValueError):geographic_track(p)

def test_reordered():
    p=profile(NativeCoordinates([1,2,3],[4,5,6],x_unit="m",y_unit="m"))
    t=native_track(p.take_traces([2,0]))
    np.testing.assert_equal(t.x,[3,1])
