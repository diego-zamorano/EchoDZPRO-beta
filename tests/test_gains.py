"""Independent scalar equations and integration tests for original gain stages."""
from dataclasses import replace
import hashlib
import json
import numpy as np
import pytest
from echodzpro import gains
from echodzpro.processing import Stack,LayerHistory
from echodzpro.ui.demo import demo_project
from echodzpro.ui.viewer import geometry,render_frame,navigate
from echodzpro.projects.cut import subset
from echodzpro.projects import Entry,Project,save_project,load_project
from echodzpro.domain import Profile

@pytest.mark.parametrize('win',[3,4,7,8])
def test_agc_edges_and_even_window(win):
    x=np.array([1,-2,3,4,-5,2,.5,2,0,8,3,1],float)
    rms=np.array([np.sqrt(np.mean(x[max(0,i-win//2):min(len(x),i+(win+1)//2)]**2)) for i in range(len(x))])
    expected=x*np.minimum(2.,np.median(rms)/np.maximum(rms,1e-6))
    actual=gains.apply('AGC-Gain',(win,2),1000,x[:,None])[:,0]
    np.testing.assert_allclose(actual,expected.astype('f4'),rtol=1e-6)

@pytest.mark.parametrize('op,params',[
    ('AGC-Gain',(2,20)),('Energy decay',(6,20)),('Energy decay',(-100,0)),
    ('Gain function',(2,10,40)),('Trace normalize',(2,20)),(gains.HORIZONTAL,(-3,))])
def test_gain_reference_and_immutable(op,params):
    x=np.random.default_rng(28).normal(size=(256,3)).astype('f4');before=x.tobytes();fs=2000
    t=np.arange(256)*1000/fs;d=np.array([10.,75.,500.])
    if op=='AGC-Gain':
        rms=np.array([np.sqrt(np.mean(x[max(0,i-2):min(256,i+2)].astype(float)**2,axis=0)) for i in range(256)])
        expected=x*np.minimum(20,np.median(rms,axis=0)/np.maximum(rms,1e-6))
    elif op=='Energy decay':expected=x*(10**(np.clip(params[0]*t/100,-80,params[1])/20)).astype('f4')[:,None]
    elif op=='Gain function':expected=x*np.minimum((np.maximum(t,10)/10)**2,100).astype('f4')[:,None]
    elif op=='Trace normalize':expected=x*np.minimum(20,2/np.sqrt(np.mean(x.astype(float)**2,axis=0)))
    else:expected=x*(10**(np.clip(-3*d/100,-60,60)/20)).astype('f4')[None,:]
    stack=Stack().add(op,params)
    y=stack.evaluate(x,fs=fs,distance=d)
    np.testing.assert_allclose(y,expected.astype('f4'),rtol=1e-6,atol=1e-7)
    assert x.tobytes()==before
    assert Stack.load(json.loads(json.dumps(stack.dump())))==stack
    h=LayerHistory();h.apply(lambda _:stack);assert not h.undo().layers;assert h.redo()==stack
    np.testing.assert_equal(stack.properties(1,visible=False).evaluate(x),x)

@pytest.mark.parametrize('op,params',[('AGC-Gain',(0,20)),('AGC-Gain',(20,.5)),('AGC-Gain',(200,20)),('Energy decay',(101,20)),('Energy decay',(6,81)),('Gain function',(-1,10,40)),('Gain function',(1,0,40)),('Trace normalize',(0,20)),(gains.HORIZONTAL,(61,))])
def test_invalid(op,params):
    with pytest.raises(ValueError):Stack().add(op,params).evaluate(np.ones((128,3)),fs=1000,distance=np.arange(3))

@pytest.mark.parametrize('op,params',[('AGC-Gain',(5,20)),('Trace normalize',(2,20)),('Gain function',(1,10,40)),('Energy decay',(6,20))])
def test_gaps_and_zero(op,params):
    x=np.zeros((20,3));x[5:8,0]=np.nan;x[:,1]=np.nan;x[10:,2]=2
    out=Stack().add(op,params).evaluate(x,fs=1000)
    np.testing.assert_equal(np.isnan(out),np.isnan(x));assert np.isfinite(out[np.isfinite(x)]).all()
    assert (out[np.isfinite(x)&(x==0)]==0).all()

def test_horizontal_full_origin_viewport_and_cut():
    p=demo_project()[0].entries[-1].profile;g=geometry(p)
    s=Stack().add('Energy decay',(6,20)).add(gains.HORIZONTAL,(-3,)).add('AGC-Gain',(2,20))
    d=s.distance(p);full=s.evaluate(p.amplitudes,p.valid_mask,fs=8000,distance=d)
    for viewport in (g.bounds,navigate(g,g.bounds,pan=(.2,0),zoom=(3,2))):
        f=render_frame(p,g,viewport,max_samples=17,max_traces=77,processing=s)
        np.testing.assert_allclose(f.data,full[np.ix_(f.sample_indices,f.trace_indices)],atol=1e-7)
    q=subset(p,list(map(int,p.record_ids[49:110])),s)
    np.testing.assert_allclose(q.amplitudes,full[:,49:110],atol=1e-7)

def test_missing_distance_and_sonar_rejected():
    p=demo_project()[0].entries[-1].profile
    q=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,sample_axes=p.sample_axes)
    s=Stack().add(gains.HORIZONTAL,(-3,))
    with pytest.raises(ValueError,match='distance'):s.validate_profile(q)
    with pytest.raises(ValueError):s.validate_profile(demo_project()[0].entries[0].profile)
    with pytest.raises(ValueError):s.evaluate(p.amplitudes,fs=8000)

def test_paste_recipe():
    a=Stack().add('Remove DC',());b=Stack().add('AGC-Gain',(2,20)).properties(1,locked=True).add('Energy decay',(6,20)).properties(2,visible=False)
    c=a.paste(b)
    assert [l.id for l in c.layers]==[1,2,3] and c.layers[1].locked and not c.layers[2].visible
    assert len(a.layers)==1 and len(b.layers)==2
    c.validate_profile(demo_project()[0].entries[-1].profile)

def test_real_gain_project(tmp_path):
    from test_real_sources import source,decode_test_txt
    path=source('ECHODZPRO_TEST_TXT');p=decode_test_txt(path)
    before=hashlib.sha256(p.amplitudes).hexdigest();s=Stack().add('AGC-Gain',(20,20)).add('Energy decay',(6,20)).add('Trace normalize',(1000,20))
    g=geometry(p);f=render_frame(p,g,navigate(g,g.bounds,zoom=(3,4)),max_samples=50,max_traces=24,processing=s)
    assert np.isfinite(f.data).all()
    expected=s.evaluate(p.amplitudes[:,f.trace_indices],p.valid_mask[:,f.trace_indices],fs=8000)[f.sample_indices,:]
    np.testing.assert_equal(f.data,expected)
    project=Project([Entry.create('a',path,p)]);project.processing_history().apply(lambda _:s)
    saved=save_project(project,tmp_path/'gain.echo');q=load_project(saved,lambda path,sid,modality:p)
    assert q.entries[0].processing==s and hashlib.sha256(p.amplitudes).hexdigest()==before
