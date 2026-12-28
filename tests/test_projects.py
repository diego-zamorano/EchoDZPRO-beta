import json
import os
from pathlib import Path
import shutil
import numpy as np
import pytest
from echodzpro.domain import Axis, Profile, NativeCoordinates, SourceIdentity
from echodzpro.picking import Pick, PickingCatalog
from echodzpro.projects import Entry, Project, History, save_project, load_project, ProjectError
from echodzpro.projects import storage


def make(path, modality="Seismics", stream="test", *, changed=False):
    source = SourceIdentity.from_file(path, stream=stream)
    a = np.arange(12, dtype=">i2").reshape(4,3)
    if changed:
        a[0,0] = 99
    mask = np.ones(a.shape,dtype=bool)
    mask[2,1] = False
    kind = "two_way_time" if modality == "Seismics" else "depth"
    unit = "ms" if modality == "Seismics" else "m"
    return Profile(source=source, modality=modality, amplitudes=a, valid_mask=mask,
                   record_ids=[10,30,20], amplitude_unit="counts",
                   sample_axes=[Axis(kind,[0.,1.,2.,3.],unit,"start")],
                   coordinates=NativeCoordinates([1.,np.nan,3.],[4.,5.,6.],
                                                 x_unit="unknown",y_unit="unknown"))


def loader(path, source, modality):
    return make(path, modality, source.stream)


@pytest.fixture
def session(tmp_path):
    p = tmp_path/"source.dat"; p.write_bytes(b"original recording")
    q = tmp_path/"other.rsd"; q.write_bytes(b"other recording")
    return Project([Entry.create("a",p,make(p)),Entry.create("b",q,make(q,"Traditional")),
                    Entry.create("side",q,make(q,"SideVu","port"))])


def edited(session):
    h=session.history("a")
    h.apply("Add horizon",lambda c:c.add("Reflector"))
    h.apply("Pick",lambda c:c.edit(2,[(c.profile.key_at(0),Pick(1.5,"smart",.2)),(c.profile.key_at(2),Pick(3))]))
    h.apply("Appearance",lambda c:c.properties(2,color="#123ABC",visible=False,locked=True))
    session.history("b").apply("Bottom",lambda c:c.edit_bottom([(c.profile.key_at(0),Pick(2,"automatic"))]))
    session.select("b")
    return session


def test_save_progress_cancel_before_write(tmp_path, session):
    from echodzpro.readers.io import CancellationToken, Cancelled
    token = CancellationToken()
    path = tmp_path / "previous.echo"
    path.write_bytes(b"previous")
    events = []
    def observe(stage, done, total):
        events.append((done, total))
        if done == total - 1:
            token.cancel()
    with pytest.raises(Cancelled):
        save_project(session, path, token=token, progress=observe)
    count = len(session.entries) + 1
    assert events == [(i, count) for i in range(count)]
    assert path.read_bytes() == b"previous"


@pytest.mark.parametrize("change_stage", ["progress", "fsync"])
def test_save_rejects_late_recording_change(tmp_path, session, monkeypatch, change_stage):
    path = save_project(session, tmp_path / "project.echo")
    before = path.read_bytes()
    source = session.entries[0].path
    edited(session)

    def change_source():
        data = source.read_bytes()
        initial = source.stat()
        source.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        os.utime(source, ns=(initial.st_atime_ns, initial.st_mtime_ns))

    def progress(stage, done, total):
        if change_stage == "progress" and done == total - 1:
            change_source()

    if change_stage == "fsync":
        sync = storage.os.fsync

        def change_after_sync(fd):
            sync(fd)
            change_source()

        monkeypatch.setattr(storage.os, "fsync", change_after_sync)

    with pytest.raises(ProjectError, match="SHA-256|changed during save"):
        save_project(session, path, progress=progress)
    assert path.read_bytes() == before
    assert not list(tmp_path.glob(".echo-*.tmp"))


