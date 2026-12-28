from dataclasses import replace
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest

from echodzpro.picking.catalog import Role, Provenance
from echodzpro.picking.files import save_picking, load_picking
from echodzpro.picking.unified import manual_segment, apply_updates, display_factor
from echodzpro.projects import save_project
from echodzpro.readers.rsd_project import import_recording, reopen_rsd
from echodzpro.ui.viewer import geometry


def radar(tmp_path, dt=12.5, *, record_gap=False):
    path = tmp_path / "radar.txt"
    with path.open("wb") as f:
        for j in range(31):
            if j == 10 and record_gap:
                f.write(b"TRAZA rejected\n")
            a = np.zeros(10 if j == 15 else 64, dtype=">i4")
            if j != 15:
                a[20 + round(2*np.sin(np.pi*j/30))] = -800
                a[34] = 5000
            f.write(b"TRAZA T120000.00 S0000.000 W00000.000 Z0 0x"+a.tobytes().hex().upper().encode()+bytes([10]))
    return import_recording(path,dat_options=dict(samples=64,dt_ns=dt)).project


def test_manual_roundtrip(tmp_path):
    project = radar(tmp_path)
    entry = project.entries[0]
    p = entry.profile
    assert display_factor(p,geometry(p)) == 1
    cat = entry.catalog
    assert cat.unit == "ns" and cat.get(1).role == Role.HORIZON
    segment = manual_segment(p,[(0,20),(30,20)])
    cat = apply_updates(cat,1,segment).add("Bed")
    cat = apply_updates(cat,2,manual_segment(p,[(10,34)]))
    project = type(project)([replace(entry,catalog=cat)])
    path = save_project(project,tmp_path/"radar.echo")
    restored = reopen_rsd(path,mixed=True).project.entries[0].catalog
    portable = tmp_path/"radar.epick"
    save_picking(cat,portable)
    for c in (restored,load_picking(p,portable)):
        assert c.unit == "ns" and c.get(2).name == "Bed"
        values, provenance, _ = c.project(1)
        assert np.isnan(values[15]) and np.sum(values == 250) == 30
        assert provenance[0] == Provenance.MANUAL and provenance[7] == Provenance.INTERPOLATED
        assert c.project(2)[0][10] == 425
    with pytest.raises(ValueError):
        load_picking(radar(tmp_path,dt=10).entries[0].profile,portable)


@pytest.mark.parametrize("dt",[2.,12.5])
def test_radar_band(tmp_path,dt):
    from echodzpro.picking.unified import radar_smart
    p = radar(tmp_path,dt).entries[0].profile
    picks = radar_smart(p,[(0,20),(30,20)])
    assert picks[15][1] is None
    for j,(key,value) in enumerate(picks):
        if j == 15:
            continue
        assert key == p.key_at(j)
        assert value.value/dt == pytest.approx(20+round(2*np.sin(np.pi*j/30)),abs=.55)
        assert value.provenance == (Provenance.MANUAL if j in (0,30) else Provenance.SMART)


def test_processed_radar_anchor_must_remain_visible(tmp_path):
    from echodzpro.picking.unified import radar_smart
    p = radar(tmp_path).entries[0].profile
    def masked_columns(columns):
        block = p.amplitudes[:, columns].copy()
        block[20, 0] = np.nan
        return block
    with pytest.raises(ValueError, match="visible in the processed radar"):
        radar_smart(p, [(0, 20), (30, 20)], read_columns=masked_columns)


