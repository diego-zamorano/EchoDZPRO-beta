"""Opt-in interaction and replay audit. Files are opened read-only."""
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import Qt

from echodzpro.annotations import Mark
from echodzpro.processing import Operation
from echodzpro.projects import save_project
from echodzpro.readers.rsd_project import import_many, reopen_rsd
from echodzpro.ui.main import MainWindow


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle,"sha256").hexdigest()


def acoustic(profile):
    return tuple(hashlib.sha256(np.ascontiguousarray(a)).digest()
                 for a in (profile.amplitudes,profile.valid_mask,profile.record_ids))


def anchors(profile,g):
    for start in range(12,min(profile.shape[1]-12,1024)):
        points=[]
        for j in (start,start+10):
            if profile.ping_depth is None:
                i=profile.shape[0]//4
                y=g.y.origin+g.y.step*i
            else:
                d=profile.ping_depth
                if not np.isfinite(d.start[j]) or d.counts[j]<8:break
                i=int(d.counts[j]//2)
                y=d.start[j]+i*(d.end[j]-d.start[j])/(d.counts[j]-1)
            if not profile.valid_mask[i,j]:break
            points.append((float(g.x.origin+g.x.step*j),float(y)))
        if len(points)==2:return start,points
    pytest.fail("No usable native anchor interval.")


def edit(window,qtbot):
    p=window.plot.profile
    g=window.plot.display_geometry
    start,points=anchors(p,g)
    window.actions["add"].trigger()
    tool=window.plot.picking_tool
    before=window.session.active.catalog
    for mode in ("manual","smart"):
        window.actions["pick_"+mode].trigger()
        for point in points:tool.select(*point)
        if mode=="smart" and p.ping_depth is None:
            assert tool.pending is None
            qtbot.keyClick(window.plot,Qt.Key.Key_Return)
            assert window.session.active.catalog is before
        assert len(tool.anchors)==2 and tool.pending,window.statusBar().currentMessage()
        expected=tuple(tool.pending)
        window.actions["undo"].trigger()
        assert len(tool.anchors)==1
        window.actions["redo"].trigger()
        if mode=="smart" and p.ping_depth is None:
            qtbot.keyClick(window.plot,Qt.Key.Key_Return)
        assert tuple(tool.pending)==expected
        qtbot.keyClick(window.plot,Qt.Key.Key_Escape)
        assert window.session.active.catalog is before
        window.actions["pick_"+mode].trigger()
        for point in points:tool.select(*point)
        if mode=="smart" and p.ping_depth is None:
            assert tool.pending is None
            qtbot.keyClick(window.plot,Qt.Key.Key_Return)
            assert window.session.active.catalog is before
        qtbot.keyClick(window.plot,Qt.Key.Key_Return)
        after=window.session.active.catalog
        assert after is not before
        picks=after.get(after.active_id).picks
        # Smart gaps preserve previously accepted manual picks.
        combined=dict(before.get(before.active_id).picks)
        combined.update((key,value) for key,value in expected if value is not None)
        assert dict(picks)==combined
        assert all(start<=p.position_of(key)<=start+10 for key in picks)
        window.actions["undo"].trigger()
        assert window.session.active.catalog is before
        window.actions["redo"].trigger()
        assert window.session.active.catalog is after
        before=after
    key=window.plot.annotation_tool.key()
    marker=Mark("poi","#3388ff",(points[0],),"Audit point")
    window.commit_marks(key,(),(marker,),"Audit marker")
    assert window.plot.annotation_tool.marks()==(marker,)
    window.actions["undo"].trigger()
    assert not window.plot.annotation_tool.marks()
    window.actions["redo"].trigger()
    assert window.plot.annotation_tool.marks()==(marker,)
    return start


@pytest.mark.parametrize("variable",["ECHODZPRO_TEST_TXT","ECHODZPRO_TEST_RSD"])
def test_real_interpretation_workflow(variable,qtbot,tmp_path):
    if not os.environ.get(variable):pytest.skip("Local acquisition not supplied.")
    path=Path(os.environ[variable])
    original=digest(path)
    project=import_many([path],mixed=True).project
    window=MainWindow()
    qtbot.addWidget(window,before_close_func=lambda w:setattr(w,"_dirty",False))
    window.track_plot.set_provider("none")
    window.show()
    window.attach_project(project)
    seen=set()
    baseline={e.id:acoustic(e.profile) for e in project.entries}
    for entry in project.entries:
        p=entry.profile
        mode=str(p.modality)
        if mode in seen:continue
        seen.add(mode)
        window.session.select(entry.id)
        window.refresh()
        qtbot.wait(60)
        assert window.plot.profile is p
        if mode=="SideVu":
            assert window.plot.pair is not None
            assert not window.actions["add"].isEnabled()
            with pytest.raises(ValueError):project.history(entry.id)
            pair=window.plot.pair
            for side,profile in enumerate(pair.profiles):
                rows=pair.rows[:,side]
                np.testing.assert_equal(rows[rows>=0],np.arange(profile.shape[1]))
            continue
        start=edit(window,qtbot)
        panel=window.processing_panel
        if mode=="Seismics":
            g=window.plot.display_geometry
            window.plot._set_range(((g.x.origin+start*g.x.step,g.x.origin+(start+20)*g.x.step),
                                    (g.y.origin,g.y.origin+500*g.y.step)))
            qtbot.wait(120)
            assert panel.command(lambda s:s.add(Operation.DC,()).add(Operation.SPIKE,(4,1))
                                        .add(Operation.AVG,(.5,3)),"Audit chain")
        else:
            assert panel.command(lambda s:s.add(Operation.GAIN,1.25),"Audit gain")
        stack=window.session.active.processing
        frame=window.plot.frame.data.copy()
        window.actions["undo"].trigger()
        assert not window.session.active.processing.layers
        assert not np.array_equal(frame,window.plot.frame.data,equal_nan=True)
        window.actions["redo"].trigger()
        assert window.session.active.processing==stack
        np.testing.assert_equal(window.plot.frame.data,frame)
        assert acoustic(p)==baseline[entry.id]
    if variable.endswith("RSD"):
        assert {"Traditional","ClearVu","SideVu"}<=seen
    else:assert seen=={"Seismics"}
    dest=tmp_path/"interpretation.echo"
    save_project(project,dest)
    replay=reopen_rsd(dest,mixed=True).project
    assert replay.active_id==project.active_id
    for a,b in zip(project.entries,replay.entries,strict=True):
        assert a.id==b.id and a.profile.source==b.profile.source
        assert acoustic(b.profile)==baseline[a.id]
        assert a.processing.dump()==b.processing.dump()
        assert project.marks(a.id)==replay.marks(b.id)
        if a.catalog:
            assert a.catalog.horizons==b.catalog.horizons
    assert digest(path)==original
