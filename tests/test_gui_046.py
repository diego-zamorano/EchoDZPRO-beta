"""Window lifecycle and interaction audit on Qt."""
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, QPoint, QTimer, Qt
from PySide6.QtWidgets import QApplication, QDialog, QMenu

from echodzpro.ui.main import MainWindow
from echodzpro.ui import qt_migration
from echodzpro.ui.qt_tiles import TileLayer


@pytest.fixture
def window(qtbot, monkeypatch):
    monkeypatch.setattr(TileLayer, "schedule", lambda *args: None)
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda obj: setattr(obj, "_dirty", False))
    w.show()
    w.open_demo()
    qtbot.waitUntil(w.isVisible)
    return w


def test_repeat_modal_and_popup_cleanup(window):
    track = window.track_plot
    window.profiles.setCurrentRow(4)
    panel = SimpleNamespace(window=window, profile=lambda: window.plot.profile)
    def counts():
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        return len(window.findChildren(QDialog)), len(track.findChildren(QMenu))
    before = counts()
    for _ in range(3):
        QTimer.singleShot(10, lambda: QApplication.activePopupWidget().close())
        track._provider_menu(track.mapToGlobal(QPoint(10, 10)))
        QTimer.singleShot(10, lambda: QApplication.activeModalWidget().reject())
        track.show_credits()
        QTimer.singleShot(10, lambda: QApplication.activeModalWidget().reject())
        assert qt_migration.configure(panel, "Migration", None) is None
        assert counts() == before
        assert QApplication.activeModalWidget() is None
        assert QApplication.activePopupWidget() is None


def test_resize_switch_and_cancel(window, qtbot):
    plot = window.plot
    for width, height in [(900,520), (1600,900), (1100,650)]:
        window.resize(width, height)
        QApplication.processEvents()
        assert plot.width() > 100 and plot.height() > 100
        window.profiles.setCurrentRow(0)
        window.actions["add"].trigger()
        window.actions["pick_smart"].trigger()
        tool = plot.picking_tool
        tool.select(0, 1.25)
        tool.select(5, 1.5)
        assert len(tool.anchors) == 2
        qtbot.keyClick(plot, Qt.Key.Key_Escape)
        assert not tool.anchors and tool.mode is None
        window.actions["pick_manual"].trigger()
        tool.select(0, 1.25)
        window.profiles.setCurrentRow(3)
        assert tool.mode is None and not tool.anchors
        assert not window.actions["pick_smart"].isEnabled()
        window.profiles.setCurrentRow(4)
        assert plot.profile is window.session.active.profile
        assert window.actions["pick_smart"].isEnabled()
    window._dirty = False
    assert window.close()
    QApplication.processEvents()
    assert not window.recovery.timer.isActive()
    assert not plot._timer.isActive()
