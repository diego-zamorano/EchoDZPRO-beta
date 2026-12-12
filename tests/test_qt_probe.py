"""Real Qt interaction checks; missing dependencies must not count as passing."""
import os
import subprocess
import sys
from pathlib import Path
import pytest

pytest.importorskip("PySide6", reason="Qt runtime is not installed")
pytest.importorskip("pyqtgraph", reason="PyQtGraph is not installed")
pytest.importorskip("pytestqt", reason="pytest-qt is not installed")
import numpy as np
from PySide6.QtCore import Qt, QPointF, QPoint
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication
from echodzpro.ui.probe import ProbeWindow


@pytest.fixture
def window(qtbot):
    w = ProbeWindow()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitUntil(lambda: w.plot.viewport().width() > 100)
    qtbot.wait(50)
    return w


def test_window(window):
    assert window.isVisible()
    from echodzpro import __version__
    assert f"v{__version__}" in window.windowTitle()
    assert window.image.image.shape == (64, 128)
    assert not window.data.flags.writeable
    assert window.plot.getViewBox().state["yInverted"]


def test_keyboard(window, qtbot):
    window.activateWindow()
    window.plot.setFocus()
    before = window.plot.getViewBox().viewRange()[0][0]
    qtbot.keyClick(window.plot, Qt.Key.Key_Right)
    qtbot.waitUntil(lambda: window.key_count == 1)
    assert window.plot.getViewBox().viewRange()[0][0] == pytest.approx(before + 5)
    qtbot.mouseClick(window.reset_button, Qt.MouseButton.LeftButton)
    assert window.plot.getViewBox().viewRange()[0] == pytest.approx([0, 128])


def test_mouse_click(window, qtbot):
    center = window.plot.mapFromScene(window.plot.getViewBox().sceneBoundingRect().center())
    qtbot.mouseClick(window.plot.viewport(), Qt.MouseButton.LeftButton, pos=center)
    qtbot.waitUntil(lambda: window.click_count == 1)
    assert "Plot click 1" in window.event_label.text()


def test_wheel(window, qtbot):
    viewport = window.plot.viewport()
    pos = window.plot.mapFromScene(window.plot.getViewBox().sceneBoundingRect().center())
    before = np.diff(window.plot.getViewBox().viewRange()[0])[0]
    event = QWheelEvent(QPointF(pos), QPointF(viewport.mapToGlobal(pos)), QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(viewport, event)
    qtbot.waitUntil(lambda: np.diff(window.plot.getViewBox().viewRange()[0])[0] < before)


def test_render(window):
    # Inspect rendered pixels within the plot rather than just object creation.
    shot = window.plot.viewport().grab().toImage()
    assert not shot.isNull()
    vb = window.plot.getViewBox()
    colors = []
    for x in range(10, 120, 10):
        for y in range(10, 60, 10):
            pos = window.plot.mapFromScene(vb.mapViewToScene(QPointF(x, y)))
            # QWidget.grab can use physical pixels on HiDPI displays.
            ratio = shot.devicePixelRatio()
            colors.append(shot.pixelColor(round(pos.x()*ratio), round(pos.y()*ratio)).red())
    assert max(colors) - min(colors) > 100
    assert len(set(colors)) > 5


def test_close(window, qtbot):
    qtbot.mouseClick(window.close_button, Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda: not window.isVisible())


def test_process_closes():
    launcher = Path(__file__).resolve().parents[1] / "EchoDZPRO.py"
    env = dict(os.environ)
    proc = subprocess.run([sys.executable, str(launcher), "--probe-gui", "--smoke-gui"], env=env, capture_output=True, text=True, timeout=20)
    assert proc.returncode == 0, proc.stderr
    assert "GUI smoke OK" in proc.stdout
