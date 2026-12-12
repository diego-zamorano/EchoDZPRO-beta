"""Regression for an explicit real acquisition; no test data bundled.

Run with python -m pytest -q tests/real_profile_audit.py
Set ECHODZPRO_AUDIT_FILE and optionally ECHODZPRO_AUDIT_OPTIONS (JSON).
"""
import hashlib
import json
import os
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from echodzpro.ui.main import MainWindow
from echodzpro.readers.rsd_project import import_recording, reopen_rsd
from echodzpro.picking.files import save_picking, load_picking
from echodzpro.picking.rsd import depths
from echodzpro.projects import save_project


def test_native_profile(qtbot, tmp_path):
    path = Path(os.environ["ECHODZPRO_AUDIT_FILE"])
    options = json.loads(os.environ.get("ECHODZPRO_AUDIT_OPTIONS", "{}"))
    project = import_recording(path, dat_options=options).project
    out = tmp_path / "audit.echo"
    save_project(project, out)
    reopened = reopen_rsd(out, mixed=True).project
    assert len(project.entries) == len(reopened.entries)
    for before, after in zip(project.entries, reopened.entries):
        p, q = before.profile, after.profile
        assert p.source == q.source
        np.testing.assert_array_equal(p.record_ids, q.record_ids)
        assert hashlib.sha256(p.amplitudes).digest() == hashlib.sha256(q.amplitudes).digest()
        if str(options.get("csv_path", "")).lower().endswith("_latlon.csv"):
            c = q.coordinates
            np.testing.assert_array_equal(np.column_stack((c.y, c.x, c.z, q.record_ids)),
                                          np.loadtxt(options["csv_path"], delimiter=","))
            assert c.crs == "EPSG:4326"
        elif path.suffix.lower() == ".bin" and options.get("crs") and options.get("csv_path"):
            c = q.coordinates
            np.testing.assert_array_equal(np.column_stack((c.x, c.y, c.z, q.record_ids)),
                                          np.loadtxt(options["csv_path"], delimiter=","))
            assert c.crs == options["crs"]
    del reopened, q, after
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.track_plot.set_provider("none")
    window.show()
    window.attach_project(project)
    for entry in project.entries:
        window.session.select(entry.id)
        window.refresh()
        assert window.session.active.id == entry.id
        profile = entry.profile
        if str(profile.modality) == "SideVu":
            for action in ("pick_manual", "pick_smart", "add"):
                assert not window.actions[action].isEnabled()
            continue
        digest = hashlib.sha256(profile.amplitudes).digest()
        window.plot.move(zoom=(2, 2))
        window.actions["add"].trigger()
        for mode in ("manual", "smart"):
            check_segment(window, qtbot, profile, tmp_path, mode)
        assert digest == hashlib.sha256(profile.amplitudes).digest()


def check_segment(window, qtbot, profile, tmp_path, mode):
    """Use traces 3 through 9. A Smart segment may contain unsupported gaps."""
    tool = window.plot.picking_tool
    g = window.plot.display_geometry
    window.actions["pick_" + mode].trigger()
    for i in (2, 8):
        if str(profile.modality) == "Seismics":
            y = g.y.origin + g.y.step * 20
        else:
            depth = depths(profile, i)
            y = depth[50 + np.argmax(profile.amplitudes[50:len(depth)-1, i])]
        tool.select(g.x.origin + i*g.x.step, y)
    assert tool.pending is not None, window.statusBar().currentMessage()
    expected = {k for k, v in tool.pending if v is not None}
    assert {profile.key_at(2), profile.key_at(8)} <= expected <= {
        profile.key_at(i) for i in range(2, 9)}
    if mode == "manual":
        assert len(expected) == 7
    qtbot.keyClick(window.plot, Qt.Key.Key_Return)
    catalog = window.session.active.catalog
    horizon = catalog.active_id
    picks = catalog.get(horizon).picks
    assert set(picks) == expected
    dest = tmp_path / "audit.epick"
    save_picking(catalog, dest)
    assert load_picking(profile, dest).get(horizon).picks == picks
    window.actions["undo"].trigger()
    assert not window.session.active.catalog.get(horizon).picks
    window.actions["redo"].trigger()
    assert window.session.active.catalog.get(horizon).picks == picks
    window.actions["undo"].trigger()