def test_roundtrip(tmp_path,session):
    edited(session)
    path=save_project(session,tmp_path/"project.echo")
    restored=load_project(path,loader)
    assert restored.active_id=="b"
    for old,new in zip(session.entries,restored.entries,strict=True):
        assert old.id==new.id and old.path==new.path
        assert old.profile.amplitudes.tobytes()==new.profile.amplitudes.tobytes()
        assert storage.dump_catalog(old.catalog)==storage.dump_catalog(new.catalog)
    assert not restored.history("a").can_undo
    assert restored.entries[2].catalog is None
    assert "amplitudes" not in path.read_text()
    c=restored.history("a").current
    np.testing.assert_equal(c.project(2)[0],[1.5,np.nan,3.])
    assert c.get(2).locked and not c.get(2).visible
    assert c.get(2).picks[c.profile.key_at(0)].uncertainty==.2


def test_undo_redo_exact(session):
    h=session.history()
    before=h.current
    after=h.apply("Add",lambda c:c.add())
    assert h.undo_label=="Add" and h.undo() is before
    assert h.redo_label=="Add" and h.redo() is after
    assert h.redo() is after


def test_isolation(session):
    a,b=session.history("a"),session.history("b")
    original=b.current
    a.apply("Add",lambda c:c.add())
    session.select("b")
    assert session.history().undo() is original
    assert a.can_undo
    session.select("a")
    assert session.history().undo() is not None
    assert not b.can_redo


def test_failed_command_keeps_redo(session):
    h=session.history();h.apply("Add",lambda c:c.add()); h.undo()
    before=h.current
    with pytest.raises(ValueError):
        h.apply("Invalid",lambda c:c.edit(1,[(c.profile.key_at(1),Pick(2))]))
    assert h.current is before and h.can_redo and not h.can_undo
    h.apply("No op",lambda c:c)
    assert h.can_redo


def test_divergent_command(session):
    h=session.history();h.apply("Add",lambda c:c.add());h.undo()
    h.apply("Another",lambda c:c.add("Different"))
    assert not h.can_redo


def test_foreign_catalog(session):
    h=session.history()
    with pytest.raises(ValueError):
        h.apply("Bad",lambda c:session.history("b").current)
    assert not h.can_undo


def test_history_count(session):
    h=History(session.history().current,max_commands=2)
    for i in range(5):
        h.apply("Add",lambda c:c.add())
    h.undo();h.undo();assert not h.can_undo
    assert len(h.current.horizons)==4
    h.redo();h.redo();assert len(h.current.horizons)==6


def test_budget_reject(session):
    h=History(session.history().current,max_bytes=1)
    before=h.current
    with pytest.raises(ValueError,match="budget"):
        h.apply("Add",lambda c:c.add())
    assert h.current is before and h.retained_bytes==0

def test_project_explicit_history_limit_is_preserved(session):
    project=Project(session.entries,max_bytes=1)
    history=project.history('a')
    with pytest.raises(ValueError,match='budget'):
        history.apply('Add',lambda c:c.add())
    assert not history.can_undo


def test_budget_evict(session):
    h=History(session.history().current,max_bytes=10000)
    for i in range(4):
        h.apply("Rename",lambda c:c.properties(1,name=f"Name {i}"))
        assert h.retained_bytes<=10000
    h.undo()
    assert h.retained_bytes<=10000


def test_reentrant_command(session):
    h=session.history()
    with pytest.raises(RuntimeError):
        h.apply("Bad",lambda c:h.undo())
    assert not h.can_undo


def test_sidevu_no_history(session):
    with pytest.raises(ValueError,match="SideVu"):session.history("side")


def test_relocate(tmp_path,session):
    path=save_project(session,tmp_path/"project.echo")
    original=session.entries[0].path
    moved=tmp_path/"new.dat";original.rename(moved)
    with pytest.raises(ProjectError):load_project(path,loader)
    new=load_project(path,loader,relocations={session.entries[0].profile.source.sha256:moved})
    assert new.entries[0].path==moved


def test_move_folder(tmp_path,session):
    path=save_project(session,tmp_path/"project.echo")
    moved=tmp_path/"moved";moved.mkdir()
    for p in (path,session.entries[0].path,session.entries[1].path):
        shutil.move(p,moved/p.name)
    assert load_project(moved/path.name,loader).entries[0].path==moved/"source.dat"


def test_modified_source(tmp_path,session):
    path=save_project(session,tmp_path/"project.echo")
    session.entries[0].path.write_bytes(b"different data")
    with pytest.raises(ProjectError,match="SHA-256"):load_project(path,loader)
    before=path.read_bytes()
    with pytest.raises(ProjectError):save_project(session,path)
    assert path.read_bytes()==before


