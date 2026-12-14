import os
from pathlib import Path
import hashlib
import numpy as np
import pytest

from echodzpro.readers.airborne_navigation import prepare_airborne_navigation, read_navigation
from echodzpro.readers.airborne import read_airborne
from echodzpro.readers.io import InvalidRecording, Cancelled, CancellationToken


def test_navigation_validation(tmp_path):
    path = tmp_path/"track.csv"
    path.write_text("630000,6164000,1500,1\n630001,6164001,1502,2\n")
    c, digest = read_navigation(path,2)
    assert c.crs is None and c.vertical_reference is None
    np.testing.assert_array_equal(c.x,[630000,630001])
    np.testing.assert_array_equal(c.z,[1500,1502])
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
    for data in ("630000,6164000,1500,2\n", "nan,6164000,1500,1\n", "1,2,3,1\n4,5,6,2\n"):
        path.write_text(data)
        with pytest.raises(InvalidRecording):
            read_navigation(path,1)
    token = CancellationToken()
    token.cancel()
    with pytest.raises(Cancelled):
        read_navigation(path,1,token=token)


def test_real_navigation_read_only():
    root = os.environ.get("ECHODZPRO_AIR")
    if not root:
        pytest.skip("Requires airborne field navigation")
    path = Path(root)/"DGA_20190520_134704_0001.ad2.csv"
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    coordinates, digest = read_navigation(path,3189)
    assert digest == before == hashlib.sha256(path.read_bytes()).hexdigest()
    assert coordinates.x[0] == 593943.01
    assert coordinates.y[0] == 4827436.46
    assert coordinates.z[0] == 554.98


@pytest.mark.parametrize("invalid_fields", [
    {"sha256": None},
    {"sha256": "invalid"},
    {"z": [float("nan"), 1502, 1504]},
    {"x": [630000], "y": [6164000], "z": [1500]},
])
def test_airborne_rejects_invalid_saved_navigation(tmp_path, invalid_fields):
    data = tmp_path / "flight.ad2.bin"
    np.arange(24, dtype="<f4").tofile(data)
    saved = dict(x=[630000, 630001, 630002], y=[6164000, 6164001, 6164002],
                 z=[1500, 1502, 1504], sha256="a" * 64)
    saved.update(invalid_fields)
    with pytest.raises(InvalidRecording, match="Invalid saved airborne navigation"):
        read_airborne(data, samples=8, dt_ns=2.5, navigation_metadata=saved)


def test_explicit_navigation_project_roundtrip(tmp_path):
    from echodzpro.readers.rsd_project import import_recording,reopen_rsd
    from echodzpro.projects import save_project
    data = tmp_path/"flight.ad2.bin"
    np.arange(24,dtype="<f4").tofile(data)
    nav = tmp_path/"flight.csv"
    nav.write_text("630000,6164000,1500,1\n630001,6164001,1502,2\n630002,6164002,1504,3\n")
    options=dict(samples=8,dt_ns=2.5,navigation_path=str(nav))
    project=import_recording(data,dat_options=options).project
    original=project.entries[0].profile
    from echodzpro.airborne_geometry import AirReference
    reference=AirReference(100.,.3,"WGS 84 ellipsoidal height")
    project.set_air_reference(project.active_id,reference)
    assert original.navigation_sha256 == hashlib.sha256(nav.read_bytes()).hexdigest()
    target=save_project(project,tmp_path/"flight.echo")
    nav.unlink()
    reopened_project=reopen_rsd(target,mixed=True).project
    reopened=reopened_project.entries[0].profile
    np.testing.assert_array_equal(reopened.coordinates.x,original.coordinates.x)
    np.testing.assert_array_equal(reopened.coordinates.z,original.coordinates.z)
    assert reopened.navigation_sha256 == original.navigation_sha256
    assert reopened.coordinates.crs is None
    assert reopened_project.air_reference(reopened_project.active_id)==reference
    import json
    from echodzpro.projects.storage import ProjectError
    payload=json.loads(target.read_text())
    payload["profiles"][0]["air_reference"]["air_velocity_m_per_ns"]=-1
    target.write_text(json.dumps(payload))
    with pytest.raises(ProjectError):
        reopen_rsd(target,mixed=True)


