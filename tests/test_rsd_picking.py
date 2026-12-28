import numpy as np
import pytest
from echodzpro.domain import Profile,Axis,SourceIdentity
from echodzpro.domain.profile import PingDepth
from echodzpro.picking import PickingCatalog,Provenance
from echodzpro.picking.rsd import Detection,native_pick,detect_bottom,smart_segment,apply_updates
from echodzpro.projects import Project,Entry,save_project,load_project
from echodzpro.ui.session import Session
from echodzpro.readers.io import CancellationToken,Cancelled

def synthetic(mode="Traditional",variable=True):
    a=np.ones((41,7),dtype=np.uint16)*10
    a[10,0]=2000 # isolated saturated spike must not suppress a sustained echo
    for j,k in enumerate([20,20,22,22,24,24,24]):
        if j!=3:a[k:k+4,j]=100
    mask=np.ones_like(a,bool);mask[22:26,2]=False
    d=PingDepth(np.zeros(7),[4,4,4,4,4,5,4],np.full(7,41),np.full(7,3.)) if variable else None
    return Profile(source=SourceIdentity("b"*64,"rsd:20:1"),modality=mode,amplitudes=a,
        amplitude_unit="counts",record_ids=[2,5,9,16,20,50,77],valid_mask=mask,
        sample_axes=[Axis("depth",np.linspace(0,4,41),"m")],ping_depth=d)

@pytest.mark.parametrize("mode",["Traditional","ClearVu"])
def test_auto(mode):
    p=synthetic(mode); before=p.amplitudes.tobytes()
    updates=detect_bottom(p)
    c=apply_updates(PickingCatalog(p),1,updates)
    values,prov,_=c.project(1)
    np.testing.assert_allclose(values,[2,2,np.nan,np.nan,2.4,3,2.4],equal_nan=True)
    assert all(v is None or v==Provenance.AUTOMATIC for v in prov)
    assert p.amplitudes.tobytes()==before
    assert c.get(1).protected

def test_smart_native_and_gap():
    p=synthetic(variable=False)
    updates=smart_segment(p,(0,20),(6,24),config=Detection(corridor_m=.6))
    assert updates[0][1].provenance==Provenance.MANUAL
    assert updates[1][1].provenance==Provenance.SMART
    assert updates[2][1] is None and updates[3][1] is None
    assert updates[-1][1].value==pytest.approx(2.4)
    assert updates==smart_segment(p,(6,24),(0,20),config=Detection(corridor_m=.6))
    with pytest.raises(ValueError):smart_segment(p,(0,20),(6,24),max_cells=10)
    with pytest.raises(ValueError):smart_segment(p,(0,20),(0,21))

def test_manual_history_context_and_independent_channels(tmp_path):
    p=synthetic(); q=synthetic("ClearVu")
    # independent identity for second source
    q=Profile(source=SourceIdentity("b"*64,"rsd:9:4"),modality="ClearVu",amplitudes=q.amplitudes,
        amplitude_unit=q.amplitude_unit,record_ids=q.record_ids,valid_mask=q.valid_mask,
        sample_axes=q.sample_axes,ping_depth=q.ping_depth)
    s=Session();s.attach(Project([Entry.create("a",tmp_path/"a.rsd",p),Entry.create("b",tmp_path/"b.rsd",q)]))
    c=s.active.catalog
    result=s.apply_rsd_picks((native_pick(p,0,20),),expected=(p.source,1,c))
    assert result.get(1).picks[p.key_at(0)].value==2
    with pytest.raises(ValueError):s.apply_rsd_picks((),expected=(p.source,1,c))
    s.execute("add");s.apply_rsd_picks((native_pick(p,1,21),))
    assert s.active.catalog.get(2).picks
    s.execute("undo");assert not s.active.catalog.get(2).picks
    s.execute("redo");assert s.active.catalog.get(2).picks
    s.select("b");assert not s.active.catalog.get(1).picks
    s.select("a");s.select_horizon(1)
    s.apply_rsd_picks(((p.key_at(0),None),))
    assert not s.active.catalog.get(1).picks
    s.execute("undo");assert s.active.catalog.get(1).picks
    s.execute("properties",locked=True)
    with pytest.raises(ValueError):s.apply_rsd_picks(())

def test_cancel_and_progress():
    p=synthetic();t=CancellationToken()
    with pytest.raises(Cancelled):detect_bottom(p,token=t,progress=lambda d,n:t.cancel())
    seen=[];detect_bottom(p,progress=lambda d,n:seen.append((d,n)))
    assert seen[-1]==(7,7)

