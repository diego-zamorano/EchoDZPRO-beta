"""Exercise Qt presentation, interaction and retained 3D window lifecycle."""
import os
import sys

import numpy as np
import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest


@pytest.mark.skipif(sys.platform!='win32' or not os.environ.get('ECHODZPRO_TEST_3D'),reason='Windows native VTK required')
def test_native_viewport_finalizes_only_once(qtbot,monkeypatch):
    from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor
    from echodzpro.scene3d.viewport_widget import ViewportWidget
    calls=[];original=QVTKRenderWindowInteractor.Finalize
    def observe(widget):calls.append(widget);return original(widget)
    monkeypatch.setattr(QVTKRenderWindowInteractor,'Finalize',observe)
    widget=ViewportWidget();qtbot.addWidget(widget);widget.show();widget.Initialize()
    native=widget._native
    widget.close();native.Finalize();native.close()
    assert calls==[native] and not native._Timer.isActive()


def test_redraw_does_not_use_a_closed_viewport(qtbot):
    from PySide6.QtWidgets import QDialog
    from echodzpro.scene3d.render_lifecycle import ViewportRedraw

    class RenderWindow:
        def __init__(self): self.calls = 0
        def Render(self): self.calls += 1

    class Widget:
        def __init__(self): self._closed = False; self.render_window = RenderWindow()
        def GetRenderWindow(self): return self.render_window

    window = QDialog()
    qtbot.addWidget(window)
    window.show()
    widget = Widget()
    lifecycle = ViewportRedraw(window, widget)
    lifecycle.render()
    assert widget.render_window.calls == 1
    widget._closed = True
    lifecycle.render()
    assert widget.render_window.calls == 1


@pytest.mark.skipif(sys.platform != 'win32' or not os.environ.get('ECHODZPRO_TEST_3D'),
                    reason='Windows interactive VTK test not requested')
def test_presented_viewport_rotates_and_survives_hide_show(qtbot):
    from echodzpro.scene3d.worker import create_window

    payload = {'version': 1, 'tracks': [{'name': 'Synthetic', 'modality': 'Seismics',
        'points': [[-10., 0., 0.], [10., 0., 0.]], 'segments': [[0, 2]],
        'active': True, 'color': '#ffba08'}]}
    window = create_window(payload)
    qtbot.addWidget(window)
    window._retain_on_close = True
    window.resize(900, 650)
    window.show()
    window._vtk_widget.Initialize()
    window._vtk_widget.GetRenderWindow().Render()
    widget = window._vtk_widget
    qtbot.waitUntil(lambda: not widget._frame.isNull(), timeout=15000)

    def pixels():
        image = widget.grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        return np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
            image.height(), image.bytesPerLine())[:, :image.width() * 4].copy()

    before = pixels()
    assert before.max() > 100 and np.unique(before).size > 10
    camera = window._vtk_renderer.GetActiveCamera()
    # A VTK background job must defer GPU readback, then present the latest
    # rendered image after the job completes.
    frame_key = widget._frame.cacheKey()
    window._terrain_job = object()
    try:
        camera.Azimuth(5)
        widget.GetRenderWindow().Render()
        qtbot.wait(150)
        assert widget._frame.cacheKey() == frame_key
    finally:
        window._terrain_job = None
    qtbot.waitUntil(lambda: widget._frame.cacheKey() != frame_key, timeout=5000)
    # Basemap VTK construction is locked separately; network downloads do
    # not delay display of the rest of the scene.
    frame_key = widget._frame.cacheKey()
    widget._capture_lock.acquire()
    try:
        camera.Azimuth(5)
        widget.GetRenderWindow().Render()
        qtbot.wait(150)
        assert widget._frame.cacheKey() == frame_key
    finally:
        widget._capture_lock.release()
    qtbot.waitUntil(lambda: widget._frame.cacheKey() != frame_key, timeout=5000)
    position = camera.GetPosition()
    center = widget.rect().center()
    QTest.mousePress(widget, Qt.MouseButton.LeftButton, pos=center)
    QTest.mouseMove(widget, center + QPoint(80, 35), delay=10)
    QTest.mouseRelease(widget, Qt.MouseButton.LeftButton, pos=center + QPoint(80, 35))
    qtbot.waitUntil(lambda: camera.GetPosition() != position, timeout=5000)
    window.close()
    assert not window.isVisible()
    window.show()
    widget.GetRenderWindow().Render()
    qtbot.waitUntil(lambda: widget.isVisible() and not widget._frame.isNull(), timeout=5000)
    assert pixels().max() > 100
    window._force_close = True
    window.close()
