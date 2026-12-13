"""Multiple picking contract and regression; no Qt required."""
from dataclasses import FrozenInstanceError
import numpy as np
import pytest
from echodzpro.domain import Profile, Axis, SourceIdentity, TraceKey
from echodzpro.picking import PickingCatalog, Pick, Provenance, Role, PickingDisabled

S = SourceIdentity("a"*64, "channel:1")


def profile(mode="Seismics", **kw):
    data = dict(source=S, modality=mode, amplitudes=np.arange(20).reshape(5,4),
                record_ids=[9,12,44,70], amplitude_unit="counts",
                sample_axes=[Axis("two_way_time" if mode=="Seismics" else "depth",
                                  [0,1,2,3,4], "ms" if mode=="Seismics" else "m")])
    data.update(kw)
    return Profile(**data)


@pytest.mark.parametrize("mode", ["Seismics","Traditional","ClearVu"])
def test_modalities_and_independent_horizons(mode):
    p = profile(mode); c = PickingCatalog(p); k = p.key_at(1)
    assert c.unit == ("ms" if mode=="Seismics" else "m")
    assert c.get(1).protected == (mode!="Seismics")
    d = c.add("Reflector").edit(2, [(k,Pick(1.5, "smart", .25))])
    assert d.get(2).label == "P2" and d.active_id == 2
    assert d.get(2).picks[k].provenance is Provenance.SMART
    assert not c.get(1).picks and not d.get(1).picks
    assert len(c.horizons)==1
    v, prov, u = d.project(2)
    np.testing.assert_equal(v,[np.nan,1.5,np.nan,np.nan])
    np.testing.assert_equal(u,[np.nan,.25,np.nan,np.nan])
    assert prov==(None,Provenance.SMART,None,None)


def test_sidevu_disabled():
    with pytest.raises(PickingDisabled): PickingCatalog(profile("SideVu"))


@pytest.mark.parametrize("mode", ["Traditional","ClearVu"])
def test_protected_bottom(mode):
    p=profile(mode); c=PickingCatalog(p).add()
    for op in [lambda:c.delete(1),lambda:c.clear(1),lambda:c.edit(1,[(p.key_at(0),Pick(2))]),
               lambda:c.properties(1,role=Role.HORIZON)]:
        with pytest.raises(ValueError): op()
    d=c.edit_bottom([(p.key_at(0),Pick(2,"automatic"))])
    assert d.get(1).role is Role.BATHYMETRY
    assert d.get(1).picks[p.key_at(0)].value==2
    with pytest.raises(ValueError): d.properties(1,locked=True).edit_bottom([(p.key_at(0),None)])
    assert not d.edit_bottom([(p.key_at(0),None)]).get(1).picks
    assert d.get(1).picks


def test_lock_visibility_and_revision():
    p=profile(); c=PickingCatalog(p); k=p.key_at(0)
    d=c.edit(1,[(k,Pick(2))]).add().properties(1,locked=True,visible=False,name="Bed",color="#ABCDEF")
    assert d.get(1).data_revision==1 and d.get(1).locked and not d.get(1).visible
    for op in [lambda:d.edit(1,[(k,None)]), lambda:d.clear(1),lambda:d.delete(1)]:
        with pytest.raises(ValueError): op()
    e=d.select(1); assert e.revision==d.revision
    assert e.get(1).picks[k].value==2
    f=e.properties(1,locked=False).clear(1); assert f.get(1).data_revision==2
    assert not f.get(1).picks
    assert f.delete(1).add().get(3).label=="P3"


def test_stable_projection_reorder_and_gap():
    p=profile(); k=p.key_at(2); c=PickingCatalog(p).edit(1,[(k,Pick(2.25))])
    q=p.take_traces([2,0]); v,pr,u=c.project(1,q)
    np.testing.assert_equal(v,[2.25,np.nan]); assert pr==(Provenance.MANUAL,None)
    v[:]=0; assert c.get(1).picks[k].value==2.25
    assert c.edit(1,[(k,None)]).get(1).picks=={}
    assert c.edit(1,[(k,Pick(2.25))]) is c
    assert c.edit(1,[]) is c
    assert p.amplitudes.tobytes()==np.arange(20).reshape(5,4).tobytes()


def test_immutable_and_atomic():
    p=profile(); c=PickingCatalog(p); k=p.key_at(0)
    with pytest.raises(ValueError): c.edit(1,[(k,Pick(1)),(p.key_at(1),Pick(10))])
    assert c.revision==0 and not c.get(1).picks
    with pytest.raises(ValueError): c.edit(1,[(k,Pick(1)),(k,Pick(2))])
    d=c.edit(1,[(k,Pick(1))])
    with pytest.raises(TypeError): d.get(1).picks[k]=Pick(3)
    with pytest.raises(FrozenInstanceError): d.active_id=7
    with pytest.raises(FrozenInstanceError): d.get(1).picks[k].value=3
    assert not c.get(1).picks


@pytest.mark.parametrize("value", [-1,np.nan,np.inf,True,"2",1+2j])
def test_invalid_pick(value):
    with pytest.raises((ValueError,TypeError)): Pick(value)


@pytest.mark.parametrize("kw", [{"uncertainty":-1},{"uncertainty":np.nan},{"uncertainty":True},{"provenance":"guessed"}])
def test_invalid_metadata(kw):
    with pytest.raises((ValueError,TypeError)): Pick(1,**kw)