def test_loader_mismatch(tmp_path,session):
    path=save_project(session,tmp_path/"project.echo")
    with pytest.raises(ProjectError,match="differs"):
        load_project(path,lambda p,s,m:make(p,m,s.stream,changed=True))


def test_atomic_failure(tmp_path,session,monkeypatch):
    path=save_project(session,tmp_path/"project.echo")
    before=path.read_bytes();edited(session)
    def fail(*args):raise OSError("simulated disk failure")
    monkeypatch.setattr(storage.os,"replace",fail)
    with pytest.raises(OSError):save_project(session,path)
    assert path.read_bytes()==before and not list(tmp_path.glob(".echo-*.tmp"))


def test_source_overwrite(tmp_path):
    p=tmp_path/"original.echo";p.write_bytes(b"original")
    project=Project([Entry.create("a",p,make(p))])
    with pytest.raises(ProjectError,match="overwrite"):save_project(project,p)
    assert p.read_bytes()==b"original"


def test_source_hardlink(tmp_path,session):
    p=tmp_path/"alias.echo"
    p.hardlink_to(session.entries[0].path)
    with pytest.raises(ProjectError,match="overwrite"):save_project(session,p)


def test_source_symlink(tmp_path,session):
    p=tmp_path/"alias.echo"
    try:p.symlink_to(session.entries[0].path)
    except OSError:pytest.skip("Symlink creation unavailable")
    with pytest.raises(ProjectError,match="symbolic"):save_project(session,p)


@pytest.mark.parametrize("mutation",[
    lambda d:d.update(schema=3),
    lambda d:d.update(schema=True),
    lambda d:d.update(active="missing"),
    lambda d:d.update(profiles=[]),
    lambda d:d["profiles"].append(d["profiles"][0]),
    lambda d:d["profiles"][0].update(fingerprint="wrong"),
    lambda d:d["profiles"][0].update(relative="true"),
    lambda d:d["profiles"][0]["catalog"].update(unit="m"),
    lambda d:d["profiles"][0]["catalog"].update(active=99),
    lambda d:d["profiles"][0]["catalog"].update(next_id=1),
    lambda d:d["profiles"][0]["catalog"]["horizons"][0].update(role="bathymetry"),
    lambda d:d["profiles"][0]["catalog"]["horizons"][1].update(picks=[[999,1,"manual",None]]),
    lambda d:d["profiles"][0]["catalog"]["horizons"][1].update(picks=[[30,2,"manual",None]]),
    lambda d:d["profiles"][0]["catalog"]["horizons"][1].update(picks=[[10,1,"manual",None],[10,2,"manual",None]]),
    lambda d:d["profiles"][0]["catalog"]["horizons"][1].update(locked=1),
    lambda d:d["profiles"][0]["catalog"]["horizons"][1].update(color="red"),
    lambda d:d["profiles"][1]["catalog"]["horizons"][0].update(role="horizon"),
    lambda d:d["profiles"][2].update(catalog={}),
    lambda d:d.update(executable="malicious.py"),
])
def test_invalid_manifest(tmp_path,session,mutation):
    path=save_project(edited(session),tmp_path/"project.echo")
    data=json.loads(path.read_text());mutation(data);path.write_text(json.dumps(data))
    with pytest.raises(ProjectError):load_project(path,loader)


@pytest.mark.parametrize("raw",[b"{",b'{"schema":1,"schema":1}',b'{"a":NaN}',b"[]"])
def test_invalid_json(tmp_path,raw):
    p=tmp_path/"bad.echo";p.write_bytes(raw)
    with pytest.raises(ProjectError):load_project(p,loader)


def test_manifest_limit(tmp_path,session,monkeypatch):
    p=save_project(session,tmp_path/"project.echo")
    old=p.read_bytes();monkeypatch.setattr(storage,"MAX_MANIFEST_BYTES",32)
    with pytest.raises(ProjectError):load_project(p,loader)
    with pytest.raises(ProjectError):save_project(session,p)
    assert p.read_bytes()==old


def test_deleted_horizon_ids_preserved(tmp_path,session):
    h=session.history()
    h.apply("Add",lambda c:c.add().add().delete(2))
    p=save_project(session,tmp_path/"project.echo")
    c=load_project(p,loader).history().current
    assert [x.id for x in c.horizons]==[1,3]
    assert c.add().active_id==4