def test_crs_is_scoped_to_navigation_identity(tmp_path):
    from PySide6.QtCore import QSettings
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.coordinate_settings import key,reference
    data=tmp_path/"flight.ad2.bin"
    np.arange(24,dtype="<f4").tofile(data)
    entries=[]
    for i in (0,1):
        nav=tmp_path/f"nav{i}.csv"
        nav.write_text("".join(f"{630000+j+i*100},6164000,1500,{j+1}\n" for j in range(3)))
        entries.append(import_recording(data,dat_options=dict(samples=8,dt_ns=2.5,
                        navigation_path=str(nav))).project)
    a,b=(p.entries[0].profile for p in entries)
    settings=QSettings(str(tmp_path/"map.ini"),QSettings.Format.IniFormat)
    settings.setValue(key(a),"EPSG:32718")
    assert key(a)!=key(b)
    assert reference(a,entries[0],settings)=="EPSG:32718"
    assert reference(b,entries[1],settings) is None


def test_append_preserves_air_reference(tmp_path):
    from echodzpro.airborne_geometry import AirReference
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.session import Session
    projects=[]
    for index in range(2):
        path=tmp_path/f"flight{index}.ad1.bin"
        (np.arange(24,dtype="<f4")+index).tofile(path)
        projects.append(import_recording(path,dat_options=dict(samples=8,dt_ns=2.5)).project)
    ref=AirReference(100.,.3,"ellipsoid")
    projects[1].set_air_reference(projects[1].active_id,ref)
    session=Session()
    session.attach(projects[0])
    session.append(projects[1])
    assert session.project.air_reference(projects[1].active_id)==ref


def test_attach_navigation_to_open_airborne_project(tmp_path):
    from echodzpro.airborne_geometry import AirReference
    from echodzpro.picking.catalog import Pick
    from echodzpro.projects import save_project
    from echodzpro.projects.storage import fingerprint
    from echodzpro.readers.rsd_project import import_recording, reopen_rsd
    from echodzpro.ui.session_history import SessionHistory, record_change

    data = tmp_path / "flight.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    original_bytes = data.read_bytes()
    project = import_recording(data, dat_options=dict(samples=8, dt_ns=2.5)).project
    entry = project.entries[0]
    history = project.processing_history(entry.id)
    picking = project.history(entry.id)
    journal = SessionHistory()
    empty = picking.current
    first_key, second_key = (entry.profile.key_at(j) for j in (0, 1))
    first = picking.apply("First pick", lambda c: c.edit(1, [(first_key, Pick(5.))]))
    record_change(journal, "First pick", picking, empty, first, picking=True)
    second = picking.apply("Second pick", lambda c: c.edit(1, [(second_key, Pick(10.))]))
    record_change(journal, "Second pick", picking, first, second, picking=True)
    assert journal.undo()
    reference = AirReference(100., .3, "ellipsoidal height")
    project.set_air_reference(entry.id, reference)
    nav = tmp_path / "track.csv"
    nav.write_text("1,2,3,1\n")
    with pytest.raises(InvalidRecording):
        project.attach_airborne_navigation(entry.id, nav)
    assert project.entries[0].profile is entry.profile

    nav.write_text("1,2,3,1\n4,5,6,2\n7,8,9,3\n")
    nav_bytes = nav.read_bytes()
    token = CancellationToken()
    token.cancel()
    with pytest.raises(Cancelled):
        project.attach_airborne_navigation(entry.id, nav, token=token)
    assert project.entries[0].profile is entry.profile
    assert picking.current is first and picking.undo_label == "First pick"
    assert picking.redo_label == "Second pick"

    profile = project.attach_airborne_navigation(entry.id, nav)
    assert profile._amplitudes is entry.profile._amplitudes
    assert profile._valid is entry.profile._valid
    assert profile.source == entry.profile.source
    np.testing.assert_array_equal(profile.record_ids, entry.profile.record_ids)
    assert project.active_id == entry.id
    assert project.processing_history(entry.id) is history
    assert project.history(entry.id) is picking
    assert project.entries[0].catalog.profile is profile
    assert picking.current.get(1).picks == first.get(1).picks
    assert journal.undo() and not picking.current.get(1).picks
    assert picking.current.profile is profile
    assert journal.redo() and journal.redo()
    assert picking.current.profile is profile
    assert picking.current.get(1).picks == second.get(1).picks
    assert project.air_reference(entry.id) == reference
    assert profile.navigation_sha256 == hashlib.sha256(nav_bytes).hexdigest()
    assert fingerprint(profile) != fingerprint(entry.profile)
    with pytest.raises(ValueError, match="already has navigation"):
        project.attach_airborne_navigation(entry.id, nav)

    saved = save_project(project, tmp_path / "flight.echo")
    assert data.read_bytes() == original_bytes and nav.read_bytes() == nav_bytes
    nav.unlink()
    reopened = reopen_rsd(saved, mixed=True).project
    assert reopened.active_id == entry.id
    assert reopened.air_reference(entry.id) == reference
    assert fingerprint(reopened.entries[0].profile) == fingerprint(profile)
    assert reopened.entries[0].catalog.get(1).picks == second.get(1).picks


