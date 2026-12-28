import json
import numpy as np
import pytest
from echodzpro.processing import Stack, Layer, LayerHistory
from echodzpro.ui.demo import demo_project
from echodzpro.ui.viewer import geometry, render_frame
from echodzpro.projects import save_project, load_project, ProjectError, Project, Entry
from test_projects import make, loader

def test_order_visibility_original():
    x=np.array([[1,2],[3,4]],dtype=np.int16); mask=np.array([[True,False],[True,True]])
    a=Stack().add("Gain",2).add("Offset",5)
    np.testing.assert_equal(a.evaluate(x,mask),[[7,np.nan],[11,13]])
    np.testing.assert_equal(a.move(2,-1).evaluate(x,mask),[[12,np.nan],[16,18]])
    np.testing.assert_equal(a.properties(1,visible=False).evaluate(x,mask),[[6,np.nan],[8,9]])
    np.testing.assert_equal(x,[[1,2],[3,4]])

@pytest.mark.parametrize("method",["get","properties","remove","move"])
def test_original_protected(method):
    s=Stack()
    with pytest.raises(ValueError):getattr(s,method)(0,*([-1] if method=="move" else []))

@pytest.mark.parametrize("v",[True,"3",float("nan"),float("inf"),1e13,None])
def test_invalid_parameters(v):
    with pytest.raises((ValueError,TypeError)):Stack().add("Gain",v)

def test_unknown_operation():
    with pytest.raises(ValueError):Stack().add("Bandpass",2)

def test_lock():
    a=Stack().add("Gain",2).add("Offset",3).properties(1,locked=True)
    for op in [lambda:a.remove(1),lambda:a.properties(1,value=4),lambda:a.move(1,1),lambda:a.move(2,-1)]:
        with pytest.raises(ValueError):op()
    assert not a.properties(1,visible=False).get(1).visible
    assert a.properties(1,locked=False).remove(1).layers[0].id==2

def test_overflow_nodata():
    a=Stack().add("Gain",1e12).add("Offset",4)
    np.testing.assert_equal(a.evaluate([1e308,np.nan,np.inf,0.]),[np.nan,np.nan,np.nan,4.])

def test_history():
    h=LayerHistory(max_commands=2)
    before=h.current
    a=h.apply(lambda s:s.add("Gain",2))
    b=h.apply(lambda s:s.add("Offset",3))
    assert h.undo() is a
    with pytest.raises(ValueError):h.apply(lambda s:s.add("bad",2))
    assert h.can_redo and h.redo() is b
    h.apply(lambda s:s.move(1,-1)) # no-op retains history
    h.apply(lambda s:s.remove(1));h.undo();h.undo()
    assert h.current is a and not h.can_undo and h.current is not before
    h.apply(lambda s:s.add("Gain",3))
    assert not h.can_redo

def test_reentrant():
    h=LayerHistory()
    with pytest.raises(RuntimeError):h.apply(lambda s:h.undo())
    assert not h.can_undo

def test_isolation():
    p,_=demo_project()
    p.processing_history("0").apply(lambda s:s.add("Gain",2))
    p.processing_history("3").apply(lambda s:s.add("Offset",3))
    assert len(p.entries[0].processing.layers)==1 and not p.entries[1].processing.layers
    assert p.entries[3].catalog is None and p.entries[3].processing.layers[0].value==3
    assert not p.history("0").can_undo

@pytest.mark.parametrize("i",[0,1,2,3,4])
def test_viewport(i):
    project,_=demo_project();p=project.entries[i].profile;g=geometry(p)
    before=p.amplitudes.tobytes()
    original=render_frame(p,g,max_samples=17,max_traces=20)
    stack=Stack().add("Gain",-2).add("Offset",3)
    frame=render_frame(p,g,max_samples=17,max_traces=20,processing=stack)
    np.testing.assert_equal(frame.data,original.data*-2+3)
    np.testing.assert_equal(frame.trace_indices,original.trace_indices)
    assert frame.rect==original.rect and p.amplitudes.tobytes()==before

def test_persist_and_legacy(tmp_path):
    f=tmp_path/"source.dat";f.write_bytes(b"original")
    p=Project([Entry.create("a",f,make(f))])
    p.processing_history().apply(lambda s:s.add("Gain",2).add("Offset",4).properties(1,locked=True))
    path=save_project(p,tmp_path/"project.echo")
    q=load_project(path,loader)
    assert q.entries[0].processing==p.entries[0].processing
    assert not q.processing_history().can_undo
    d=json.loads(path.read_text());d["schema"]=1;d["profiles"][0].pop("processing")
    path.write_text(json.dumps(d))
    assert load_project(path,loader).entries[0].processing==Stack()

