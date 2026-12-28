import os
from pathlib import Path
import pytest
from echodzpro.projects.rsd_cut_experimental import export_interval
from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.readers.rsd import index_rsd
from test_rsd_index import head, record, fields, u, v


def test_interval_preserves_records_and_source(tmp_path):
    recs = [record(20, 1, tick=100), record(11, 2, tick=200),
            record(13, 3, tick=200), record(9, 4, tick=300)]
    source = tmp_path/'in.rsd'; raw = head()+b''.join(recs); source.write_bytes(raw)
    dest = tmp_path/'out.rsd'
    export_interval(source, dest, 200, 300)
    assert dest.read_bytes() == head()+recs[1]+recs[2]
    assert source.read_bytes() == raw
    with pytest.raises(FileExistsError): export_interval(source, dest, 100, 301)


def test_cancel_before_export_leaves_no_destination(tmp_path):
    source=tmp_path/'in.rsd'; source.write_bytes(head()+record(tick=1))
    dest=tmp_path/'out.rsd'; token=CancellationToken(); token.cancel()
    with pytest.raises(Cancelled): export_interval(source,dest,0,2,token=token)
    assert not dest.exists()


def test_cancel_during_copy_removes_staged_output(tmp_path, monkeypatch):
    from echodzpro.readers.io import ByteSource
    source=tmp_path/'in.rsd'; source.write_bytes(head()+record(tick=1)+record(tick=2))
    original=source.read_bytes(); dest=tmp_path/'out.rsd'; token=CancellationToken()
    read=ByteSource.read
    def interrupted(self, offset, size, **kwargs):
        if offset == 0 and size == len(head()):
            token.cancel()
        return read(self, offset, size, **kwargs)
    monkeypatch.setattr(ByteSource, 'read', interrupted)
    with pytest.raises(Cancelled): export_interval(source,dest,0,3,token=token)
    assert not dest.exists() and source.read_bytes()==original
    assert sorted(p.name for p in tmp_path.iterdir()) == ['in.rsd']


def test_rsd_cut_dialog_exports_selected_interval(tmp_path, qtbot, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_cut import RSDCutDialog
    from echodzpro.ui.qt_tiles import TileLayer
    import echodzpro.ui.qt_cut as cut_ui
    source = tmp_path/'in.rsd'
    source.write_bytes(head()+b''.join(record(tick=t) for t in (100, 200, 300, 400)))
    original = source.read_bytes()
    project = import_recording(source).project
    monkeypatch.setattr(TileLayer, 'schedule', lambda *args: None)
    window = MainWindow(); qtbot.addWidget(window); window.attach_project(project)
    assert window.actions['cut'].isEnabled()
    dialog = RSDCutDialog(window, project.entries[0]); qtbot.addWidget(dialog)
    output = tmp_path/'cut.rsd'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **kw: (str(output), ''))
    monkeypatch.setattr(QMessageBox, 'information', lambda *a, **kw: None)
    class Immediate:
        def __init__(self, job, parent):
            from PySide6.QtWidgets import QProgressBar
            self.job = job; self.bar = QProgressBar(parent)
        def execute(self):
            return self.job(CancellationToken(), lambda *a: None)
        def deleteLater(self):
            self.bar.deleteLater()
    monkeypatch.setattr(cut_ui, 'ExportDialog', Immediate)
    dialog.first.setValue(2); dialog.last.setValue(3); dialog._keep()
    assert output.exists()
    assert index_rsd(output).records['time_raw'].tolist() == [200, 300]
    assert source.read_bytes() == original


def test_real_rsd_interval(tmp_path):
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name: pytest.skip('Real RSD not configured')
    source=Path(name); before=index_rsd(source)
    times=before.records['time_raw']
    if (times < 0).any(): pytest.skip('Source has records with no timestamp')
    lo=int(times.min()); hi=lo+1000
    dest=tmp_path/'segment.rsd'; export_interval(source,dest,lo,hi)
    after=index_rsd(dest); expected=before.records[(times>=lo)&(times<hi)]
    assert after.records['time_raw'].tolist()==expected['time_raw'].tolist()
    assert index_rsd(source).source_sha256==before.source_sha256


def test_real_rsd_segment_reopens_all_channels(tmp_path):
    import numpy as np
    from echodzpro.readers.traditional import import_rsd
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name: pytest.skip('Real RSD not configured')
    source=Path(name)
    original=import_rsd(source, cache_directory=tmp_path).project
    primary=original.entries[0].profile
    times=primary.trace_axes[0].values
    lo=int(times[100]); hi=int(times[min(200,len(times)-1)])+1
    dest=tmp_path/'cut.rsd'; export_interval(source,dest,lo,hi)
    reopened=import_rsd(dest, cache_directory=tmp_path).project
    by_stream={e.profile.source.stream:e.profile for e in reopened.entries}
    assert set(by_stream)=={e.profile.source.stream for e in original.entries}
    for entry in original.entries:
        p=entry.profile; q=by_stream[p.source.stream]
        selected=np.flatnonzero((p.trace_axes[0].values>=lo)&(p.trace_axes[0].values<hi))
        np.testing.assert_array_equal(q.trace_axes[0].values,p.trace_axes[0].values[selected])
        np.testing.assert_array_equal(q.amplitudes,p.amplitudes[:,selected])
        np.testing.assert_array_equal(q.valid_mask,p.valid_mask[:,selected])