def test_prepared_navigation_rejects_cancellation_and_conflicting_commit(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from echodzpro.readers.rsd_project import import_recording

    data = tmp_path / "flight.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    project = import_recording(data, dat_options=dict(samples=8, dt_ns=2.5)).project
    entry = project.entries[0]
    nav = tmp_path / "track.csv"
    nav.write_text("1,2,3,1\n4,5,6,2\n7,8,9,3\n")
    token = CancellationToken()
    with ThreadPoolExecutor(max_workers=1) as worker:
        cancelled = worker.submit(prepare_airborne_navigation, entry.profile, nav, token=token).result()
        pending = worker.submit(prepare_airborne_navigation, entry.profile, nav).result()
        competing = worker.submit(prepare_airborne_navigation, entry.profile, nav).result()
    assert project.entries[0].profile is entry.profile

    token.cancel()
    with pytest.raises(Cancelled):
        project.commit_airborne_navigation(entry.id, cancelled)
    assert project.entries[0].profile is entry.profile

    updated = project.commit_airborne_navigation(entry.id, pending)
    with pytest.raises(ValueError, match="profile changed"):
        project.commit_airborne_navigation(entry.id, competing)
    assert project.entries[0].profile is updated


def test_airborne_epick_ignores_only_attached_navigation(tmp_path):
    import json
    from echodzpro.domain import Axis, Profile, SourceIdentity
    from echodzpro.picking.catalog import Pick
    from echodzpro.picking.files import load_picking, save_picking
    from echodzpro.projects.storage import fingerprint
    from echodzpro.readers.rsd_project import import_recording

    data = tmp_path / "flight.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    project = import_recording(data, dat_options=dict(samples=8, dt_ns=2.5)).project
    entry = project.entries[0]
    original = entry.profile
    project.history().apply("Pick", lambda c: c.edit(1, [(original.key_at(0), Pick(5.))]))
    saved = tmp_path / "before.epick"
    save_picking(project.entries[0].catalog, saved)
    assert json.loads(saved.read_bytes())["fingerprint"] == fingerprint(original)

    nav = tmp_path / "track.csv"
    nav.write_text("1,2,3,1\n4,5,6,2\n7,8,9,3\n")
    updated = project.attach_airborne_navigation(entry.id, nav)
    expected = project.entries[0].catalog.get(1).picks
    assert load_picking(updated, saved).get(1).picks == expected
    post = tmp_path / "after.epick"
    save_picking(project.entries[0].catalog, post)
    assert load_picking(original, post).get(1).picks == expected
    assert load_picking(updated, post).get(1).picks == expected

    legacy = json.loads(post.read_bytes())
    legacy["fingerprint"] = fingerprint(updated)
    saved.write_text(json.dumps(legacy))
    assert load_picking(updated, saved).get(1).picks == expected

    sample_axes = [Axis("two_way_time", original.sample_axes[0].values + 1., "ns")]
    amplitudes = original.amplitudes + 1.
    mask = np.ones(original.shape, dtype=bool)
    mask[0, 0] = False
    fields = dict(source=original.source, modality=original.modality, amplitudes=original.amplitudes,
                  amplitude_unit=original.amplitude_unit, valid_mask=original.valid_mask,
                  record_ids=original.record_ids, sample_axes=original.sample_axes)
    for change in (dict(source=SourceIdentity("b" * 64, original.source.stream)),
                   dict(sample_axes=sample_axes), dict(amplitudes=amplitudes), dict(valid_mask=mask)):
        other = Profile(**(fields | change))
        with pytest.raises(ValueError, match="another source or geometry"):
            load_picking(other, post)


@pytest.mark.parametrize("overrides", [
    {"z": None, "z_unit": None},
    {"z": [1.0, np.nan, 3.0]},
    {"x_unit": "ft"},
    {"z_unit": "ft"},
    {"crs": "EPSG:32718"},
    {"vertical_reference": "ellipsoid"},
])
def test_profile_rejects_navigation_that_cannot_roundtrip(tmp_path, overrides):
    from echodzpro.domain import NativeCoordinates

    data = tmp_path / "flight.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    profile = read_airborne(data, samples=8, dt_ns=2.5)
    options = dict(x_unit="m", y_unit="m", z=[1, 2, 3], z_unit="m")
    options.update(overrides)
    coordinates = NativeCoordinates([1, 2, 3], [4, 5, 6], **options)

    with pytest.raises(ValueError, match="finite XYZ in metres"):
        profile.with_airborne_navigation(coordinates, "a" * 64)


def test_prepared_navigation_cannot_replace_profile_samples(tmp_path):
    from dataclasses import replace
    from echodzpro.readers.airborne_navigation import PendingAirborneNavigation
    from echodzpro.readers.rsd_project import import_recording

    data = tmp_path / "flight.ad1.bin"
    other = tmp_path / "other.ad1.bin"
    np.arange(24, dtype="<f4").tofile(data)
    np.arange(1, 25, dtype="<f4").tofile(other)
    options = dict(samples=8, dt_ns=2.5)
    project = import_recording(data, dat_options=options).project
    entry = project.entries[0]
    replacement = read_airborne(other, **options)
    nav = tmp_path / "track.csv"
    nav.write_text("1,2,3,1\n4,5,6,2\n7,8,9,3\n")
    pending = prepare_airborne_navigation(entry.profile, nav)

    with pytest.raises((TypeError, ValueError), match="updated"):
        replace(pending, updated=replacement)
    with pytest.raises(ValueError, match="profile changed"):
        project.commit_airborne_navigation(entry.id, replace(pending, original=replacement))

    class AlteredPending(PendingAirborneNavigation):
        def __post_init__(self):
            object.__setattr__(self, "updated", replacement)

    forged = AlteredPending(entry.profile, pending.coordinates, pending.sha256, pending.token)
    with pytest.raises(TypeError, match="Expected prepared"):
        project.commit_airborne_navigation(entry.id, forged)

    assert project.entries[0].profile is entry.profile
    assert project.commit_airborne_navigation(entry.id, pending)._amplitudes is entry.profile._amplitudes


def test_gui_explicit_navigation(qtbot,monkeypatch,tmp_path):
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QFileDialog,QMessageBox
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui import qt_filter_form,utm_compare
    from echodzpro.ui.qt_tiles import TileLayer
    data=tmp_path/"flight.ad2.bin"
    np.arange(24,dtype="<f4").tofile(data)
    nav=tmp_path/"flight.csv"
    nav.write_text("630000,6164000,1500,1\n630001,6164001,1502,2\n630002,6164002,1504,3\n")
    monkeypatch.setattr(TileLayer,"schedule",lambda *a:None)
    monkeypatch.setattr(qt_filter_form,"parameters",lambda *a:(8,2.5))
    monkeypatch.setattr(QMessageBox,"question",lambda *a:QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *a:([str(data)],""))
    monkeypatch.setattr(QFileDialog,"getOpenFileName",lambda *a:(str(nav),""))
    monkeypatch.setattr(utm_compare,"choose",lambda *a,**kw:("EPSG:32718",False))
    def unexpected(*args):
        raise AssertionError(str(args[1:]))
    monkeypatch.setattr(QMessageBox,"warning",unexpected)
    w=MainWindow()
    w.track_plot.map_settings=QSettings(str(tmp_path/"map.ini"),QSettings.Format.IniFormat)
    w.actions["advanced_import"].setChecked(True)
    qtbot.addWidget(w,before_close_func=lambda x:setattr(x,"_dirty",False))
    w.show()
    w.open_rsd()
    assert w.plot.profile.navigation_sha256 == hashlib.sha256(nav.read_bytes()).hexdigest()
    assert w.track_plot.source_reference(w.plot.profile)=="EPSG:32718"
    assert w.track_plot.tiles.enabled
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication,QLineEdit,QPushButton,QLabel,QDialogButtonBox
    def interact():
        dialog=QApplication.activeModalWidget()
        fields=dialog.findChildren(QLineEdit)
        for widget,value in zip(fields,("100",".3","WGS 84 ellipsoidal","1100","1500","1200")):
            widget.setText(value)
        next(b for b in dialog.findChildren(QPushButton) if b.text()=="Calculate").click()
        assert any("1050 m" in item.text() and "400 ns" in item.text()
                   for item in dialog.findChildren(QLabel))
        fields[3].setText("1200")
        assert not any("1050 m" in item.text() for item in dialog.findChildren(QLabel))
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()
    QTimer.singleShot(100,interact)
    w.actions["air_reference"].trigger()
    reference=w.session.project.air_reference(w.session.active.id)
    assert reference.vertical_reference=="WGS 84 ellipsoidal"
    def remove():
        dialog=QApplication.activeModalWidget()
        next(b for b in dialog.findChildren(QPushButton) if b.text()=="Remove reference").click()
    QTimer.singleShot(100,remove)
    w.actions["air_reference"].trigger()
    assert w.session.project.air_reference(w.session.active.id) is None
