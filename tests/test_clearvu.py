"""ClearVu and mixed-mode import regression."""
import numpy as np
import pytest
from test_rsd_index import record,write,head,v,u
from test_rsd_decode import header,metadata
from echodzpro.readers.traditional import import_rsd,import_traditional
from echodzpro.readers import CancellationToken,Cancelled,BudgetExceeded,UnsupportedFormat
from echodzpro.ui.viewer import geometry,render_frame,native_value
from echodzpro.ui.session import Session,ChannelInfo
from echodzpro.projects.storage import fingerprint
from echodzpro.picking import Pick

def test_clearvu_only(tmp_path):
    p=write(tmp_path,header()+record(21,4,ns=4,extra=metadata())+
            record(21,4,ns=3,tick=5,extra=[(3,v(4000)),(4,v(16000))]))
    result=import_rsd(p)
    assert not result.unavailable and result.frequencies[0][1]==(45000,55000)
    e=result.project.entries[0]; q=e.profile
    assert str(q.modality)=="ClearVu" and q.source.stream=="rsd:21:4"
    np.testing.assert_equal(q.amplitudes[:,0],[256,770,1284,1798])
    np.testing.assert_equal(q.ping_depth.start,[.5,2])
    np.testing.assert_equal(q.ping_depth.end,[5,8])
    assert q.coordinates.x[0]==-90 and q.coordinates.y[0]==-45
    g=geometry(q)
    assert g.y.label=="Acoustic range (m)" and not g.side
    assert native_value(q,g,0,.5)==(0,0,256,2.)
    assert np.isnan(render_frame(q,g).data[-1,0])
    assert not q.amplitudes.flags.writeable
    with pytest.raises(UnsupportedFormat):import_traditional(p)

def test_mixed_channels_independent(tmp_path):
    p=write(tmp_path,header()+record(20,1,extra=metadata())+
            record(20,4,extra=metadata())+record(21,4,extra=metadata())+
            record(9,4,width=3)+record(11,2))
    raw=p.read_bytes()
    r=import_rsd(p)
    assert len(r.project.entries)==4 and len(r.unavailable)==1
    assert {e.profile.source.stream for e in r.project.entries}=={"rsd:20:1","rsd:20:4","rsd:21:4","rsd:11:2"}
    a,b,c=[e for e in r.project.entries if str(e.profile.modality)!="SideVu"]
    session=Session();session.attach(r.project,metadata=[ChannelInfo(a.profile.source,200),
         ChannelInfo(b.profile.source,200),ChannelInfo(c.profile.source,frequency_band_khz=(45,55))])
    assert session.compact_label(b)=="ClearVu — 200 kHz"
    assert session.compact_label(c)=="ClearVu — 45–55 kHz"
    session.select(b.id);session.execute("add")
    assert len(session.active.catalog.horizons)==2
    session.select(a.id);assert len(session.active.catalog.horizons)==1
    session.select(c.id);assert len(session.active.catalog.horizons)==1
    assert p.read_bytes()==raw

def test_duplicate_clearvu_label(tmp_path):
    r=import_rsd(write(tmp_path,head()+record(8,4)+record(9,4)))
    session=Session();session.attach(r.project)
    labels=[session.compact_label(e) for e in session.entries]
    assert len(set(labels))==2 and all("ClearVu" in x for x in labels)

def test_missing_metadata_and_picking(tmp_path):
    q=import_rsd(write(tmp_path,head()+record(9,4,extra=metadata())+record(9,4))).project.entries[0]
    g=geometry(q.profile)
    assert np.isnan(render_frame(q.profile,g).data[:,1]).all()
    assert q.catalog.add().edit(2,[(q.profile.key_at(0),Pick(2))]).project(2,q.profile)[0][0]==2
    with pytest.raises(ValueError):q.catalog.add().edit(2,[(q.profile.key_at(1),Pick(2))])

def test_mixed_budget_cancel(tmp_path):
    p=write(tmp_path,head()+record(20,1)+record(9,4))
    with pytest.raises(BudgetExceeded):import_rsd(p,max_profile_bytes=700)
    token=CancellationToken()
    def progress(stage,d,t):
        if stage.startswith("Decoding ClearVu"):token.cancel()
    with pytest.raises(Cancelled):import_rsd(p,token=token,progress=progress)

def test_clearvu_project_roundtrip(tmp_path):
    from echodzpro.projects import save_project,load_project
    p=write(tmp_path,head()+record(9,4,extra=metadata()))
    project=import_rsd(p).project
    saved=save_project(project,tmp_path/"clearvu.echo")
    restored=load_project(saved,lambda path,sid,mode:next(e.profile for e in import_rsd(path).project.entries if e.profile.source==sid))
    assert fingerprint(restored.entries[0].profile)==fingerprint(project.entries[0].profile)
