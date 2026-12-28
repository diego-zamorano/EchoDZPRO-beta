import numpy as np
import pyqtgraph as pg
import hashlib
from PySide6.QtNetwork import QNetworkReply

from echodzpro.ui.qt_tiles import TileLayer


def test_missing_tile_uses_closest_available_parent(qtbot, monkeypatch):
    plot = pg.PlotWidget()
    qtbot.addWidget(plot)
    plot.show()
    qtbot.waitExposed(plot)
    layer = TileLayer(plot)
    layer.enabled = True
    child = (19, 100, 120)
    parent = (18, 50, 60)
    grandparent = (17, 25, 30)
    monkeypatch.setattr('echodzpro.ui.qt_tiles.visible_tiles', lambda *args: (child,))
    layer.failed.update((child, parent))
    layer.cache[('satellite', grandparent)] = np.zeros((256, 256, 4), dtype=np.uint8)
    layer.update()
    assert grandparent in layer.items
    assert {child, parent, grandparent} <= layer.wanted
    # Higher-resolution images, when they arrive, are always drawn above fallback.
    layer.draw(child, np.ones((256, 256, 4), dtype=np.uint8))
    assert layer.items[child].zValue() > layer.items[grandparent].zValue()
    layer.stop()


def test_esri_unavailable_image_is_not_drawn(qtbot, monkeypatch):
    plot = pg.PlotWidget()
    qtbot.addWidget(plot)
    layer = TileLayer(plot)
    layer.enabled = True
    key = (19, 100, 120)
    layer.wanted = {key}
    payload = b'example provider unavailable image'
    monkeypatch.setattr('echodzpro.ui.qt_tiles._ESRI_UNAVAILABLE_SHA256', hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr('echodzpro.ui.qt_tiles.QTimer.singleShot', lambda *args: None)
    class Reply:
        def error(self): return QNetworkReply.NetworkError.NoError
        def bytesAvailable(self): return len(payload)
        def readAll(self): return payload
        def deleteLater(self): pass
    reply = Reply()
    layer.pending[key] = reply
    layer.finished(key, reply, layer.generation)
    assert key in layer.failed and key not in layer.items
    layer.stop()
