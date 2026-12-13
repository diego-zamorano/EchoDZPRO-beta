import numpy as np
from PySide6.QtWidgets import QFileDialog, QMessageBox
from echodzpro.readers.rsd_project import import_recording
from echodzpro.ui.main import MainWindow


def window_with_air(qtbot, tmp_path, monkeypatch):
    from echodzpro.ui.qt_tiles import TileLayer
    monkeypatch.setattr(TileLayer, "schedule", lambda *a: None)
    data = tmp_path / "flight.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    project = import_recording(data, dat_options={"samples": 8, "dt_ns": 2.5}).project
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.session.attach(project)
    window.refresh()
    return window, project


def test_attach_open_airborne_csv(qtbot, tmp_path, monkeypatch):
    from echodzpro.ui import coordinate_settings
    window, project = window_with_air(qtbot, tmp_path, monkeypatch)
    nav = tmp_path / "track.csv"
    nav.write_text("1,2,3,1\n4,5,6,2\n7,8,9,3\n")
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(nav), ""))
    chosen = []
    monkeypatch.setattr(coordinate_settings, "select_reference", lambda *a: chosen.append(True))
    assert window.actions["air_navigation"].isEnabled()
    window.actions["air_navigation"].trigger()
    np.testing.assert_array_equal(window.session.active.profile.coordinates.x, [1, 4, 7])
    assert chosen and window._dirty
    assert not window.actions["air_navigation"].isEnabled()


def test_attach_cancel_confirmation(qtbot, tmp_path, monkeypatch):
    window, project = window_with_air(qtbot, tmp_path, monkeypatch)
    original = window.session.active.profile
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
    window.actions["air_navigation"].trigger()
    assert window.session.active.profile is original
    assert not window._dirty


def test_attach_rejects_changed_session(qtbot, tmp_path, monkeypatch):
    from echodzpro.ui.qt_air_navigation import NavigationDialog
    from echodzpro.readers.airborne_navigation import prepare_airborne_navigation
    from echodzpro.readers.io import CancellationToken
    window, project = window_with_air(qtbot, tmp_path, monkeypatch)
    original = window.session.active.profile
    nav = tmp_path / "track.csv"
    nav.write_text("1,2,3,1\n4,5,6,2\n7,8,9,3\n")
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(nav), ""))
    def execute(dialog):
        token = CancellationToken()
        result = prepare_airborne_navigation(original, nav, token=token)
        window.session.project = None
        return result, token
    monkeypatch.setattr(NavigationDialog, "execute", execute)
    window.actions["air_navigation"].trigger()
    assert project.entries[0].profile is original
    assert not window._dirty


def test_worker_cancel_leaves_profile_unchanged(qtbot, tmp_path, monkeypatch):
    import time
    from PySide6.QtCore import QTimer
    from echodzpro.ui.qt_air_navigation import NavigationDialog
    from echodzpro.readers import airborne_navigation
    from echodzpro.readers.io import Cancelled
    window, project = window_with_air(qtbot, tmp_path, monkeypatch)
    original = window.session.active.profile
    def prepare(profile, path, *, token):
        while True:
            token.check()
            time.sleep(0.005)
    monkeypatch.setattr(airborne_navigation, "prepare_airborne_navigation", prepare)
    dialog = NavigationDialog(original, str(tmp_path / "track.csv"), window)
    qtbot.addWidget(dialog)
    QTimer.singleShot(50, dialog.cancel.click)
    import pytest
    with pytest.raises(Cancelled):
        dialog.execute()
    assert not dialog.worker.isRunning()
    assert project.entries[0].profile is original
