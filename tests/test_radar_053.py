from dataclasses import replace
import numpy as np
import pytest

from echodzpro.picking.catalog import Role, Provenance
from echodzpro.picking.files import save_picking, load_picking
from echodzpro.picking.unified import manual_segment, apply_updates, display_factor
from echodzpro.projects import save_project
from echodzpro.readers.rsd_project import import_recording, reopen_rsd
from echodzpro.ui.viewer import geometry


def radar(tmp_path, dt=12.5):
    path = tmp_path / "radar.txt"
    with path.open("wb") as f:
        for j in range(31):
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


def test_radar_preview(tmp_path,qtbot):
    from echodzpro.ui.main import MainWindow
    from PySide6.QtCore import Qt
    w = MainWindow()
    qtbot.addWidget(w,before_close_func=lambda widget:setattr(widget,"_dirty",False))
    w.track_plot.set_provider("none")
    w.show()
    w.attach_project(radar(tmp_path))
    tool = w.plot.picking_tool
    assert w.actions["pick_smart"].isEnabled() and not w.actions["pick_auto"].isEnabled()
    tool.start("smart")
    g = w.plot.display_geometry
    for j in [0,30]:
        tool.select(g.x.origin+j*g.x.step,250.)
    assert tool.pending is None
    qtbot.keyClick(w.plot,Qt.Key_Return)
    assert tool.pending and tool.bands[0].isVisible()
    assert tool.bands[0].path().boundingRect().height() == 200
    assert not w.session.active.catalog.get(1).picks
    qtbot.keyClick(w.plot,Qt.Key_Return)
    assert len(w.session.active.catalog.get(1).picks) == 30
    assert np.isnan(tool.curves[1].getData()[1][15])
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
