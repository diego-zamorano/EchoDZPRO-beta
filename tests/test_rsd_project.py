import numpy as np
import pytest
from test_rsd_index import head, record, u, v
from test_rsd_decode import header, metadata
from echodzpro.readers.rsd_project import import_many,reopen_rsd
from echodzpro.readers.io import BudgetExceeded,Cancelled,CancellationToken
from echodzpro.projects import save_project
from echodzpro.ui.map_model import tracks,visible_window,viewport_box,nearest_position,center_range
from echodzpro.ui.viewer import geometry
from echodzpro.ui.session import Session

def files(tmp):
    a,b=tmp/"a.rsd",tmp/"b.rsd"
    a.write_bytes(header()+record(20,1,extra=metadata())+
                  record(20,1,tick=1,extra=[(3,v(1000)),(4,v(10000)),(9,u(0xe1000000)),(10,u(0xc1000000))]))
    b.write_bytes(head()+record(20,1,extra=metadata())+record(9,4))
    return a,b

@pytest.mark.parametrize("disk", [False, True])
def test_multifile_roundtrip(tmp_path,disk):
    a,b=files(tmp_path)
    p=import_many([a,b],cache_directory=tmp_path if disk else None)
    es=p.project.entries
    assert len(es)==3 and len({e.id for e in es})==3
    assert len({e.profile.source.sha256 for e in es})==2
    s=Session();s.attach(p.project)
    assert len({s.compact_label(e) for e in es})==3
    p.project.select(es[-1].id)
    p.project.history().apply("add",lambda c:c.add())
    saved=save_project(p.project,tmp_path/"project.echo")
    r=reopen_rsd(saved,cache_directory=tmp_path if disk else None)
    assert r.project.active_id==es[-1].id
    assert len(r.project.entries[-1].catalog.horizons)==2
    assert r.frequencies==p.frequencies
    for x,y in zip(es,r.project.entries):
        np.testing.assert_array_equal(x.profile.amplitudes,y.profile.amplitudes)
        assert x.profile.source==y.profile.source

def test_duplicate_paths_and_content(tmp_path):
    a,b=files(tmp_path)
    with pytest.raises(ValueError):import_many([a,a])
    b.write_bytes(a.read_bytes())
    with pytest.raises(ValueError,match="Duplicate recording content"):import_many([a,b])

def test_budget_and_cancel(tmp_path):
    a,b=files(tmp_path)
    with pytest.raises(BudgetExceeded):import_many([a,b],max_profile_bytes=1800)
    token=CancellationToken()
    def progress(stage,d,t):
        if stage.startswith("File 2"):token.cancel()
    with pytest.raises(Cancelled):import_many([a,b],token=token,progress=progress)

def test_invalid_second_file(tmp_path):
    a,b=files(tmp_path);b.write_bytes(b"broken")
    with pytest.raises(Exception):import_many([a,b])

def test_multiple_import_worker_uses_temporary_disk(tmp_path, monkeypatch):
    from echodzpro.ui.qt_import import ImportWorker
    import tempfile
    a, b = files(tmp_path)
    monkeypatch.delenv("ECHODZPRO_CACHE_DIRECTORY", raising=False)
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    before = {p: p.read_bytes() for p in (a, b)}
    worker = ImportWorker([a, b], operation="many")
    worker.run()
    assert worker.error is None
    assert len(worker.result.project.entries) == 3
    assert all(e.profile._amplitudes.resident_bytes == 0 for e in worker.result.project.entries)
    assert all(p.read_bytes() == before[p] for p in (a, b))

def test_rsd_disk_budget_rejected_before_decode(tmp_path, monkeypatch):
    from collections import namedtuple
    import echodzpro.readers.traditional as reader
    a, _ = files(tmp_path)
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(reader.shutil, "disk_usage", lambda _: usage(1024, 1024, 0))
    with pytest.raises(BudgetExceeded, match="Insufficient free disk space"):
        reader.import_rsd(a, cache_directory=tmp_path)

def test_map_viewport_and_missing(tmp_path):
    a,b=files(tmp_path)
    es=import_many([a,b]).project.entries
    e=es[0];m=dict(tracks(es,e))
    assert len(m)==2 # missing ClearVu coordinates excluded
    t=m[e.id]
    g=geometry(e.profile)
    assert visible_window(g,g.bounds)==(0,2)
    box=viewport_box(t,(0,1))
    assert box[0]<t.x[0]<box[1] and box[2]<t.y[0]<box[3]
    assert nearest_position(t,t.x[1],t.y[1])==1
    assert viewport_box(t,(0,0)) is None
    r=center_range(g,((-.5,.5),g.y.bounds),1)
    assert r[0]==(.5,1.5)
    assert r[1]==g.y.bounds

def test_sidevu_vertical_center(tmp_path):
    path=tmp_path/"side.rsd"
    path.write_bytes(head()+record(11,2,extra=metadata())+record(11,2,tick=1,extra=metadata()))
    e=import_many([path]).project.entries[0]
    g=geometry(e.profile)
    assert visible_window(g,(g.x.bounds,(-.5,.5)))==(0,1)
    assert center_range(g,(g.x.bounds,(-.5,.5)),1)==(g.x.bounds,(.5,1.5))
