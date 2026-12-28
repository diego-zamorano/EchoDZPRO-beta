from threading import Event

from PySide6.QtCore import QPointF, Qt
from test_qt_main import window


def screen(plot,x,y):
    return plot.mapFromScene(plot.getViewBox().mapViewToScene(QPointF(x,y)))


def _fake_smart(monkeypatch):
    import echodzpro.picking.unified as picking
    monkeypatch.setattr(picking,'reflector_segment',lambda p,a,c,s,*,check:picking.manual_segment(p,a))


def test_manual_double_click_adds_last_anchor_once_and_commits(window,qtbot):
    window.open_demo();window.profiles.setCurrentRow(4)
    plot=window.plot;tool=plot.picking_tool;tool.start('manual');tool.select(0,1.25)
    before=[tuple(r) for r in plot.getViewBox().viewRange()]
    pos=screen(plot,5,1.5)
    qtbot.mouseClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=pos)
    assert len(tool.anchors)==2 and not window.session.selected_horizon.picks
    qtbot.mouseDClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=pos)
    assert len(window.session.selected_horizon.picks)==6
    assert tool.mode=='manual' and not tool.anchors
    assert [tuple(r) for r in plot.getViewBox().viewRange()]==before


def test_smart_double_click_previews_then_accepts_without_extra_anchor(window,qtbot,monkeypatch):
    _fake_smart(monkeypatch)
    window.open_demo();window.profiles.setCurrentRow(4)
    plot=window.plot;tool=plot.picking_tool;tool.start('smart');tool.select(0,1.25)
    pos=screen(plot,5,1.5)
    qtbot.mouseClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=pos)
    qtbot.mouseDClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=pos)
    qtbot.waitUntil(lambda:not tool.busy,timeout=10000)
    assert len(tool.anchors)==2 and tool.pending is not None
    assert not window.session.selected_horizon.picks
    # The click preceding a real double-click must not replace the preview
    # with a third anchor before the second Enter-equivalent activation.
    other=screen(plot,10,1.6)
    qtbot.mouseClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=other)
    assert len(tool.anchors)==2 and tool.pending is not None
    qtbot.mouseDClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=other)
    assert len(window.session.selected_horizon.picks)==6
    assert tool.mode is None


def test_smart_single_click_after_preview_edits_anchor(window,qtbot,monkeypatch):
    _fake_smart(monkeypatch)
    window.open_demo();window.profiles.setCurrentRow(4)
    plot=window.plot;tool=plot.picking_tool;tool.start('smart')
    tool.select(0,1.25);tool.select(5,1.5);tool.accept()
    qtbot.waitUntil(lambda:not tool.busy,timeout=10000)
    assert tool.pending is not None
    qtbot.mouseClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=screen(plot,10,1.6))
    qtbot.waitUntil(lambda:len(tool.anchors)==3,timeout=3000)
    assert tool.pending is None and not window.session.selected_horizon.picks


def test_smart_double_click_while_busy_does_not_cancel_or_restart(window,qtbot,monkeypatch):
    import echodzpro.picking.unified as picking
    started,release=Event(),Event()
    def slow(profile,anchors,config,stack,*,check):
        started.set()
        while not release.wait(.01):check()
        return picking.manual_segment(profile,anchors)
    monkeypatch.setattr(picking,'reflector_segment',slow)
    window.open_demo();window.profiles.setCurrentRow(4)
    plot=window.plot;tool=plot.picking_tool;tool.start('smart')
    tool.select(0,1.25);tool.select(5,1.5);tool.accept()
    try:
        qtbot.waitUntil(started.is_set,timeout=3000)
        worker=tool._smart_worker;anchors=tuple(tool.anchors)
        pos=screen(plot,10,1.6)
        qtbot.mouseClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=pos)
        qtbot.mouseDClick(plot.viewport(),Qt.MouseButton.LeftButton,pos=pos)
        assert tool._smart_worker is worker and not worker.token._event.is_set()
        assert tuple(tool.anchors)==anchors
        release.set();qtbot.waitUntil(lambda:not tool.busy,timeout=10000)
        assert tool.pending is not None
    finally:release.set()
