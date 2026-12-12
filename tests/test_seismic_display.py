import numpy as np
import pytest
from dataclasses import replace
from echodzpro.ui.demo import demo_project
from echodzpro.ui.seismic_display import SeismicDisplay,seismic_levels,cumulative_distance,bottom_values,cursor_text,time_factor
from echodzpro.ui.viewer import geometry,render_frame
from echodzpro.picking.catalog import Pick
from echodzpro.domain import Profile,NativeCoordinates

def entry():return demo_project()[0].entries[-1]

def test_constant_depth():
    cfg=SeismicDisplay()
    np.testing.assert_allclose(cfg.depth([0,100,300]),[0,75,225])
    assert np.isnan(cfg.depth(-1))

def test_layered_depth_and_missing():
    cfg=SeismicDisplay(bottom_id=1)
    np.testing.assert_allclose(cfg.depth([50,100,300,300],[100,100,100,np.nan]),[37.5,75,255,np.nan])
    assert np.isnan(cfg.depth(300))

def test_depth_reference_is_source_keyed():
    e=entry();p=e.profile
    h=e.catalog.edit(1,[(p.key_at(1),Pick(.5)),(p.key_at(3),Pick(1.))])
    v=bottom_values(h,SeismicDisplay(bottom_id=1))
    assert v[1]==.5 and v[3]==1 and np.isnan(v[2])
    assert bottom_values(h,SeismicDisplay(bottom_id=99)) is None

def test_symmetric_and_polarity():
    a=np.array([-10.,-2.,1.,3.,np.nan])
    cfg=SeismicDisplay(percentile=100)
    assert seismic_levels(a,cfg)==(-10.,10.)
    cfg=replace(cfg,symmetric=False)
    assert seismic_levels(a,cfg)==(-10.,3.)
    assert seismic_levels(a,replace(cfg,reverse_polarity=True))==(-3.,10.)
    assert seismic_levels(np.zeros(4),SeismicDisplay())==(-1.,1.)

def test_distance_and_geometry_preserved():
    p=entry().profile
    d,note=cumulative_distance(p)
    assert d[0]==0 and np.all(np.diff(d)>0)
    np.testing.assert_allclose(np.diff(d),np.hypot(np.diff(p.coordinates.x),np.diff(p.coordinates.y)))
    g=geometry(p)
    assert time_factor(g)==1
    raw=p.amplitudes.copy()
    f=render_frame(p,g)
    seismic_levels(f.data,SeismicDisplay(reverse_polarity=True))
    np.testing.assert_array_equal(raw,p.amplitudes)
    assert geometry(p)==g

def test_missing_distance():
    p=entry().profile
    x=p.coordinates.x.copy();x[5]=np.nan
    q=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,sample_axes=p.sample_axes,coordinates=NativeCoordinates(x,p.coordinates.y,x_unit="m",y_unit="m"))
    assert cumulative_distance(q)[0] is None

def test_cursor():
    p=entry().profile
    d,_=cumulative_distance(p)
    msg=cursor_text(p,geometry(p),1,8,2.,SeismicDisplay(),distance=d)
    assert "Trace 2" in msg and "TWT 1.000 ms" in msg and "Depth est. 0.75 m" in msg
    assert "Depth est." not in cursor_text(p,geometry(p),1,8,2.,SeismicDisplay(bottom_id=1))

@pytest.mark.parametrize("kwargs",[{"water_velocity":0},{"sediment_velocity":float("nan")},{"percentile":101},{"bottom_id":0}])
def test_validation(kwargs):
    with pytest.raises(ValueError):SeismicDisplay(**kwargs)

def test_shared_measurement():
    from echodzpro.ui.seismic_display import seismic_measure
    p=entry().profile
    cfg=SeismicDisplay()
    d,_=cumulative_distance(p)
    assert seismic_measure(p,cfg,(0,8)).value_m==.75
    assert seismic_measure(p,cfg,(0,0),(0,8)).value_m==.75
    assert seismic_measure(p,cfg,(0,0),(1,8),distance=d).value_m==pytest.approx(np.hypot(d[1],.75))
    with pytest.raises(ValueError):seismic_measure(p,cfg,(0,0),(1,8))
    with pytest.raises(ValueError):seismic_measure(p,SeismicDisplay(bottom_id=1),(0,8))

def test_vertical_only_and_two_layer_units():
    from echodzpro.ui.seismic_display import seismic_measure
    p=entry().profile
    result=seismic_measure(p,SeismicDisplay(bottom_id=1),(0,0),(1,8),
                           bottom=np.full(p.shape[1],.5),vertical_fallback=True)
    assert result.value_m==pytest.approx(.825)
    assert result.horizontal_m is None and "1.000 ms" in result.method
