import math
import numpy as np
import pytest
from echodzpro.domain import Profile, SourceIdentity, NativeCoordinates, Axis
from echodzpro.domain.profile import PingDepth
from echodzpro.measurements import endpoint, point_depth, measure_ab, shadow_height, Endpoint

def profile(mode="Traditional",beam=1,coords=True,bottom=(3.,3.,3.),missing=False):
    return Profile(source=SourceIdentity("a"*64,f"rsd:10:{beam}"),modality=mode,
        amplitudes=np.ones((11,3),dtype=np.uint16),record_ids=[40,80,120],
        amplitude_unit="counts",ping_depth=PingDepth([0.,0.,np.nan if missing else 0.],
        [10.,10.,np.nan if missing else 10.],[11]*3,bottom),
        trace_axes=[Axis("acquisition_time",[0,1000,2000],"ms")],
        coordinates=NativeCoordinates([0,4,8],[0,0,0],x_unit="m",y_unit="m") if coords else None)

@pytest.mark.parametrize("mode",["Traditional","ClearVu"])
def test_downward(mode):
    p=profile(mode,coords=True)
    a,b=endpoint(p,0,2),endpoint(p,1,5)
    assert a.key.record==40
    assert point_depth(p,a).value_m==2
    r=measure_ab(p,a,b)
    assert (r.horizontal_m,r.vertical_m,r.value_m)==(4,3,5)
    assert not p.amplitudes.flags.writeable

def test_same_ping_without_gps():
    p=profile(coords=False)
    assert measure_ab(p,endpoint(p,0,2),endpoint(p,0,5)).value_m==3
    with pytest.raises(ValueError,match="coordinates"):measure_ab(p,endpoint(p,0,2),endpoint(p,1,5))

@pytest.mark.parametrize("beam",[2,3])
def test_side_ground_and_shadow(beam):
    p=profile("SideVu",beam)
    a,b=endpoint(p,0,5),endpoint(p,0,10)
    assert shadow_height(p,a,b).value_m==1.5
    assert measure_ab(p,a,b).value_m==pytest.approx(math.sqrt(91)-4)
    assert measure_ab(p,a,endpoint(p,1,5)).value_m==pytest.approx(4)
    with pytest.raises(ValueError,match="not point depth"):point_depth(p,a)
    with pytest.raises(ValueError,match="same SideVu ping"):shadow_height(p,a,endpoint(p,1,10))

def test_invalid_shadow_and_water():
    p=profile("SideVu",2)
    with pytest.raises(ValueError):shadow_height(p,endpoint(p,0,6),endpoint(p,0,5))
    with pytest.raises(ValueError):measure_ab(p,endpoint(p,0,2),endpoint(p,0,5))
    p=profile("SideVu",2,bottom=(np.nan,3,3))
    with pytest.raises(ValueError):shadow_height(p,endpoint(p,0,5),endpoint(p,0,10))

def test_missing_and_forged():
    p=profile(missing=True)
    with pytest.raises(ValueError):endpoint(p,2,0)
    a=endpoint(p,0,2)
    with pytest.raises(ValueError):point_depth(p,Endpoint(a.key,a.sample,7))
    with pytest.raises(ValueError):endpoint(p,0,11)

def test_reordered_identity():
    p=profile(); a,b=endpoint(p,0,2),endpoint(p,1,5)
    assert measure_ab(p.take_traces([1,0]),a,b).value_m==5

def test_explicit_depth_axis_and_distance_units():
    p=Profile(source=SourceIdentity("b"*64,"depth"),modality="ClearVu",
        amplitudes=np.ones((2,2)),record_ids=[1,2],amplitude_unit="counts",
        sample_axes=[Axis("depth",[0,10],"ft")],trace_axes=[Axis("distance",[0,.004],"km")])
    a,b=endpoint(p,0,0),endpoint(p,1,1)
    assert point_depth(p,b).value_m==pytest.approx(3.048)
    assert measure_ab(p,a,b).value_m==pytest.approx(math.hypot(4,3.048))

def test_gps_approximation_dateline():
    p=Profile(source=SourceIdentity("b"*64,"depth"),modality="Traditional",
        amplitudes=np.ones((2,2)),record_ids=[1,2],amplitude_unit="counts",
        sample_axes=[Axis("depth",[0,1],"m")],
        coordinates=NativeCoordinates([179.999,-179.999],[0,0],x_unit="deg",y_unit="deg"))
    r=measure_ab(p,endpoint(p,0,0),endpoint(p,1,0))
    assert r.value_m==pytest.approx(222.39016,rel=1e-5)
    assert "datum not assigned" in r.method and p.coordinates.crs is None

def test_side_missing_heading():
    p=profile("SideVu",2,coords=False)
    assert measure_ab(p,endpoint(p,0,5),endpoint(p,0,10)).value_m>0
    with pytest.raises(ValueError):measure_ab(p,endpoint(p,0,5),endpoint(p,1,5))
