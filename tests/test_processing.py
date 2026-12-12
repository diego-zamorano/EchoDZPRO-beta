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
