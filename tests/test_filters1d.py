import hashlib
import json
import os
from pathlib import Path
import numpy as np
import pytest
from echodzpro import filters1d as f
from echodzpro.processing import Stack, LayerHistory
from echodzpro.ui.demo import demo_project
from echodzpro.ui.viewer import geometry, render_frame, navigate
from echodzpro.projects import save_project,load_project,Entry,Project
from echodzpro.projects.cut import subset

@pytest.mark.parametrize("op,params",[
    ("Remove DC",()),("Dewow",(5,)),("FFT Band-pass",(100,700,10)),
    ("FFT Low-pass",(700,10)),("FFT High-pass",(100,10)),
    ("Butterworth Band-pass",(100,700,4)),("Butterworth Low-pass",(700,4)),
    ("Butterworth High-pass",(100,4)),("Notch",(1000,200,15)),
    ("Mean Time",(1,)),("Median Time",(1,)),
])
def test_trace_local_and_immutable(op,params):
    rng=np.random.default_rng(27); a=rng.normal(size=(512,4)).astype(np.float32)
    before=a.tobytes();stack=Stack().add(op,params)
    y=stack.evaluate(a,fs=8000)
    assert np.isfinite(y).all() and y.shape==a.shape and a.tobytes()==before
    np.testing.assert_allclose(y[:,2],stack.evaluate(a[:,2:3],fs=8000)[:,0],rtol=1e-6,atol=1e-7)
    assert Stack.load(json.loads(json.dumps(stack.dump())))==stack
    np.testing.assert_equal(stack.properties(1,visible=False).evaluate(a),a)
    h=LayerHistory();h.apply(lambda _:stack);assert not h.undo().layers;assert h.redo()==stack

def test_dc_and_windows_reference():
    a=np.array([0,2,4,6,8,10,12,14],dtype=float)[:,None]
    np.testing.assert_equal(f.apply("Remove DC",(),None,a)[:,0],a[:,0]-7)
    for op in ("Mean Time","Median Time","Dewow"):
        if op=="Dewow":
            b=np.pad(a[:,0],1,mode="reflect")
            ref=a[:,0]-np.array([b[i:i+3].mean() for i in range(len(a))])
        else:
            fun=np.mean if op=="Mean Time" else np.median
            ref=[fun(a[max(0,i-1):min(len(a),i+2)]) for i in range(len(a))]
        np.testing.assert_allclose(f.apply(op,(3,),1000,a)[:,0],ref,rtol=1e-6)

@pytest.mark.parametrize("op,p,passfreq,stopfreq",[
 ("FFT Band-pass",(200,800,10),400,1400),
 ("FFT Low-pass",(800,10),400,1400),
 ("FFT High-pass",(800,10),1400,400),
 ("Butterworth Band-pass",(200,800,4),400,1400),
 ("Butterworth Low-pass",(800,4),400,1400),
 ("Butterworth High-pass",(800,4),1400,400),
 ("Notch",(1000,200,15),400,1000),
])
def test_frequency_response(op,p,passfreq,stopfreq):
    t=np.arange(4000)/8000
    a=np.stack([np.cos(2*np.pi*freq*t) for freq in (passfreq,stopfreq)],axis=1)
    b=f.apply(op,p,8000,a)[400:-400]
    ref=a[400:-400]
    # Center excludes mirrored/padded edge transients.
    ratio=np.linalg.norm(b,axis=0)/np.linalg.norm(ref,axis=0)
    assert ratio[0]>.85 and ratio[1]<.2
    assert np.corrcoef(b[:,0],ref[:,0])[0,1]>.99

@pytest.mark.parametrize("op,p",[
 ("FFT Band-pass",(700,100,10)),("FFT Low-pass",(5000,10)),
 ("Butterworth Low-pass",(4000,4)),("Butterworth High-pass",(0,4)),
 ("Butterworth Band-pass",(100,700,2.5)),("Notch",(50,200,10)),
 ("Dewow",(.1,)),("Median Time",(1000,)),("Mean Time",(0,)),
])
def test_invalid_parameters(op,p):
    with pytest.raises(ValueError):Stack().add(op,p).evaluate(np.ones((128,2)),fs=8000)

def test_missing_segments():
    a=np.ones((20,2));a[4:8,0]=np.nan;a[1:,1]=np.nan
    out=Stack().add("Dewow",(3,)).evaluate(a,fs=1000)
    assert np.isnan(out[4:8,0]).all() and np.isnan(out[:,1]).all()
    np.testing.assert_equal(out[np.isfinite(out)],0)

def test_viewport_and_cut():
    p=demo_project()[0].entries[-1].profile;g=geometry(p)
    s=Stack().add("Remove DC",()).add("FFT Band-pass",(100,700,10))
    full=s.evaluate(p.amplitudes,p.valid_mask,fs=8000)
    for v in (g.bounds,navigate(g,g.bounds,zoom=(3,4))):
        frame=render_frame(p,g,v,max_samples=13,max_traces=17,processing=s)
        np.testing.assert_allclose(frame.data,full[np.ix_(frame.sample_indices,frame.trace_indices)],atol=1e-7)
    q=subset(p,list(map(int,p.record_ids[4:17])),s)
    np.testing.assert_allclose(q.amplitudes,full[:,4:17],atol=1e-7)
    np.testing.assert_equal(q.record_ids,p.record_ids[4:17])

def test_profile_validation():
    p=demo_project()[0].entries[0].profile
    with pytest.raises(ValueError):Stack().add("Remove DC",()).validate_profile(p)

def test_real_txt_filter_roundtrip(tmp_path):
    from test_real_sources import source,decode_test_txt
    path=source("ECHODZPRO_TEST_TXT")
    p=decode_test_txt(path)
    before=hashlib.sha256(p.amplitudes).hexdigest()
    s=Stack().add("Remove DC",()).add("FFT Band-pass",(100,700,10))
    g=geometry(p)
    a=render_frame(p,g,navigate(g,g.bounds,zoom=(7,3)),max_samples=80,max_traces=64,processing=s)
    expected=s.evaluate(p.amplitudes[:,a.trace_indices],p.valid_mask[:,a.trace_indices],fs=8000)[a.sample_indices,:]
    np.testing.assert_equal(a.data,expected)
    proj=Project([Entry.create("a",path,p)])
    proj.processing_history().apply(lambda _:s)
    saved=save_project(proj,tmp_path/"filter.echo")
    reopened=load_project(saved,lambda path,sid,modality:p)
    assert reopened.entries[0].processing==s
    assert hashlib.sha256(p.amplitudes).hexdigest()==before
