import time
from PySide6.QtCore import Qt
from echodzpro.ui.qt_picking import SmartPreviewWorker
from test_qt_main import window


def test_smart_waits_for_enter_and_cancels_in_progress_window(window,qtbot,monkeypatch):
    def slow(worker):
        while not worker.token._event.wait(.01):
            pass
    monkeypatch.setattr(SmartPreviewWorker,'run',slow)
    window.open_demo()
    window.actions['pick_smart'].trigger()
    tool=window.plot.picking_tool
    tool.select(0,1.25)
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    assert not tool.busy and not window.smart_progress_dialog.isVisible()
    tool.select(5,1.5)
    assert not tool.busy and tool.pending is None
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    qtbot.waitUntil(lambda:window.smart_progress_dialog.isVisible(),timeout=3000)
    assert tool.busy and not window.smart_progress_dialog.isModal()
    window.smart_progress_cancel.click()
    qtbot.waitUntil(lambda:not tool.busy,timeout=3000)
    assert tool.pending is None and not window.smart_progress_dialog.isVisible()
    assert not window.session.active.catalog.get(1).picks


def test_smart_failure_is_visible_and_keeps_anchors(window,qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    def fail(worker):worker.error='Add an intermediate anchor.'
    monkeypatch.setattr(SmartPreviewWorker,'run',fail)
    warnings=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,message:warnings.append((title,message)))
    window.open_demo();window.actions['pick_smart'].trigger()
    tool=window.plot.picking_tool;tool.select(0,1.25);tool.select(5,1.5)
    anchors=tuple(tool.anchors)
    window.actions['pick_accept'].trigger()
    qtbot.waitUntil(lambda:bool(warnings),timeout=3000)
    assert warnings==[('Smart Picking','Add an intermediate anchor.')]
    assert tuple(tool.anchors)==anchors and tool.pending is None and not tool.busy