@pytest.mark.parametrize("kw",[{"color":"red"},{"visible":1},{"locked":np.bool_(True)},{"name":""},{"id":3},{"role":"bathymetry"}])
def test_invalid_properties(kw):
    with pytest.raises((ValueError,TypeError)): PickingCatalog(profile()).properties(1,**kw)


def test_nodata_support():
    mask=np.ones((5,4),bool); mask[2,0]=False
    p=profile(valid_mask=mask); c=PickingCatalog(p); k=p.key_at(0)
    for v in [1.5,2,2.5,4.1]:
        with pytest.raises(ValueError): c.edit(1,[(k,Pick(v))])
    assert c.edit(1,[(k,Pick(3.5))]).get(1).picks[k].value==3.5
    assert c.edit(1,[(p.key_at(1),Pick(2))]).get(1).picks


def test_axis_gaps_and_descending():
    p=profile(sample_axes=[Axis("two_way_time",[4,3,np.nan,1,0],"ms")])
    c=PickingCatalog(p); k=p.key_at(0)
    with pytest.raises(ValueError): c.edit(1,[(k,Pick(2))])
    assert c.edit(1,[(k,Pick(3.5))]).get(1).picks[k].value==3.5


@pytest.mark.parametrize("mode,kind,unit,scale",[
    ("Seismics","two_way_time","s",.001),
    ("Seismics","two_way_time","us",1000),
    ("Traditional","depth","km",.001),
    ("ClearVu","depth","ft",1/.3048)])
def test_unit_conversion(mode,kind,unit,scale):
    p=profile(mode,sample_axes=[Axis(kind,np.arange(5)*scale,unit)])
    c=PickingCatalog(p).add()
    d=c.edit(2,[(p.key_at(0),Pick(2.5))])
    assert d.project(2)[0][0]==2.5


@pytest.mark.parametrize("axes",[[],[Axis("sample_index",np.arange(5),"1")],[Axis("two_way_time",[np.nan]*5,"ms")],[Axis("two_way_time",[-2,-1,0,1,2],"ms")]])
def test_missing_or_bad_axis(axes):
    with pytest.raises(ValueError): PickingCatalog(profile(sample_axes=axes))


def test_incompatible_context():
    p=profile(); c=PickingCatalog(p)
    for q in [profile(source=SourceIdentity(S.sha256,"channel:2")), profile("Traditional"),
              profile(record_ids=[9,12,44,71]),profile(sample_axes=[Axis("two_way_time",[0,1,2,3,5],"ms")]),
              profile(sample_axes=[Axis("two_way_time",range(5),"ms","other reference")])]:
        with pytest.raises(ValueError): c.project(1,q)
    with pytest.raises(ValueError): c.edit(1,[(TraceKey(S,999),Pick(1))])
    with pytest.raises(ValueError): c.edit(1,[(TraceKey(SourceIdentity("b"*64,"channel:1"),9),Pick(1))])
    with pytest.raises(TypeError): c.edit(1,[(0,Pick(1))])


def test_seismic_p1_not_bathymetry():
    p=profile(); c=PickingCatalog(p)
    with pytest.raises(ValueError): c.edit_bottom([(p.key_at(0),Pick(1))])
    with pytest.raises(ValueError): c.delete(1)
    assert c.add().delete(1).active_id==2


def test_large_batch():
    p=Profile(source=S,modality="Seismics",amplitudes=np.ones((16,20000),np.int16),
              record_ids=np.arange(20000)*2,amplitude_unit="counts",
              sample_axes=[Axis("two_way_time",np.arange(16),"ms")])
    c=PickingCatalog(p).add()
    d=c.edit(2,((p.key_at(i),Pick(4.5)) for i in range(0,20000,2)))
    v,_,_=d.project(2)
    assert np.all(v[::2]==4.5) and np.isnan(v[1::2]).all()
    assert not c.get(2).picks and d.profile is p

@pytest.mark.parametrize("mode", ["Seismics", "Traditional", "ClearVu"])
def test_single_horizon_append(mode,tmp_path):
    from echodzpro.picking.files import save_picking,load_picking
    p=profile(mode)
    base=PickingCatalog(p)
    c=base.add("Layer B").edit(2,[(p.key_at(2),Pick(1.5,Provenance.MANUAL))])
    c=c.properties(2,color="#ff0011",locked=True,visible=False)
    path=tmp_path/"single.epick"
    save_picking(c,path,horizon_id=2)
    result=load_picking(p,path,current=c)
    assert result.horizons[:2]==c.horizons
    assert result.active_id==3 and result.next_id==4
    h=result.get(3)
    assert h.picks==c.get(2).picks and h.locked and not h.visible
    assert h.name=="Layer B" and h.color not in {old.color for old in c.horizons}
    with pytest.raises(ValueError):
        load_picking(profile(mode,record_ids=[9,12,44,71]),path)


def test_single_bottom_protection(tmp_path):
    from echodzpro.picking.files import save_picking,load_picking
    p=profile("Traditional")
    base=PickingCatalog(p)
    c=base.edit_bottom([(p.key_at(1),Pick(1.,Provenance.MANUAL))])
    path=tmp_path/"bottom.epick"
    save_picking(c,path,horizon_id=1)
    restored=load_picking(p,path,current=base.add())
    assert restored.get(1)==c.get(1) and restored.get(1).protected
    for dest in (c,base.properties(1,locked=True)):
        with pytest.raises(ValueError):
            load_picking(p,path,current=dest)
