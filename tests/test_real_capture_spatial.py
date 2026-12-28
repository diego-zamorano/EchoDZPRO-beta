"""Opt-in regression using an unmodified real variable-delay acquisition."""
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog

from echodzpro import spatial
from echodzpro.processing import Stack
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer
from echodzpro.ui.viewer import render_frame


def test_real_variable_delay_spatial_capture(qtbot, tmp_path, monkeypatch):
    name = os.environ.get('ECHODZPRO_VARIABLE_SEG')
    if not name:
        pytest.skip('Real variable-delay SEG-Y not configured')
    path = Path(name)
    def digest():
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    before = digest()
    monkeypatch.setattr(TileLayer, 'schedule', lambda *args: None)
    window = MainWindow()
    window.track_plot.map_settings = QSettings(str(tmp_path/'map.ini'), QSettings.Format.IniFormat)
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, '_dirty', False))
    window.show()
    window._import_transaction(str(path), 'import')
    profile = window.session.active.profile
    assert profile.shape == (5700, 1067)
    stack = Stack().add(spatial.SEG_MEAN, (5, 50, 4326))
    stack.validate_profile(profile)
    plot = window.plot
    plot.set_processing(stack)
    plot._set_range(((100, 400), plot.display_geometry.y.bounds))
    plot._timer.stop()
    plot._render()
    assert plot._viewport_pending
    ready, errors = [], []
    plot.when_viewport_ready(lambda: ready.append(plot.frame), errors.append)
    qtbot.waitUntil(lambda: bool(ready or errors), timeout=30000)
    assert not errors and len(ready) == 1
    expected = render_frame(profile, plot.display_geometry, plot.getViewBox().viewRange(),
                            processing=stack, stable_bins=True)
    np.testing.assert_array_equal(ready[0].data, expected.data)
    assert ready[0].rect == expected.rect
    reference = plot.grab().toImage()
    assert not reference.isNull()
    output = tmp_path/'spatial_capture.png'
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *args: (str(output), 'PNG image (*.png)'))
    # Exercise the actual screenshot command while a new worker frame is pending.
    plot._timer.stop()
    plot._render()
    assert plot._viewport_pending
    window.capture_profile()
    qtbot.waitUntil(output.exists, timeout=30000)
    saved = QImage(str(output))
    assert not saved.isNull()
    assert saved.size() == reference.size()
    assert saved.convertToFormat(QImage.Format.Format_RGBA8888) == reference.convertToFormat(QImage.Format.Format_RGBA8888)
    assert digest() == before