@pytest.mark.parametrize("mutate",[
    lambda d:d["layers"][0].update(operation="unknown"),
    lambda d:d["layers"][0].update(id=0),
    lambda d:d["layers"][0].update(visible=1),
    lambda d:d.update(next_id=1),
    lambda d:d["layers"].append(d["layers"][0]),
])
def test_invalid_recipe(mutate):
    d=Stack().add("Gain",2).dump();mutate(d)
    with pytest.raises((ValueError,TypeError)):Stack.load(d)

def test_stack_cap_and_id():
    s=Stack()
    for _ in range(128):s=s.add("Gain",1)
    with pytest.raises(ValueError):s.add("Gain",1)
    assert s.remove(1).add("Offset",0).layers[-1].id==129


@pytest.mark.parametrize('axis',[0,1])
@pytest.mark.parametrize('window',[2,3,9,65])
def test_spatial_mean_uses_local_values_after_large_amplitudes(axis,window):
    from echodzpro.spatial import moving, AVG
    values=np.r_[np.full(100,np.float32(1e16)),np.float32(np.nan),np.ones(100,np.float32)].astype(np.float64)
    a=values[:,None] if axis==0 else values[None,:]
    actual=moving(a,window,axis,AVG)
    np.testing.assert_array_equal(actual[150:,0] if axis==0 else actual[0,150:],1.)
    assert np.isnan(actual[100,0] if axis==0 else actual[0,100])


@pytest.mark.parametrize('axis',[0,1])
@pytest.mark.parametrize('window',[2,3,4,9])
def test_spatial_mean_matches_independent_nan_windows(axis,window):
    from echodzpro.spatial import moving, AVG
    rng=np.random.default_rng(301)
    a=rng.normal(size=(23,17));a[rng.random(a.shape)<.2]=np.nan
    expected=np.full(a.shape,np.nan)
    for i in range(a.shape[0]):
        for j in range(a.shape[1]):
            if not np.isfinite(a[i,j]):continue
            pos=i if axis==0 else j
            lo=max(0,pos-window//2);hi=min(a.shape[axis],pos+(window+1)//2)
            values=a[lo:hi,j] if axis==0 else a[i,lo:hi]
            expected[i,j]=np.mean(values[np.isfinite(values)])
    np.testing.assert_allclose(moving(a,window,axis,AVG),expected,rtol=1e-13,atol=1e-13,equal_nan=True)


def test_spatial_mean_recovers_low_component_inside_cancelling_window():
    from echodzpro.spatial import moving, AVG
    a=np.array([[1e16],[1.],[-1e16]],dtype=np.float64)
    assert moving(a,3,0,AVG)[1,0]==pytest.approx(1/3)


def test_spatial_mean_rejects_window_larger_than_scratch_budget():
    from echodzpro.spatial import moving, AVG
    with pytest.raises(ValueError, match='working-memory limit'):
        moving(np.zeros((250001,1)),500002,0,AVG)


def test_spatial_mean_avoids_overflow_when_average_is_finite():
    from echodzpro.spatial import moving, AVG
    a=np.full((3,1),1e308)
    np.testing.assert_allclose(moving(a,3,0,AVG),a,rtol=1e-15)


def test_spatial_mean_cancels_during_compensated_windows():
    from echodzpro.spatial import moving, AVG
    from echodzpro.readers.io import Cancelled
    a=np.tile(np.array([1e16,1.,-1e16]),1000)[:,None]
    calls=[]
    def check():
        calls.append(1)
        if len(calls)==2:raise Cancelled('cancel')
    with pytest.raises(Cancelled):moving(a,3,0,AVG,check=check)
    assert len(calls)==2


def test_spatial_mean_checks_cancellation_between_blocks():
    from echodzpro.spatial import moving, AVG
    from echodzpro.readers.io import Cancelled
    count=0
    def check():
        nonlocal count
        count+=1
        if count==2:raise Cancelled('cancelled')
    with pytest.raises(Cancelled):
        moving(np.ones((10000,256)),9,0,AVG,check=check)


@pytest.mark.parametrize('axis',[0,1])
def test_spatial_mean_matches_direct_windows_at_block_boundaries(axis):
    from echodzpro.spatial import moving, AVG
    rng=np.random.default_rng(1701)
    data=rng.normal(size=(600,600));data[rng.random(data.shape)<.01]=np.nan
    out=moving(data,65,axis,AVG)
    for i,j in ((0,0),(1,200),(127,128),(255,255),(300,400),(599,599)):
        if not np.isfinite(data[i,j]):
            assert np.isnan(out[i,j]);continue
        p=i if axis==0 else j
        lo=max(0,p-32);hi=min(data.shape[axis],p+33)
        window=data[lo:hi,j] if axis==0 else data[i,lo:hi]
        expected=np.mean(window[np.isfinite(window)])
        assert out[i,j]==pytest.approx(expected,rel=1e-12,abs=1e-12)
