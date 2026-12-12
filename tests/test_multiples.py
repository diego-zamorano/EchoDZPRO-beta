import os
import numpy as np
import pytest
from echodzpro.multiples import multiples


def test_predictions_and_masks():
    rng=np.random.default_rng(38)
    t=np.arange(1601)[:,None]*.125
    p=np.full(64,30.)
    a=rng.normal(scale=.1,size=(1601,64))
    for k in (2,3,4):
        a+=2*np.exp(-((t-k*p-.15)/.35)**2)
    raw=a.copy()
    mask=np.ones_like(a,dtype=bool)
    mask[480,12]=False
    ids=np.arange(len(p))
    ids[2:]+=100
    p[22]=np.nan
    expected,hits=multiples(a,p,.125,ids,mask=mask)
    np.testing.assert_equal(expected[7],[60.,90.,120.])
    assert np.isnan(hits[12,0]) and np.isfinite(hits[12,1:]).all()
    assert np.isnan(expected[22]).all() and np.isnan(hits[22]).all()
    assert np.isnan(hits[:2]).all()
    assert np.isfinite(hits).sum()>150
    np.testing.assert_equal(a,raw)
    shifted=multiples(a[8:],p,.125,ids,origin=1.,mask=mask[8:])
    np.testing.assert_equal(shifted[1],hits)


def test_outside_record_and_quiet():
    a=np.zeros((64,6))
    theoretical,hits=multiples(a,np.array([1,2,3,4,5,6]),.125,np.arange(6))
    assert np.isnan(theoretical[3:]).all() and np.isnan(hits).all()


def test_matlab_multiples_reference():
    from scipy.io import loadmat
    path=os.environ.get("ECHODZPRO_MULTIPLE_REFERENCE")
    if not path:pytest.skip("Supply multiples.mat from tests/reference_multiples.m")
    d=loadmat(path,simplify_cells=True)
    theory,hits=multiples(d["A"],d["p"],d["dt"],d["ids"])
    np.testing.assert_equal(theory,d["theory"])
    np.testing.assert_equal(hits,d["hits"])


@pytest.mark.parametrize("beam,sign",[(2,1),(3,-1)])
def test_bottom_location(tmp_path,beam,sign):
    import zipfile
    from echodzpro.domain import Profile,SourceIdentity,Axis,NativeCoordinates
    from echodzpro.domain.profile import PingDepth
    from echodzpro.waypoints import bottom_position,write_waypoint
    from pyproj import Geod
    p=Profile(source=SourceIdentity("a"*64,f"rsd:10:{beam}"),modality="SideVu",
        amplitudes=np.ones((11,3),dtype=np.uint16),record_ids=[40,80,120],
        amplitude_unit="counts",ping_depth=PingDepth([0.]*3,[10.]*3,[11]*3,[3.]*3),
        trace_axes=[Axis("acquisition_time",[0,1000,2000],"ms")],
        coordinates=NativeCoordinates([-.0001,0,.0001],[-45.]*3,x_unit="deg",y_unit="deg",crs="EPSG:4326"))
    lon,lat=bottom_position(p,1,5,"EPSG:4326")
    assert (lat+45)*sign>0
    assert Geod(ellps="WGS84").inv(0,-45,lon,lat)[2]==pytest.approx(4.)
    with pytest.raises(ValueError):bottom_position(p,1,2,"EPSG:4326")
    path=tmp_path/"target.kmz"
    write_waypoint(path,"target",p,1,"EPSG:4326",ground_sample=5)
    with zipfile.ZipFile(path) as z:
        xml=z.read("doc.kml")
        assert b"Estimated bottom" in xml and b"NativeSampleZeroBased" in xml
