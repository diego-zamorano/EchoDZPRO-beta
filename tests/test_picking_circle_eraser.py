from dataclasses import replace

import numpy as np
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.picking.catalog import Pick
from echodzpro.projects import Entry, Project
from echodzpro.ui.main import MainWindow


@pytest.fixture
def window(qtbot):
    profile = Profile(source=SourceIdentity("a"*64, "test:seismic"), modality="Seismics",
                      amplitudes=np.ones((101,101)), record_ids=np.arange(101),
                      amplitude_unit="counts", sample_axes=[Axis("two_way_time", np.arange(101.), "ms")],
                      trace_axes=[Axis("distance", np.arange(101.)*2., "m")])
    entry = Entry.create("line", "line.txt", profile)
    picks = tuple((profile.key_at(j), Pick.for_profile(profile, 50.)) for j in range(101))
    catalog = entry.catalog.edit(1, picks).add()
    catalog = catalog.edit(2, picks).select(1)
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda obj: setattr(obj, "_dirty", False))
    w.resize(1200, 740)
    w.show()
    w.attach_project(Project([replace(entry, catalog=catalog)]), demo=True)
    w.plot._set_range(((0., 100.), (0., 100.)))
    qtbot.waitExposed(w)
    w.actions["pick_gap"].trigger()
    return w


def screen(plot, x, y):
    return plot.mapFromScene(plot.getViewBox().mapViewToScene(QPointF(x, y)))


def move_pointer(plot, point, buttons=Qt.MouseButton.NoButton):
    event=QMouseEvent(QEvent.Type.MouseMove, QPointF(point),
                      QPointF(plot.viewport().mapToGlobal(point)),
                      Qt.MouseButton.NoButton, buttons,
                      Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(plot.viewport(), event)


def covered(plot, center, radius):
    view = plot.getViewBox()
    result=set()
    for j in range(101):
        point=plot.viewportTransform().map(view.mapViewToScene(
            QPointF(float(plot.display_geometry.x.trace_coordinate(j)), 50.)))
        if (point.x()-center.x())**2+(point.y()-center.y())**2 <= radius**2:
            result.add(j)
    return result


def test_circle_erases_only_active_horizon_and_undo(window, qtbot):
    plot = window.plot
    center = screen(plot, 50., 50.)
    expected = covered(plot, center, plot.picking_tool.eraser_cursor.radius)
    assert len(expected) >= 2
    move_pointer(plot, center)
    qtbot.waitUntil(lambda: plot.picking_tool.eraser_cursor.isVisible(), timeout=2000)
    assert plot.picking_tool.eraser_cursor.isVisible()
    qtbot.mouseClick(plot.viewport(), Qt.MouseButton.LeftButton, pos=center)
    catalog = window.session.active.catalog
    assert {j for j in range(101) if plot.profile.key_at(j) not in catalog.get(1).picks} == expected
    assert len(catalog.get(2).picks) == 101
    assert window.history.cursor == 1
    window.actions["undo"].trigger()
    assert len(window.session.active.catalog.get(1).picks) == 101


def test_radius_stays_in_screen_pixels_across_zoom_and_keys(window, qtbot):
    plot = window.plot
    tool = plot.picking_tool
    center = screen(plot, 50., 50.)
    move_pointer(plot, center)
    qtbot.waitUntil(lambda: tool.eraser_cursor.isVisible(), timeout=2000)
    before = tool.eraser_cursor.width()
    qtbot.keyClick(plot, Qt.Key.Key_Plus)
    assert tool.eraser_cursor.width() == before + 10
    plot.move(zoom=(2., 2.))
    assert tool.eraser_cursor.width() == before + 10
    plot.move(zoom=(.5, .5))
    assert tool.eraser_cursor.width() == before + 10
    qtbot.keyClick(plot, Qt.Key.Key_Minus)
    assert tool.eraser_cursor.width() == before


def test_drag_is_one_undoable_stroke_and_escape_discards(window, qtbot):
    plot=window.plot
    tool=plot.picking_tool
    start,end=screen(plot, 35., 50.),screen(plot, 65., 50.)
    qtbot.mousePress(plot.viewport(), Qt.MouseButton.LeftButton, pos=start)
    move_pointer(plot, end, Qt.MouseButton.LeftButton)
    assert tool._erase_keys
    assert len(window.session.selected_horizon.picks)==101
    qtbot.keyClick(plot, Qt.Key.Key_Escape)
    assert len(window.session.selected_horizon.picks)==101
    assert window.history.cursor==0
    window.actions["pick_gap"].trigger()
    qtbot.mousePress(plot.viewport(), Qt.MouseButton.LeftButton, pos=start)
    move_pointer(plot, end, Qt.MouseButton.LeftButton)
    pending=set(tool._erase_keys)
    assert pending and np.isfinite(tool.curves[1].getData()[1]).sum()==101-len(pending)
    qtbot.mouseRelease(plot.viewport(), Qt.MouseButton.LeftButton, pos=end)
    assert set(window.session.selected_horizon.picks)==set(plot.profile.key_at(j) for j in range(101))-pending
    assert len(pending)>25
    assert window.history.cursor==1
    window.actions["undo"].trigger()
    assert len(window.session.selected_horizon.picks)==101


def test_circle_respects_distance_axis_positions(window, qtbot):
    plot=window.plot
    window.actions["distance_axis"].trigger()
    plot._set_range(((0., 200.), (0., 100.)))
    center=screen(plot, 100., 50.)
    expected=covered(plot, center, plot.picking_tool.eraser_cursor.radius)
    qtbot.mouseClick(plot.viewport(), Qt.MouseButton.LeftButton, pos=center)
    assert {j for j in range(101) if plot.profile.key_at(j) not in window.session.selected_horizon.picks}==expected


def test_circle_does_not_erase_picks_at_same_traces_outside_its_height(window, qtbot):
    plot=window.plot
    center=screen(plot,50.,65.)
    qtbot.mouseClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=center)
    assert len(window.session.selected_horizon.picks)==101
    assert window.history.cursor==0


