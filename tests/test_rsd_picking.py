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
