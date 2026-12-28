from echodzpro.ui.session_history import SessionHistory, record_change
from echodzpro.ui.demo import demo_project
from echodzpro.ui.basemap import tile_url
import pytest

def test_cap_and_branch():
    j=SessionHistory(); state=[]
    for i in range(25):
        state.append(i)
        j.record(str(i),lambda:state.pop(),lambda i=i:state.append(i))
    assert len(j.actions)==20 and j.actions[0].label=="5"
    assert j.move_to(0)==0 and state==list(range(5))
    assert j.move_to(20)==20 and state==list(range(25))
    j.undo();state.append(99)
    j.record("new",lambda:state.pop(),lambda:state.append(99))
    assert not j.can_redo and j.actions[-1].label=="new"

def test_interleaved_real_histories():
    project,_=demo_project()
    a=project.history("0"); b=project.processing_history("1")
    j=SessionHistory();j.record("Open RSD")
    before=a.current;after=a.apply("Add",lambda c:c.add())
    record_change(j,"Add horizon",a,before,after,picking=True)
    b0=b.current;b1=b.apply(lambda s:s.add("Gain",2))
    record_change(j,"Gain",b,b0,b1,picking=False)
    assert j.move_to(0)==1 and a.current is before and b.current is b0
    assert j.move_to(3)==3 and a.current is after and b.current is b1
    j.clear();assert not j.can_undo and not j.can_redo

def test_evicted_state_not_wrong_undo():
    project,_=demo_project()
    from echodzpro.projects.history import History
    h=History(project.history().current,max_commands=1)
    j=SessionHistory()
    for i in range(2):
        before=h.current;after=h.apply("Add",lambda c:c.add())
        record_change(j,"Add",h,before,after,picking=True)
    j.undo()
    with pytest.raises(RuntimeError):j.undo()
    assert j.cursor==1

def test_project_pool_bounds_multiple_profiles_and_rejects_stale_undo():
    from echodzpro.projects.history import HistoryPool,History
    project,_=demo_project()
    pool=HistoryPool(100000)
    a=History(project.history('0').current,pool=pool)
    b=History(project.history('1').current,pool=pool)
    j=SessionHistory()
    before=a.current;after=a.apply('Add',lambda c:c.add())
    record_change(j,'Add',a,before,after,picking=True)
    cost=a.retained_bytes
    pool.limit=cost+200
    before_b=b.current;after_b=b.apply('Add',lambda c:c.add())
    record_change(j,'Add B',b,before_b,after_b,picking=True)
    assert sum(h.retained_bytes for h in pool.histories)<=pool.limit
    assert not a.can_undo and b.can_undo
    assert j.undo() and b.current is before_b
    with pytest.raises(RuntimeError):j.undo()
    assert a.current is after

def test_project_pool_rejects_oversized_transaction_atomically():
    from echodzpro.projects.history import HistoryPool,History
    project,_=demo_project()
    h=History(project.history('0').current,pool=HistoryPool(1))
    before=h.current
    with pytest.raises(ValueError,match='budget'):
        h.apply('Add',lambda c:c.add())
    assert h.current is before and not h.can_undo

def test_project_pool_does_not_retain_discarded_histories():
    import gc,weakref
    from echodzpro.projects.history import HistoryPool,History
    project,_=demo_project()
    pool=HistoryPool()
    history=History(project.history('0').current,pool=pool)
    history.apply('Add',lambda c:c.add())
    ref=weakref.ref(history)
    assert len(pool.histories)==1
    del history;gc.collect()
    assert ref() is None and len(pool.histories)==0

def test_datum_provenance(tmp_path):
    from test_rsd_project import files
    from echodzpro.readers.rsd_project import import_many
    p=import_many(files(tmp_path)).project
    old=(p.rsd_crs,p.rsd_crs_origin)
    p.set_rsd_crs("EPSG:4248")
    p.restore_rsd_crs(*old)
    assert (p.rsd_crs,p.rsd_crs_origin)==old

def test_tile_providers():
    assert tile_url("satellite",5,3,7).endswith("/5/7/3")
    assert tile_url("street",5,3,7).endswith("/5/3/7.png")
    with pytest.raises(ValueError):tile_url("none",5,3,7)
    with pytest.raises(ValueError):tile_url("street",5,32,7)
