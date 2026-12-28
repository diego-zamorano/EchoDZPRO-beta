import numpy as np
import hashlib
import os
from pathlib import Path
import pytest
from PySide6.QtCore import QSettings
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer
from test_segy_delay_preflight import fixture


def test_import_seg_variable_delay_in_gui(qtbot,tmp_path,monkeypatch):
    path=fixture(tmp_path/'variable.seg')
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow()
    w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show()
    w._import_transaction(str(path),'import')
    assert w.session.active is not None
    profile=w.session.active.profile
    assert profile.segy_delays_ms==(-2,0,3)
    assert profile.shape==(104,3)
    assert profile.sample_axes[0].values[0]==-2
    assert np.array_equal(profile.valid_mask.sum(axis=0),[4,4,4])
    assert w.plot.profile is profile


def test_real_seg_in_gui_preserves_source(qtbot,tmp_path,monkeypatch):
    source=os.environ.get('ECHODZPRO_VARIABLE_SEG')
    if not source:pytest.skip('Real variable-delay SEG-Y not configured')
    path=Path(source)
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest()
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow()
    w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w._import_transaction(str(path),'import')
    profile=w.session.active.profile
    assert profile.shape==(5700,1067)
    assert min(profile.segy_delays_ms)==-7 and max(profile.segy_delays_ms)==228
    assert np.all(profile.valid_mask.sum(axis=0)==1000)
    assert w.track_plot.active_track is not None
    assert not w.plot.grab().isNull()
    from echodzpro.projects import save_project
    from echodzpro.readers.rsd_project import reopen_rsd
    saved=save_project(w.session.project,tmp_path/'real.echo')
    restored=reopen_rsd(saved,mixed=True,cache_directory=tmp_path).project.entries[0].profile
    assert restored.segy_delays_ms==profile.segy_delays_ms
    np.testing.assert_array_equal(restored.sample_axes[0].values,profile.sample_axes[0].values)
    np.testing.assert_array_equal(restored.valid_mask,profile.valid_mask)
    np.testing.assert_array_equal(restored.amplitudes[:,[0,profile.shape[1]//2,-1]],
                                  profile.amplitudes[:,[0,profile.shape[1]//2,-1]])
    assert digest()==before


def test_original_segy_export_is_exact_copy(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QFileDialog,QInputDialog,QMessageBox
    from echodzpro.ui.qt_export import export_active
    path=fixture(tmp_path/'original.seg'); original=path.read_bytes()
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow()
    w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w._import_transaction(str(path),'import')
    target=tmp_path/'copied.sgy'
    monkeypatch.setattr(QInputDialog,'getItem',lambda *a,**k:('Original SEG-Y',True))
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),''))
    notices=[]
    def confirm(*args,**kwargs):
        notices.append(args[2])
        return QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox,'question',confirm)
    monkeypatch.setattr(QMessageBox,'warning',lambda *a,**k:pytest.fail(str(a)))
    export_active(w)
    assert target.read_bytes()==original and path.read_bytes()==original
    assert len(notices)==1 and 'not embedded' in notices[0]


def test_filtered_segy_export_preserves_delays(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QFileDialog,QInputDialog,QMessageBox
    from echodzpro.processing import Operation
    from echodzpro.ui.qt_export import export_active
    from echodzpro.readers.seismic_extended import read_extended
    path=fixture(tmp_path/'original.seg'); original=path.read_bytes()
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow()
    w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w._import_transaction(str(path),'import')
    entry=w.session.active
    history=w.session.project.processing_history(entry.id)
    history.apply(lambda stack:stack.add(Operation.GAIN,2))
    w.refresh()
    target=tmp_path/'filtered.sgy'
    monkeypatch.setattr(QInputDialog,'getItem',lambda *a,**k:('Filtered SEG-Y',True))
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),''))
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox,'warning',lambda *a,**k:pytest.fail(str(a)))
    export_active(w)
    output=read_extended(target)
    assert output.segy_delays_ms==entry.profile.segy_delays_ms
    np.testing.assert_array_equal(output.valid_mask,entry.profile.valid_mask)
    np.testing.assert_array_equal(output.amplitudes[output.valid_mask],entry.profile.amplitudes[entry.profile.valid_mask]*2)
    assert path.read_bytes()==original
