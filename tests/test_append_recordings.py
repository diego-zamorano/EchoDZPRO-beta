"""Append transactions and recording identity; no Qt required."""
import pytest
from test_rsd_project import files
from test_rsd_index import head, record
from test_rsd_decode import metadata
from echodzpro.readers.rsd_project import import_many, retained, reopen_rsd
from echodzpro.readers.traditional import import_rsd
from echodzpro.readers.io import BudgetExceeded, Cancelled, CancellationToken
from echodzpro.ui.session import Session, ChannelInfo
from echodzpro.projects import save_project

def attach(result):
    s=Session()
    s.attach(result.project,metadata=[ChannelInfo(sid) for sid,_ in result.frequencies])
    return s

def test_append_preserves_original_project_and_histories(tmp_path):
    a,b=files(tmp_path)
    s=attach(import_rsd(a))
    project=s.project
    p=s.active.profile
    h=project.history()
    h.apply("Add horizon",lambda c:c.add())
    layer=project.processing_history()
    layer.apply(lambda stack:stack.add("Gain",2))
    project.set_rsd_crs("EPSG:4248")
    added=import_many([b],existing=project)
    s.append(added.project,metadata=[ChannelInfo(sid) for sid,_ in added.frequencies])
    assert s.project is project and s.active.profile is p
    assert project.history() is h and project.processing_history() is layer
    assert project.rsd_crs=="EPSG:4248"
    assert len(s.recordings)==2 and len(s.entries)==3
    assert len(s.active.catalog.horizons)==2 and len(s.active.processing.layers)==1
    saved=save_project(project,tmp_path/"both.echo")
    restored=reopen_rsd(saved).project
    assert [e.profile.source for e in restored.entries]==[e.profile.source for e in s.entries]
    assert restored.rsd_crs=="EPSG:4248"
    assert len(restored.entries[0].catalog.horizons)==2
    assert len(restored.entries[0].processing.layers)==1

def test_last_channel_independent_for_each_recording(tmp_path):
    a,b=files(tmp_path)
    s=attach(import_many([a,b]))
    da,db=(digest for digest,_ in s.recordings)
    s.select_recording(db)
    clear=next(e for e in s.entries if str(e.profile.modality)=="ClearVu")
    s.select(clear.id)
    s.select_recording(da)
    assert s.active.path==a
    s.select_recording(db)
    assert s.active.id==clear.id

def test_append_duplicates_and_failed_batch_atomic(tmp_path):
    a,b=files(tmp_path)
    s=attach(import_rsd(a))
    project=s.project
    old=s.entries
    with pytest.raises(ValueError,match="already loaded"):
        import_many([a],existing=project)
    copy=tmp_path/"copy.rsd";copy.write_bytes(a.read_bytes())
    with pytest.raises(ValueError,match="Duplicate recording"):
        import_many([copy],existing=project)
    bad=tmp_path/"bad.rsd";bad.write_bytes(b"bad")
    with pytest.raises(Exception):
        import_many([b,bad],existing=project)
    with pytest.raises(BudgetExceeded):
        import_many([b],existing=project,max_profile_bytes=retained(project))
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):
        import_many([b],existing=project,token=token)
    assert s.project is project and s.entries==old

def test_repeated_append_ids_and_remove(tmp_path):
    a,b=files(tmp_path)
    c=tmp_path/"c.rsd";c.write_bytes(head()+record(30,1,extra=metadata()))
    s=attach(import_rsd(a))
    for path in (b,c):
        result=import_many([path],existing=s.project)
        s.append(result.project)
    assert len(s.recordings)==3
    assert len({e.id for e in s.entries})==4
    da,db,dc=(d for d,_ in s.recordings)
    s.select_recording(db)
    remaining=s.project.history(s.entries[0].id)
    s.remove_recordings([db])
    assert s.active.profile.source.sha256!=db
    assert s.project.history(s.entries[0].id) is remaining
    assert b.exists()
    s.remove_recordings([da,dc])
    assert s.project is None and not s.recordings and a.exists() and c.exists()

def test_append_rejects_metadata_without_changing_session(tmp_path):
    a,b=files(tmp_path)
    s=attach(import_rsd(a)); old=s.entries
    result=import_many([b],existing=s.project)
    with pytest.raises(ValueError,match="metadata"):
        s.append(result.project,metadata=[ChannelInfo(s.active.profile.source)])
    assert s.entries==old