def test_invalid_modes_and_configuration():
    for mode in ("SideVu","Seismics"):
        p=Profile(source=SourceIdentity("a"*64,"x"),modality=mode,amplitudes=np.ones((4,2)),
                  amplitude_unit="counts",record_ids=[0,1],sample_axes=[Axis("sample_index",range(4),"1")])
        with pytest.raises(ValueError):detect_bottom(p)
        with pytest.raises(ValueError):native_pick(p,0,0)
    for kw in ({"relative":0},{"min_run":0},{"corridor_m":0},{"noise_sigma":float("nan")}):
        with pytest.raises(ValueError):Detection(**kw)

def test_native_sample_roundoff_and_mask():
    p=synthetic()
    c=PickingCatalog(p)
    for j in range(p.shape[1]):
        for i in range(p.shape[0]):
            if p.valid_mask[i,j]:
                c=apply_updates(c,1,(native_pick(p,j,i),))
    assert len(c.get(1).picks)==p.shape[1]
    with pytest.raises(ValueError):native_pick(p,2,22)

def test_missing_geometry():
    q=synthetic()
    d=PingDepth([np.nan]*7,[np.nan]*7,[41]*7,[np.nan]*7)
    p=Profile(source=q.source,modality=q.modality,amplitudes=q.amplitudes,amplitude_unit="counts",
        record_ids=q.record_ids,ping_depth=d)
    assert all(v is None for _,v in detect_bottom(p))
    with pytest.raises(ValueError):native_pick(p,0,0)

def test_persistence(tmp_path):
    from test_rsd_index import write,head,record
    from test_rsd_decode import metadata
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.readers.rsd_project import reopen_rsd
    source=write(tmp_path,head()+record(extra=metadata())+record(extra=metadata()))
    s=Session();s.attach(import_rsd(source).project)
    p=s.active.profile;s.apply_rsd_picks((native_pick(p,0,0),))
    s.execute("add");s.apply_rsd_picks((native_pick(p,1,1),))
    dest=save_project(s.project,tmp_path/"p.echo")
    reopened=reopen_rsd(dest).project.entries[0].catalog
    assert reopened.get(1).picks==s.active.catalog.get(1).picks
    assert reopened.get(2).picks==s.active.catalog.get(2).picks


def test_auto_preserves_interpreted_bottom():
    from echodzpro.picking.rsd import preserve_interpreted_bottom
    from echodzpro.picking import Pick
    p=synthetic(); c=PickingCatalog(p)
    c=c.edit_bottom([(p.key_at(0),Pick(1.2)),(p.key_at(2),Pick(1,"automatic"))])
    changes=preserve_interpreted_bottom(c,detect_bottom(p))
    after=apply_updates(c,1,changes)
    assert after.get(1).picks[p.key_at(0)].value==1.2
    assert p.key_at(2) not in after.get(1).picks
    assert after.get(1).picks[p.key_at(1)].provenance==Provenance.AUTOMATIC


@pytest.mark.parametrize("mode", ["Traditional", "ClearVu"])
def test_recorded_bottom_load_is_editable_and_preserves_existing(mode):
    from echodzpro.picking import Pick
    from echodzpro.picking.rsd import recorded_bottom_updates
    q = synthetic(mode)
    d = PingDepth(np.zeros(7), [4]*7, np.full(7, 41), [1., 1.55, 2.25, np.nan, 5., 0., 3.])
    p = Profile(source=q.source, modality=q.modality, amplitudes=q.amplitudes,
                amplitude_unit=q.amplitude_unit, record_ids=q.record_ids,
                valid_mask=q.valid_mask, ping_depth=d)
    c = PickingCatalog(p).edit_bottom([(p.key_at(0), Pick(1.2)),
                                       (p.key_at(6), Pick(2.9, Provenance.SMART))])
    original = p.amplitudes.tobytes()
    updates = recorded_bottom_updates(c)
    assert [p.position_of(k) for k, _ in updates] == [1, 5]
    assert all(v.provenance is Provenance.IMPORTED for _, v in updates)
    result = c.edit_bottom(updates)
    assert result.get(1).picks[p.key_at(0)].value == 1.2
    assert result.get(1).picks[p.key_at(6)].value == 2.9
    assert result.get(1).picks[p.key_at(1)].value == 1.55
    edited = result.edit_bottom([(p.key_at(1), Pick(1.6))])
    assert edited.get(1).picks[p.key_at(1)].provenance is Provenance.MANUAL
    assert not recorded_bottom_updates(result)
    assert p.amplitudes.tobytes() == original


def test_recorded_bottom_requires_unlocked_rsd_and_metadata():
    from echodzpro.picking.rsd import recorded_bottom_updates
    p = synthetic()
    with pytest.raises(ValueError, match="Unlock"):
        recorded_bottom_updates(PickingCatalog(p).properties(1, locked=True))
    with pytest.raises(ValueError, match="metadata"):
        recorded_bottom_updates(PickingCatalog(synthetic(variable=False)))
    with pytest.raises(TypeError):
        recorded_bottom_updates(p)


