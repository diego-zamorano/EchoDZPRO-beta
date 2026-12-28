import hashlib

import numpy as np


def test_surface_import_and_toggle(tmp_path, qtbot, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.main import MainWindow

    data = tmp_path / "line.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    project = import_recording(data, dat_options={"samples": 8, "dt_ns": 2.5}).project
    csv = tmp_path / "surface.csv"
    csv.write_text("trace,surface_ns\n1,2.5\n2,5\n3,\n")
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda window: setattr(window, "_dirty", False))
    w.attach_project(project)
    right = w.plot.getAxis("right")
    assert "Ice equivalent" in right.labelText and "instrument time" in right.labelText
    assert w.actions["gpr_display"].isEnabled()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(csv), ""))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: (_ for _ in ()).throw(AssertionError(args)))
    w.load_airborne_surface()
    assert w.plot.airborne_surface_active
    assert "surface-relative" in right.labelText
    assert project.entries[0].surface_csv_sha256 == hashlib.sha256(csv.read_bytes()).hexdigest()
    assert w._dirty
    w.actions["show_surface_relative"].trigger()
    assert not w.plot.airborne_surface_active
    w.actions["show_surface_relative"].trigger()
    assert w.plot.airborne_surface_active


def test_surface_import_discards_changed_session(tmp_path, qtbot, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.readers.airborne_surface_csv import read_surface_csv
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_airborne_surface import SurfaceImportDialog

    data = tmp_path / "line.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    project = import_recording(data, dat_options={"samples": 8, "dt_ns": 2.5}).project
    csv = tmp_path / "surface.csv"
    csv.write_text("trace,surface_ns\n1,2.5\n")
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda window: setattr(window, "_dirty", False))
    w.attach_project(project)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(csv), ""))
    def changed(dialog):
        result = read_surface_csv(csv, dialog.worker.profile)
        w.session.clear()
        return result
    monkeypatch.setattr(SurfaceImportDialog, "execute", changed)
    w.load_airborne_surface()
    assert project.entries[0].surface_reference is None
    assert not w._dirty


def test_surface_import_rolls_back_refresh_failure(tmp_path, qtbot, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.readers.airborne_surface_csv import read_surface_csv
    from echodzpro.ui.main import MainWindow

    data = tmp_path / "line.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    project = import_recording(data, dat_options={"samples": 8, "dt_ns": 2.5}).project
    old_csv = tmp_path / "old.csv"
    old_csv.write_text("trace,surface_ns\n1,2.5\n")
    old, digest = read_surface_csv(old_csv, project.entries[0].profile)
    project.set_surface_reference(project.entries[0].id, old, csv_sha256=digest)
    new_csv = tmp_path / "new.csv"
    new_csv.write_text("trace,surface_ns\n1,5\n")
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda window: setattr(window, "_dirty", False))
    w.attach_project(project)
    w.actions["show_surface_relative"].trigger()
    assert w.plot.airborne_surface_active
    before = tuple(tuple(axis) for axis in w.plot.getViewBox().viewRange())
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(new_csv), ""))
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))
    original_refresh = w.refresh
    def failed_refresh():
        original_refresh()
        raise RuntimeError("injected refresh failure")
    monkeypatch.setattr(w, "refresh", failed_refresh)
    w.load_airborne_surface()
    assert warnings and "injected refresh failure" in str(warnings[0])
    assert project.entries[0].surface_reference is old
    assert project.entries[0].surface_csv_sha256 == digest
    assert not w._dirty and w.actions["show_surface_relative"].isChecked()
    assert w.plot.airborne_surface_active and w.plot._surface_view.reference is old
    np.testing.assert_allclose(w.plot.getViewBox().viewRange(), before)
    monkeypatch.setattr(w, "refresh", original_refresh)


def test_annotations_hidden_and_protected_in_surface_mode(tmp_path, qtbot):
    from echodzpro.annotations import Mark
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.readers.airborne_surface_csv import read_surface_csv
    from echodzpro.ui.main import MainWindow

    data = tmp_path / "line.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    project = import_recording(data, dat_options={"samples": 8, "dt_ns": 2.5}).project
    csv = tmp_path / "surface.csv"
    csv.write_text("trace,surface_ns\n1,2.5\n")
    reference, digest = read_surface_csv(csv, project.entries[0].profile)
    entry = project.entries[0]
    project.set_surface_reference(entry.id, reference, csv_sha256=digest)
    mark = Mark("brush", "#ff3030", ((1., 2.5),))
    project.set_marks(entry.id, False, (mark,))
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda window: setattr(window, "_dirty", False))
    w.attach_project(project)
    assert w.plot.annotation_tool.items and all(item.isVisible() for item in w.plot.annotation_tool.items)
    w.actions["show_surface_relative"].trigger()
    assert all(not item.isVisible() for item in w.plot.annotation_tool.items)
    assert all(not w.actions[key].isEnabled() for key in ("brush", "waypoint", "annotation_erase", "clear_annotations"))
    w.actions["show_surface_relative"].trigger()
    assert project.marks(entry.id, False) == (mark,)
    assert all(item.isVisible() for item in w.plot.annotation_tool.items)
    assert w.actions["brush"].isEnabled()


def test_navigation_update_preserves_instrument_zoom_and_map_marks(tmp_path, qtbot, monkeypatch):
    from echodzpro.annotations import Mark
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.readers.airborne_surface_csv import read_surface_csv
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer

    monkeypatch.setattr(TileLayer, "schedule", lambda *args: None)
    data = tmp_path / "line.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    project = import_recording(data, dat_options={"samples": 8, "dt_ns": 2.5}).project
    csv = tmp_path / "surface.csv"
    csv.write_text("trace,surface_ns\n1,1000\n2,1000\n3,1000\n")
    reference, digest = read_surface_csv(csv, project.entries[0].profile)
    entry = project.entries[0]
    project.set_surface_reference(entry.id, reference, csv_sha256=digest)
    mark = Mark("poi", "#ff3030", ((1., 10.),), "mark")
    project.set_marks(entry.id, False, (mark,))
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda window: setattr(window, "_dirty", False))
    w.attach_project(project)
    w.plot._set_range(((0, 2), (4, 12)))
    native_range = w.plot.getViewBox().viewRange()
    w.actions["show_surface_relative"].trigger()
    nav = tmp_path / "nav.csv"
    nav.write_text("630000,6164000,1500,1\n630001,6164001,1502,2\n630002,6164002,1504,3\n")
    project.attach_airborne_navigation(entry.id, nav)
    w.refresh()
    assert w.plot.airborne_surface_active
    flag, name = w.track_plot._mark_items
    assert flag.isVisible()
    assert name.toPlainText() == mark.label
    assert project.marks(entry.id, False) == (mark,)
    w.actions["show_surface_relative"].trigger()
    np.testing.assert_allclose(w.plot.getViewBox().viewRange(), native_range)


def test_attach_project_does_not_enable_extreme_surface(tmp_path, qtbot):
    from echodzpro.airborne_surface import SurfaceReference
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.main import MainWindow

    data = tmp_path / "line.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    project = import_recording(data, dat_options={"samples": 8, "dt_ns": 2.5}).project
    entry = project.entries[0]
    ref = SurfaceReference([entry.profile.key_at(i) for i in range(3)], [1e300] * 3)
    project.set_surface_reference(entry.id, ref)
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda window: setattr(window, "_dirty", False))
    w.actions["show_surface_relative"].setChecked(True)
    w.attach_project(project)
    assert w.session.project is project
    assert not w.plot.airborne_surface_active
    assert not w.actions["show_surface_relative"].isChecked()
