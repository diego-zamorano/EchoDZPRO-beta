import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer
from test_multi_map_024 import fixture


@pytest.mark.parametrize("modifier", [Qt.ControlModifier, Qt.ShiftModifier])
@pytest.mark.parametrize("channel", [0, 4])
def test_fast_scroll(qtbot, modifier, channel):
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.open_demo()
    w.profiles.setCurrentRow(channel)
    plot = w.plot
    qtbot.wait(80)
    plot.image.setLookupTable(np.full((256, 3), 255, dtype=np.uint8))
    view = plot.viewport()
    pos = view.rect().center()
    def wheel(step):
        event = QWheelEvent(QPointF(pos), QPointF(view.mapToGlobal(pos)), QPoint(), QPoint(0,step),
                            Qt.NoButton, modifier, Qt.NoScrollPhase, False)
        QApplication.sendEvent(view, event)
    for _ in range(9):
        wheel(120)
    qtbot.wait(80)
    for _ in range(9):
        wheel(-120)
        shot = view.grab().toImage()
        for x in (.15,.35,.65,.85):
            px, py = (x, .5) if modifier == Qt.ControlModifier else (.5, x)
            assert shot.pixelColor(int(shot.width()*px),int(shot.height()*py)).red() > 200
    qtbot.wait(80)
    assert plot.frame is not None


def test_delayed_tiles(qtbot,monkeypatch):
    import pyqtgraph as pg
    from echodzpro.ui import qt_tiles
    plot = pg.PlotWidget()
    qtbot.addWidget(plot)
    plot.show()
    layer = TileLayer(plot)
    layer.start()
    parent,child = (5,8,9),(6,16,18)
    data = np.full((256,256,4),255,np.uint8)
    layer.draw(parent,data)
    monkeypatch.setattr(qt_tiles,"visible_tiles",lambda *args:[child])
    layer.pending[child] = object()
    layer.update()
    assert layer.items[parent].zValue() < -100
    layer.pending.clear()
    layer.draw(child,data)
    assert set(layer.items)=={child}
    layer.start("street")
    assert not layer.items
    layer.stop()


def test_active_crs(qtbot,monkeypatch):
    monkeypatch.setattr(TileLayer,"schedule",lambda *args:None)
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.attach_project(fixture())
    m = w.track_plot
    for row, enabled in enumerate([True, True, False, False, True]):
        w.profiles.setCurrentRow(row%4)
        QApplication.processEvents()
        assert m.tiles.enabled == enabled
        assert m.provider == "satellite"