def test_recorded_bottom_persistence(tmp_path):
    from echodzpro.picking.files import load_picking, save_picking
    from echodzpro.picking.rsd import recorded_bottom_updates
    p = synthetic()
    initial = PickingCatalog(p)
    saved = initial.edit_bottom(recorded_bottom_updates(initial))
    path = tmp_path / 'instrument.epick'
    save_picking(saved, path)
    restored = load_picking(p, path)
    assert dict(restored.get(1).picks) == dict(saved.get(1).picks)
    assert all(x.provenance is Provenance.IMPORTED for x in restored.get(1).picks.values())


def _curved_recorded_profile(recorded, *, mask_gap=False):
    count=len(recorded); depths=np.arange(101)*.05
    curve=2.+.7*np.sin(np.linspace(0,np.pi,count))
    amplitudes=np.full((101,count),10,dtype=np.uint16)
    for j,value in enumerate(curve):
        k=int(round(value/.05));amplitudes[k-1:k+2,j]=[100,200,100]
    mask=np.ones_like(amplitudes,dtype=bool)
    if mask_gap:mask[:,45:48]=False
    p=Profile(source=SourceIdentity('a'*64,'rsd:1:0'),modality='Traditional',
        amplitudes=amplitudes,valid_mask=mask,record_ids=np.arange(count),amplitude_unit='counts',
        ping_depth=PingDepth(np.zeros(count),np.full(count,5.),np.full(count,101),recorded))
    return p,curve


def test_smart_recorded_guide_tracks_curved_bottom_and_preserves_gaps():
    count=101;truth=2.+.7*np.sin(np.linspace(0,np.pi,count));recorded=truth.copy()
    recorded[30:33]=np.nan;recorded[70]=4.5
    p,truth=_curved_recorded_profile(recorded,mask_gap=True)
    before=p.amplitudes.copy();updates=smart_segment(p,(0,40),(100,40),config=Detection(corridor_m=.25))
    values=np.array([pick.value if pick is not None else np.nan for _,pick in updates])
    assert abs(values[20]-truth[20])<.08 and abs(values[60]-truth[60])<.08
    assert np.isnan(values[45:48]).all() and np.isnan(values[30:33]).all()
    assert values[0]==2. and values[-1]==2. and not np.isfinite(values[70])
    np.testing.assert_equal(p.amplitudes,before)


def test_smart_ignores_recorded_bottom_when_any_anchor_disagrees():
    count=101;truth=2.+.7*np.sin(np.linspace(0,np.pi,count));bad=truth.copy();bad[0]=3.2
    p,_=_curved_recorded_profile(bad);without,_=_curved_recorded_profile(np.full(count,np.nan))
    cfg=Detection(corridor_m=.25)
    a=smart_segment(p,(0,40),(100,40),config=cfg)
    b=smart_segment(without,(0,40),(100,40),config=cfg)
    assert [(v.value if v else None) for _,v in a]==[(v.value if v else None) for _,v in b]


def test_smart_cancellation():
    from echodzpro.picking.rsd import smart_anchors
    p,_=_curved_recorded_profile(np.full(101,np.nan))
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):smart_anchors(p,[(0,40),(100,40)],check=token.check)


def test_recorded_bottom_does_not_switch_to_a_different_reflector():
    count=101;recorded=np.full(count,3.0);p,truth=_curved_recorded_profile(recorded)
    a=p.amplitudes.copy();a[59:62,:]=np.array([200,400,200],dtype=np.uint16)[:,None]
    p=Profile(source=p.source,modality=p.modality,amplitudes=a,valid_mask=p.valid_mask,
        record_ids=p.record_ids,amplitude_unit='counts',ping_depth=p.ping_depth)
    cfg=Detection(corridor_m=.25)
    result=smart_segment(p,(0,40),(100,40),config=cfg)
    values=np.array([v.value if v else np.nan for _,v in result])
    assert values[0]==2. and values[-1]==2.
    assert not np.any(values[np.isfinite(values)]>2.5)
    assert np.isnan(values[50])  # Unobserved within the manually defined corridor.


def test_recorded_bottom_does_not_fill_an_unsupported_trace():
    count=101;recorded=2.+.7*np.sin(np.linspace(0,np.pi,count));p,_=_curved_recorded_profile(recorded)
    a=p.amplitudes.copy();a[:,50]=10
    p=Profile(source=p.source,modality=p.modality,amplitudes=a,valid_mask=p.valid_mask,
        record_ids=p.record_ids,amplitude_unit='counts',ping_depth=p.ping_depth)
    result=smart_segment(p,(0,40),(100,40),config=Detection(corridor_m=.25))
    assert result[50][1] is None
