import numpy as np
import pytest
from echodzpro.domain import Profile, Axis, SourceIdentity
from echodzpro.picking import PickingCatalog, Provenance
from echodzpro.picking.rsd import manual_segment, smart_anchors, apply_updates, Detection

def profile(values, mask=None):
    return Profile(source=SourceIdentity("f"*64,"test:smooth"),modality="Traditional",
        amplitudes=values, amplitude_unit="counts", record_ids=np.arange(values.shape[1])*10,
        valid_mask=mask,sample_axes=[Axis("depth",np.arange(values.shape[0])*.05,"m")])

def test_manual_shape_preserving_and_exact_anchors():
    p=profile(np.ones((101,41)))
    anchors=[(0,20),(20,50),(40,30)]
    updates=manual_segment(p,anchors)
    c=apply_updates(PickingCatalog(p),1,updates)
    y,prov,_=c.project(1)
    np.testing.assert_allclose(y[[0,20,40]],[1,2.5,1.5])
    assert np.all(np.diff(y[:21])>=0) and np.all(np.diff(y[20:])<=0)
    np.testing.assert_allclose(y,np.interp(np.arange(41),[0,20,40],[1,2.5,1.5]))
    assert prov[1]==Provenance.INTERPOLATED and prov[20]==Provenance.MANUAL
    assert updates==manual_segment(p,anchors[::-1])

def test_manual_no_extrapolation_and_missing_support():
    a=np.ones((101,41)); mask=np.ones_like(a,bool); mask[:,15]=False
    p=profile(a,mask)
    updates=manual_segment(p,[(5,20),(30,20),(30,40)])
    assert len(updates)==26 and updates[10][1] is None
    assert updates[0][0]==p.key_at(5) and updates[-1][0]==p.key_at(30)
    assert updates[-1][1].value==2.
    c=apply_updates(PickingCatalog(p),1,updates)
    y,_,_=c.project(1)
    assert np.isnan(y[:5]).all() and np.isnan(y[31:]).all()
    with pytest.raises(ValueError):manual_segment(p,[(5,20),(30,40)],max_traces=10)

def test_smart_smoothing_on_curved_reflector():
    n=91; x=np.arange(n); true=2+.2*np.sin(x*np.pi/90)
    rng=np.random.default_rng(7); a=10+rng.uniform(0,2,(101,n))
    d=np.arange(101)*.05
    for j in x:
        k=int(round(true[j]/.05))+int(rng.integers(-1,2))
        a[:,j]+=90*np.exp(-((d-d[k])/.045)**2)
    a[:,43:46]=10
    p=profile(a)
    anchors=[(0,40),(45-5,44),(90,40)]
    cfg=Detection(corridor_m=.35,smooth_traces=21)
    out=smart_anchors(p,anchors,config=cfg)
    c=apply_updates(PickingCatalog(p),1,out); y,pr,_=c.project(1)
    assert np.isnan(y[43:46]).all()
    np.testing.assert_allclose(y[[0,40,90]],[2,2.2,2])
    ok=np.isfinite(y)
    assert np.median(abs(y[ok]-true[ok]))<.04
    assert np.max(abs(y[ok]-true[ok]))<.13
    assert np.sum(ok)==88
    assert out==smart_anchors(p,anchors[::-1],config=cfg)
    assert not p.amplitudes.flags.writeable

def test_smart_anchor_contrast_rejects_weak_traces():
    a=np.ones((101,20))*10
    a[40,:]=110; a[40,8:12]=11
    p=profile(a)
    out=smart_anchors(p,[(0,40),(19,40)],config=Detection(corridor_m=.4))
    assert all(out[j][1] is None for j in range(8,12))
    assert all(out[j][1] is not None for j in [0,1,7,12,19])
    with pytest.raises(ValueError,match="contrast"):
        smart_anchors(profile(np.ones((101,20))),[(0,40),(19,40)])


def test_manual_rsd_bottom_uses_clock_and_secondary_uses_position():
    p=profile(np.ones((101,3)))
    p=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,
              record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,
              sample_axes=p.sample_axes,trace_axes=[Axis("acquisition_time",[0,1,4],"ms")])
    anchors=[(0,20),(2,60)]
    assert manual_segment(p,anchors,bottom=True)[1][1].value==1.5
    assert manual_segment(p,anchors)[1][1].value==2.