def test_circle_does_not_erase_hidden_gps_gap(qtbot):
    profile=Profile(source=SourceIdentity("b"*64,"test:gaps"),modality="Seismics",
        amplitudes=np.ones((21,5)),record_ids=np.arange(5),amplitude_unit="counts",
        sample_axes=[Axis("two_way_time",np.arange(21.),"ms")],
        coordinates=NativeCoordinates([0.,1.,np.nan,3.,4.],np.zeros(5),x_unit="m",y_unit="m"))
    entry=Entry.create("gap","gap.txt",profile)
    picks=tuple((profile.key_at(j),Pick.for_profile(profile,10.)) for j in range(5))
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj,"_dirty",False))
    w.show()
    w.attach_project(Project([replace(entry,catalog=entry.catalog.edit(1,picks))]),demo=True)
    w.actions["distance_axis"].trigger()
    assert w.plot.distance_axis
    w.actions["pick_gap"].trigger()
    qtbot.mouseClick(w.plot.viewport(),Qt.MouseButton.LeftButton,pos=screen(w.plot,1.,10.))
    assert profile.key_at(1) not in w.session.selected_horizon.picks
    assert profile.key_at(2) in w.session.selected_horizon.picks


def test_real_rsd_eraser_preserves_source_and_can_undo(qtbot, tmp_path):
    import hashlib
    import os
    from pathlib import Path
    from echodzpro.picking.rsd import native_pick
    from echodzpro.readers.traditional import import_rsd

    name=os.environ.get("ECHODZPRO_TEST_RSD")
    if not name:
        pytest.skip("Real RSD not configured")
    path=Path(name)
    def digest():
        with path.open("rb") as source:
            return hashlib.file_digest(source,"sha256").hexdigest()
    before=digest()
    imported=import_rsd(path, cache_directory=tmp_path).project
    entry=next(e for e in imported.entries if str(e.profile.modality)=="Traditional")
    p=entry.profile
    updates=[]
    for j in range(2000,min(2040,p.shape[1])):
        count=int(p.ping_depth.counts[j]) if p.ping_depth is not None else p.shape[0]
        try:
            updates.append(native_pick(p,j,count//3))
        except ValueError:
            pass
    assert len(updates)>10
    catalog=entry.catalog.edit_bottom(updates)
    w=MainWindow()
    qtbot.addWidget(w, before_close_func=lambda obj:setattr(obj,"_dirty",False))
    w.resize(1200,740)
    w.show()
    w.attach_project(Project([replace(entry,catalog=catalog)]))
    values=[pick.value for _,pick in updates]
    lo,hi=min(values),max(values)
    margin=max(1.,hi-lo)
    w.plot._set_range(((1995.,2045.),(max(0.,lo-margin),hi+margin)))
    w.actions["pick_gap"].trigger()
    key,pick=updates[len(updates)//2]
    j=p.position_of(key)
    qtbot.mouseClick(w.plot.viewport(),Qt.MouseButton.LeftButton,pos=screen(w.plot,float(j),pick.value))
    assert key not in w.session.selected_horizon.picks
    w.actions["undo"].trigger()
    assert key in w.session.selected_horizon.picks
    assert digest()==before
