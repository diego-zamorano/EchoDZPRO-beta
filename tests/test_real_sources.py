"""Opt-in regression with user-provided acquisitions; no private data bundled.

The TXT decoding here is an independent test adapter, not a production reader.
"""
import os
from pathlib import Path
import hashlib
import numpy as np
import pytest
from echodzpro.domain import Profile, Axis, SourceIdentity
from echodzpro.readers import ByteSource, default_registry, Format
from echodzpro.picking import PickingCatalog, Pick


def source(variable):
    path=os.environ.get(variable)
    if not path:
        pytest.skip(f"{variable} not supplied")
    return Path(path)


def test_real_rsd_preflight_and_integrity():
    p=source("ECHODZPRO_TEST_RSD")
    s=ByteSource(p)
    assert default_registry().detect(s).format is Format.RSD
    with p.open("rb") as f:
        expected=hashlib.file_digest(f,"sha256").hexdigest()
    assert s.sha256()==expected
    with p.open("rb") as f:
        f.seek(-4096,2); tail=f.read()
    assert s.read(s.size-4096,4096,mapped=True)==tail


def decode_test_txt(p):
    s=ByteSource(p)
    assert default_registry().detect(s).format is Format.BUBBLES_TXT
    # Test adapter: same signed left-aligned 16/24-bit convention documented
    # by readBubblesTXTSeismic.m; no IEEE float reinterpretation.
    raw=[]; records=[]
    with p.open("rb") as f:
        header=f.readline().split()
        assert header[0]==b"SAMPLERATE"
        rate=float(header[1])
        for line in f:
            if not line.strip(): continue
            prefix, hexdata=line.strip().split(b"0x",1)
            assert prefix.startswith(b"TRAZA ")
            words=np.frombuffer(bytes.fromhex(hexdata.decode("ascii")),dtype=">i4")
            assert np.all((words & 255)==0)
            raw.append((words >> 8).astype(np.float32)/256)
            records.append(len(records)+1)
    a=np.stack(raw,axis=1)
    ns,nt=a.shape
    assert ns>1 and nt>2 and rate>0
    sid=SourceIdentity(s.sha256(),"test:seismic")
    axis=np.arange(ns)*1000/rate
    profile=Profile(source=sid,modality="Seismics",amplitudes=a,record_ids=records,
                    amplitude_unit="16-bit-equivalent counts",
                    sample_axes=[Axis("two_way_time",axis,"ms","record start")])
    assert profile.amplitudes.tobytes()==a.tobytes()
    return profile


def test_real_txt_picking():
    p=source("ECHODZPRO_TEST_TXT")
    profile=decode_test_txt(p)
    ns,nt=profile.shape
    axis=profile.sample_axes[0].values
    c=PickingCatalog(profile).add("Test horizon")
    # Artificial picks for testing only; not interpreted reflectors.
    d=c.edit(2,((profile.key_at(i),Pick(float(axis[ns//2]),"manual")) for i in range(0,nt,2)))
    v,_,_=d.project(2)
    assert np.all(v[::2]==axis[ns//2]) and np.isnan(v[1::2]).all()
    q=profile.take_traces([nt-1,0,1])
    np.testing.assert_equal(d.project(2,q)[0],v[[nt-1,0,1]])
    assert not profile.amplitudes.flags.writeable
    assert not c.get(2).picks
    assert ByteSource(p).sha256()==profile.source.sha256
    print(f"Real TXT: {nt} traces, {ns} samples; {len(d.get(2).picks)} artificial picks.")

def test_real_txt_project_roundtrip(tmp_path):
    from echodzpro.projects import Entry, Project, save_project, load_project
    p=source("ECHODZPRO_TEST_TXT")
    profile=decode_test_txt(p)
    session=Project([Entry.create("Dickson",p,profile)])
    h=session.history()
    h.apply("Add horizon",lambda c:c.add("Test only"))
    axis=profile.sample_axes[0].values
    h.apply("Artificial picks",lambda c:c.edit(2,[(profile.key_at(i),Pick(float(axis[100]),"manual",.125))
                                                   for i in range(0,profile.shape[1],2)]))
    expected=h.current.project(2)[0]
    h.undo()
    assert not h.current.get(2).picks
    h.redo()
    np.testing.assert_equal(h.current.project(2)[0],expected)
    path=save_project(session,tmp_path/"real.echo")
    reopened=load_project(path,lambda path,sid,modality:decode_test_txt(path))
    np.testing.assert_equal(reopened.history().current.project(2)[0],expected)
    assert reopened.entries[0].profile.amplitudes.tobytes()==profile.amplitudes.tobytes()
    assert not reopened.history().can_undo
    assert path.stat().st_size < 1024*1024
    print(f"Real TXT project: {profile.shape[1]} traces, {len(h.current.get(2).picks)} artificial picks; {path.stat().st_size} manifest bytes.")

def test_real_txt_viewport():
    from echodzpro.ui.viewer import geometry, render_frame, navigate
    p=decode_test_txt(source("ECHODZPRO_TEST_TXT"))
    g=geometry(p)
    before=hashlib.sha256(p.amplitudes).hexdigest()
    overview=render_frame(p,g)
    assert overview.reduced and overview.data.shape==(min(1024,p.shape[0]),min(2048,p.shape[1]))
    assert g.y.label=="TWT (ms)" and g.y.step==.125
    zoom=navigate(g,g.bounds,zoom=(10,10))
    frame=render_frame(p,g,zoom)
    assert not frame.reduced
    np.testing.assert_array_equal(frame.data,p.amplitudes[np.ix_(frame.sample_indices,frame.trace_indices)])
    assert hashlib.sha256(p.amplitudes).hexdigest()==before

def test_real_txt_processing(tmp_path):
    from echodzpro.processing import Stack
    from echodzpro.ui.viewer import geometry,render_frame
    from echodzpro.projects import Entry,Project,save_project,load_project
    path=source("ECHODZPRO_TEST_TXT");p=decode_test_txt(path)
    before=hashlib.sha256(p.amplitudes).hexdigest()
    project=Project([Entry.create("Dickson",path,p)])
    h=project.processing_history()
    stack=h.apply(lambda s:s.add("Gain",2).add("Offset",7))
    g=geometry(p)
    a=render_frame(p,g);b=render_frame(p,g,processing=stack)
    np.testing.assert_equal(b.data,a.data*2+7)
    assert hashlib.sha256(p.amplitudes).hexdigest()==before
    assert not h.undo().layers and h.redo()==stack
    saved=save_project(project,tmp_path/"processed.echo")
    restored=load_project(saved,lambda path,sid,modality:decode_test_txt(path))
    assert restored.entries[0].processing==stack
    assert hashlib.sha256(restored.entries[0].profile.amplitudes).hexdigest()==before

def test_dickson_deconvolution():
    from echodzpro.filters1d import SPIKE, PREDICT, sample_rate
    from echodzpro.processing import Stack
    profile=decode_test_txt(source("ECHODZPRO_TEST_TXT"))
    data=profile.amplitudes[:,:48]
    raw=data.copy()
    rate=sample_rate(profile)
    for name,values in [(SPIKE,(4,1)),(PREDICT,(4,2,1))]:
        stack=Stack().add(name,values)
        stack.validate_profile(profile)
        output=Stack.load(stack.dump()).evaluate(data,fs=rate)
        assert np.isfinite(output).all()
        assert not np.array_equal(output,raw)
        np.testing.assert_equal(output[:,10:14],stack.evaluate(data[:,10:14],fs=rate))
        np.testing.assert_equal(data,raw)
