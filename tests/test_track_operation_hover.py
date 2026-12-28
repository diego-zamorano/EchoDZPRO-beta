import numpy as np
import pytest
from PySide6.QtCore import QPointF

from echodzpro.projects import Project
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_cut import CutDialog
from echodzpro.ui.qt_merge import MergeDialog
from echodzpro.ui.qt_tiles import TileLayer
from test_merge_026 import file


@pytest.mark.parametrize('kind', ['cut', 'merge'])
def test_hover_shows_track_and_original_trace_and_clears(tmp_path, qtbot, monkeypatch, kind):
    a = file(tmp_path, 'a.txt', 1, 30)
    b = file(tmp_path, 'b.txt', 5, 30.2)
    monkeypatch.setattr(TileLayer, 'schedule', lambda *args: None)
    window = MainWindow()
    qtbot.addWidget(window)
    window.attach_project(Project([a, b]))
    dialog = CutDialog(window, a) if kind == 'cut' else MergeDialog(window)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    # Use explicit geometry to test both paths independent of geographic data.
    dialog.hover_routes = [('a.txt', np.array([[0., 0.], [10., 0.]])),
                           ('b.txt', np.array([[0., 10.], [10., 10.]]))]
    view = dialog.map.getViewBox()
    view.setRange(xRange=(-5, 15), yRange=(-5, 15), padding=0)
    qtbot.wait(50)
    dialog._hover_track(view.mapViewToScene(QPointF(9, 10)))
    assert dialog.hover_label.text() == 'b.txt | Trace 2'
    dialog._hover_track(view.mapViewToScene(QPointF(5, 5)))
    assert not dialog.hover_label.text().strip()
    dialog._hover_track(view.mapViewToScene(QPointF(1, 0)))
    assert dialog.hover_label.text() == 'a.txt | Trace 1'