def test_cipreses_tracks_manual_reflector():
    from echodzpro.picking.unified import radar_smart
    source = os.getenv("ECHODZPRO_GPR_TXT")
    if not source:
        pytest.skip("Requires the original Cipreses A1 TXT")
    source = Path(source)
    reference = source.with_name(source.stem + "_P1.epick")
    if not reference.is_file():
        pytest.skip("Requires the manual Cipreses A1 picking")
    before = {path: hashlib.sha256(path.read_bytes()).hexdigest()
              for path in (source, reference)}
    profile = import_recording(source, dat_options={"samples": 1024, "dt_ns": 12.5}).project.entries[0].profile
    manual = load_picking(profile, reference).project(1)[0]
    rows = np.flatnonzero(np.isfinite(manual))
    assert len(rows) == 626
    for count in (2, 3):
        selected = rows[np.linspace(0, len(rows) - 1, count).astype(int)]
        anchors = [(int(j), int(round(manual[j] / 12.5))) for j in selected]
        result = radar_smart(profile, anchors)
        assert tuple(k for k, _ in result) == tuple(profile.key_at(int(j)) for j in rows)
        values = np.array([pick.value if pick is not None else np.nan for _, pick in result])
        for j, sample in anchors:
            assert values[j - rows[0]] == sample * 12.5
        assert np.isfinite(values).mean() > .97
        error = np.abs(values - manual[rows])
        assert np.nanmedian(error) < 12.5
        assert np.nanpercentile(error, 90) < 30.
        assert np.nanmax(np.abs(np.diff(values))) < 65.
    assert all(hashlib.sha256(path.read_bytes()).hexdigest() == digest for path, digest in before.items())


def test_radar_preview(tmp_path,qtbot):
    from echodzpro.ui.main import MainWindow
    from PySide6.QtCore import Qt
    w = MainWindow()
    qtbot.addWidget(w,before_close_func=lambda widget:setattr(widget,"_dirty",False))
    w.track_plot.set_provider("none")
    w.show()
    w.attach_project(radar(tmp_path, record_gap=True))
    tool = w.plot.picking_tool
    assert w.actions["pick_smart"].isEnabled() and not w.actions["pick_auto"].isEnabled()
    tool.start("smart")
    g = w.plot.display_geometry
    for j in [0,30]:
        tool.select(g.x.origin+j*g.x.step,250.)
    assert tool.pending is None
    qtbot.keyClick(w.plot,Qt.Key_Return)
    qtbot.waitUntil(lambda: not tool.busy)
    assert tool.pending and tool.bands[0].isVisible()
    assert tool.bands[0].path().boundingRect().height() == 63 * 12.5
    preview_links = tool.preview.opts["connect"]
    assert preview_links[8] and not preview_links[9] and preview_links[10]
    assert not w.session.active.catalog.get(1).picks
    qtbot.keyClick(w.plot,Qt.Key_Return)
    assert len(w.session.active.catalog.get(1).picks) == 30
    assert np.isnan(tool.curves[1].getData()[1][15])
    saved_links = tool.curves[1].opts["connect"]
    assert saved_links[8] and not saved_links[9] and saved_links[10]
    w.actions["undo"].trigger()
    assert not w.session.active.catalog.get(1).picks
    w.actions["redo"].trigger()
    assert len(w.session.active.catalog.get(1).picks) == 30
    tool.start("smart")
    for j in [1,20]:
        tool.select(g.x.origin+j*g.x.step,250.)
    tool.accept()
    before = w.session.active.catalog
    qtbot.keyClick(w.plot,Qt.Key_Escape)
    assert tool.pending is None and w.session.active.catalog is before


def test_empty_radar_project_and_wrong_units(tmp_path):
    import json
    from echodzpro.projects.storage import ProjectError,load_catalog
    project = radar(tmp_path)
    path = save_project(project,tmp_path/"empty.echo")
    manifest = json.loads(path.read_text())
    row = manifest["profiles"][0]
    row["catalog"]["unit"] = "ms"
    with pytest.raises(ProjectError):
        load_catalog(project.entries[0].profile,row["catalog"])
    row["catalog"] = None
    path.write_text(json.dumps(manifest))
    restored = reopen_rsd(path,mixed=True).project.entries[0]
    assert restored.catalog.unit == "ns" and not restored.catalog.get(1).picks
    with pytest.raises(ProjectError):
        load_catalog(restored.profile,None)
