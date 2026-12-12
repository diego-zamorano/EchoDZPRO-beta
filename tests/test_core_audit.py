"""Cross-module audit with actual on-disk synthetic source and cancellation."""
import hashlib
import json
import numpy as np
import pytest
from echodzpro.domain import Axis, Profile, SourceIdentity, NativeCoordinates
from echodzpro.picking import Pick
from echodzpro.projects import Entry, Project, save_project, load_project, ProjectError
from echodzpro.readers import (ByteSource, default_registry, Format, CancellationToken,
                               Cancelled, SourceCache, CacheCorrupt, Limits)
from echodzpro.ui.session import Session, ChannelInfo
from echodzpro.ui.viewer import geometry, render_frame, navigate
from echodzpro.georeference import native_track
from echodzpro.projects import storage

def fixture_loader(path, sid, modality):
    # Synthetic test-only decoder of a real disk fixture, not production Bubbles.
    lines=path.read_text().splitlines()
    rate=float(lines[0].split()[1])
    data=np.stack([np.frombuffer(bytes.fromhex(line.split("0x")[1]),dtype=">i4") >> 16
                   for line in lines[1:]],axis=1)
    ns,nt=data.shape
    mask=np.ones(data.shape,dtype=bool)
    mask[2,1]=False
    return Profile(source=sid,modality=modality,amplitudes=data,record_ids=np.arange(nt),
                   amplitude_unit="counts",valid_mask=mask,
                   sample_axes=[Axis("two_way_time",np.arange(ns)*1000/rate,"ms")],
                   coordinates=NativeCoordinates(np.arange(nt),np.arange(nt)*2,
                                                 x_unit="m",y_unit="m"))

@pytest.fixture
def survey(tmp_path):
    a=np.arange(64,dtype=np.int32).reshape(8,8)
    path=tmp_path/"fixture.txt"
    path.write_text("SAMPLERATE 1000\n"+"".join("TRAZA 0x"+(a[:,i]<<16).astype(">i4").tobytes().hex()+"\n" for i in range(8)))
    sid=SourceIdentity(ByteSource(path).sha256(),"synthetic")
    p=fixture_loader(path,sid,"Seismics")
    return path,Project([Entry.create("a",path,p)])

def test_full_workflow(tmp_path,survey):
    path,project=survey
    original=path.read_bytes()
    source=ByteSource(path)
    assert default_registry().detect(source).format is Format.BUBBLES_TXT
    cache=SourceCache(tmp_path/"cache",Limits(reserve_bytes=0))
    assert cache.store(source).sha256()==source.sha256()
    s=Session();s.attach(project)
    p=s.active.profile
    g=geometry(p);v=navigate(g,g.bounds,zoom=(2,2))
    baseline=render_frame(p,g,v).data.copy()
    s.execute("add")
    h=project.history()
    h.apply("Interpret",lambda c:c.edit(2,[(p.key_at(0),Pick(1)),(p.key_at(3),Pick(3))]))
    expected=h.current.project(2)[0]
    h.undo();assert np.isnan(h.current.project(2)[0]).all()
    h.redo()
    ph=project.processing_history()
    stack=ph.apply(lambda st:st.add("Gain",2).add("Offset",3))
    np.testing.assert_equal(render_frame(p,g,v,processing=stack).data,baseline*2+3)
    assert ph.undo().layers==()
    assert ph.redo()==stack
    assert native_track(p) is not None
    dst=save_project(project,tmp_path/"survey.echo")
    result=load_project(dst,fixture_loader)
    np.testing.assert_equal(result.history().current.project(2)[0],expected)
    q=result.entries[0].profile
    np.testing.assert_equal(render_frame(q,geometry(q),v,processing=result.entries[0].processing).data,baseline*2+3)
    assert q.amplitudes.tobytes()==p.amplitudes.tobytes()
    assert path.read_bytes()==original
    s.clear()
    assert s.active is None

def test_divergent_horizon_ids(survey):
    _,p=survey;s=Session();s.attach(p)
    s.execute("add");assert s.selected_horizon.id==2
    s.execute("undo");assert s.selected_horizon.id==1
    s.execute("add");assert s.selected_horizon.id==3
    assert not s.capabilities.redo

def test_divergent_layer_ids(survey):
    _,p=survey;h=p.processing_history()
    h.apply(lambda s:s.add("Gain",2));h.undo()
    assert h.apply(lambda s:s.add("Offset",3)).layers[0].id==2

def test_noop_preserves_redo(survey):
    _,p=survey;h=p.history();h.apply("Add",lambda c:c.add());h.undo()
    before=h.current
    assert h.apply("Noop",lambda c:c) is before and h.can_redo
    l=p.processing_history();l.apply(lambda s:s.add("Gain",2));l.undo()
    before=l.current
    assert l.apply(lambda s:s) is before and l.can_redo

def test_cancel_save_preserves_old(tmp_path,survey,monkeypatch):
    _,p=survey;dst=save_project(p,tmp_path/"project.echo")
    old=dst.read_bytes();p.history().apply("Add",lambda c:c.add())
    token=CancellationToken();fsync=storage.os.fsync
    def cancel_after_sync(fd):
        fsync(fd);token.cancel()
    monkeypatch.setattr(storage.os,"fsync",cancel_after_sync)
    with pytest.raises(Cancelled):save_project(p,dst,token=token)
    assert dst.read_bytes()==old and not list(tmp_path.glob(".echo-*.tmp"))

def test_cancel_load_after_decode(tmp_path,survey):
    _,p=survey;dst=save_project(p,tmp_path/"project.echo")
    token=CancellationToken()
    def loader(*args):
        result=fixture_loader(*args);token.cancel();return result
    with pytest.raises(Cancelled):load_project(dst,loader,token=token)

@pytest.mark.parametrize("operation",["save","load"])
def test_pre_cancel(tmp_path,survey,operation):
    _,p=survey;dst=save_project(p,tmp_path/"project.echo")
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):
        if operation=="save":save_project(p,dst,token=token)
        else:load_project(dst,fixture_loader,token=token)

def test_manifest_nul(tmp_path,survey):
    _,p=survey;dst=save_project(p,tmp_path/"project.echo")
    obj=json.loads(dst.read_text());obj["profiles"][0]["path"]="bad\x00name"
    dst.write_text(json.dumps(obj))
    with pytest.raises(ProjectError,match="Invalid source path"):load_project(dst,fixture_loader)

def test_cache_missing(tmp_path):
    cache=SourceCache(tmp_path/"cache")
    with pytest.raises(CacheCorrupt):cache.open_verified("a"*64)

def test_viewport_mask_and_layers(survey):
    _,p=survey;entry=p.entries[0];profile=entry.profile;g=geometry(profile)
    base=render_frame(profile,g)
    stack=p.processing_history().apply(lambda s:s.add("Gain",3))
    actual=render_frame(profile,g,processing=stack)
    np.testing.assert_equal(actual.data,base.data*3)
    assert np.isnan(actual.data[2,1])
    assert profile.amplitudes[2,1]!=0


def test_validation_watchdog():
    from Validate_EchoDZPRO import run_stage
    assert run_stage(["-c","import time; time.sleep(10)"],0.05)==124

def test_validation_exit_code(monkeypatch):
    import Validate_EchoDZPRO as v
    calls=[]
    def stage(args,timeout):
        calls.append((args,timeout))
        return 1 if len(calls)==1 else 0
    monkeypatch.setattr(v,"run_stage",stage)
    assert v.main()==1
    assert len(calls)==3
