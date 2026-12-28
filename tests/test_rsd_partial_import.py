from pathlib import Path
import pytest

from echodzpro.readers.io import BudgetExceeded, CancellationToken, Cancelled
from echodzpro.readers.rsd_project import import_many
from echodzpro.ui.qt_import import ImportWorker
from test_rsd_project import files
from test_qt_main import window


def test_worker_loads_valid_files_around_corrupt_file(tmp_path):
    a, b = files(tmp_path)
    bad = tmp_path / 'bad.RSD'
    bad.write_bytes(b'broken')
    originals = {p: p.read_bytes() for p in (a, bad, b)}
    worker = ImportWorker([a, bad, b], operation='many')
    worker.run()
    assert worker.error is None
    assert len({e.path for e in worker.result.project.entries}) == 2
    assert worker.result.failures[0][0] == str(bad.resolve())
    assert worker.result.failures[0][1]
    assert all(p.read_bytes() == content for p, content in originals.items())


@pytest.mark.parametrize('operation', ['many', 'append'])
def test_mixed_batch_keeps_valid_txt_when_rsd_is_corrupt(tmp_path, operation):
    from test_bubbles_txt import make
    a, b = files(tmp_path)
    txt = make(tmp_path)
    bad = tmp_path / 'bad.rsd'; bad.write_bytes(b'broken')
    before = {p:p.read_bytes() for p in (a,b,txt,bad)}
    existing = import_many([a]).project if operation == 'append' else None
    paths = [bad, txt, b]
    worker = ImportWorker(paths, operation=operation, project=existing)
    worker.run()
    assert worker.error is None
    assert {entry.path for entry in worker.result.project.entries} == {txt.resolve(),b.resolve()}
    assert len(worker.result.failures) == 1 and worker.result.failures[0][0] == str(bad.resolve())
    if existing is not None: assert {entry.path for entry in existing.entries} == {a.resolve()}
    assert all(path.read_bytes()==content for path,content in before.items())

@pytest.mark.parametrize('operation', ['many', 'append'])
def test_batch_keeps_valid_txt_around_bad_txt_and_unpaired_reflex(tmp_path, operation):
    from test_bubbles_txt import line
    a, _ = files(tmp_path)
    first = tmp_path/'one.txt'; first.write_bytes(b'SAMPLERATE 8000\n'+line(utc='120000'))
    second = tmp_path/'two.txt'; second.write_bytes(b'SAMPLERATE 8000\n'+line(utc='120001'))
    bad = tmp_path/'bad.txt'; bad.write_bytes(b'SAMPLERATE 8000\nTRAZA broken\n')
    orphan = tmp_path/'missing.par'; orphan.write_bytes(b'broken')
    paths=[first,bad,orphan,second]; before={p:p.read_bytes() for p in paths}
    existing=import_many([a]).project if operation=='append' else None
    worker=ImportWorker(paths,operation=operation,project=existing);worker.run()
    assert worker.error is None
    assert {e.path for e in worker.result.project.entries}=={first.resolve(),second.resolve()}
    assert {Path(p).name for p,_ in worker.result.failures}=={'bad.txt','missing.par'}
    assert all(p.read_bytes()==data for p,data in before.items())


def test_all_invalid_and_append_preserves_existing(tmp_path):
    a, b = files(tmp_path)
    existing = import_many([a]).project
    old = existing.entries
    b.write_bytes(b'broken')
    with pytest.raises(ValueError, match='No recordings were imported'):
        import_many([b], existing=existing, allow_partial_rsd=True)
    assert existing.entries == old


def test_append_skips_duplicate_and_loads_remaining(tmp_path):
    a, b = files(tmp_path)
    existing = import_many([a]).project
    worker = ImportWorker([a, b], operation='append', project=existing)
    worker.run()
    assert worker.error is None
    assert len(worker.result.failures) == 1
    assert {e.path for e in worker.result.project.entries} == {b.resolve()}
    assert {e.path for e in existing.entries} == {a.resolve()}


def test_cancel_after_success_aborts_batch(tmp_path):
    a, b = files(tmp_path)
    token = CancellationToken()
    def progress(stage, done, total):
        if stage.startswith('File 2'):
            token.cancel()
    with pytest.raises(Cancelled):
        import_many([a, b], token=token, progress=progress, allow_partial_rsd=True)


def test_failed_large_file_does_not_prevent_smaller_file(tmp_path, monkeypatch):
    from echodzpro.readers import rsd_project
    a, b = files(tmp_path)
    original = rsd_project.import_rsd
    def importer(path, **kwargs):
        if path == a.resolve():
            raise BudgetExceeded('too large')
        return original(path, **kwargs)
    monkeypatch.setattr(rsd_project, 'import_rsd', importer)
    result = import_many([a, b], allow_partial_rsd=True)
    assert result.failures == ((str(a.resolve()), 'too large'),)
    assert {e.path for e in result.project.entries} == {b.resolve()}


def test_window_reports_failed_file_after_loading_good_files(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    a, b = files(tmp_path)
    bad = tmp_path / 'bad.rsd'
    bad.write_bytes(b'broken')
    messages = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda parent, title, message: messages.append((title, message)))
    window._import_transaction([str(a), str(bad), str(b)], 'many')
    assert {e.path for e in window.session.entries} == {a.resolve(), b.resolve()}
    assert len(messages) == 1
    assert 'bad.rsd' in messages[0][1]


def test_window_reports_bad_rsd_in_mixed_batch(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from test_bubbles_txt import make
    a, _ = files(tmp_path)
    txt = make(tmp_path)
    bad = tmp_path / 'bad.rsd'; bad.write_bytes(b'broken')
    messages = []
    monkeypatch.setattr(QMessageBox, 'warning', lambda parent, title, message: messages.append((title, message)))
    window._import_transaction([str(a), str(bad), str(txt)], 'many')
    assert {e.path for e in window.session.entries} == {a.resolve(), txt.resolve()}
    assert len(messages) == 1 and 'bad.rsd' in messages[0][1]


def test_window_keeps_good_txt_after_bad_txt_and_unpaired_header(window,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from test_bubbles_txt import line
    good=tmp_path/'good.txt';good.write_bytes(b'SAMPLERATE 8000\n'+line(utc='120000'))
    bad=tmp_path/'bad.txt';bad.write_bytes(b'SAMPLERATE 8000\nTRAZA broken\n')
    orphan=tmp_path/'missing.par';orphan.write_bytes(b'broken')
    messages=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,message:messages.append((title,message)))
    window._import_transaction([str(bad),str(orphan),str(good)],'many')
    assert {e.path for e in window.session.entries}=={good.resolve()}
    assert len(messages)==1 and 'bad.txt' in messages[0][1] and 'missing.par' in messages[0][1]
