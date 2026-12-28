"""Windows presentation of VTK frames through a separate Qt widget.

The VTK render target is hidden; Qt composes a copy after rendering has
finished. This keeps Qt painting out of VTK's native OpenGL widget.
"""
import sys

from vtkmodules.qt.QVTKRenderWindowInteractor import QVTKRenderWindowInteractor


if sys.platform != 'win32':
    ViewportWidget = QVTKRenderWindowInteractor
else:
    import numpy as np
    from threading import Lock
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QSizePolicy, QWidget
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter

    class _NativeViewport(QVTKRenderWindowInteractor):
        """Guard against repeated Qt-driven finalization of one VTK context."""
        def __init__(self,parent=None):
            super().__init__(parent)
            self._echo_finalized=False

        def Finalize(self):
            if not self._echo_finalized:
                self._echo_finalized=True
                self._Timer.stop()
                super().Finalize()

    class ViewportWidget(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self._native = _NativeViewport(self)
            self._native.hide()
            self._native.GetRenderWindow().SetOffScreenRendering(1)
            self._frame = QImage()
            self._closed = False
            self._capture_lock = Lock()
            self.setFocusPolicy(Qt.FocusPolicy.WheelFocus)
            self.setMouseTracking(True)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self._capture = vtkWindowToImageFilter()
            self._capture.SetInput(self._native.GetRenderWindow())
            self._capture.SetInputBufferTypeToRGB()
            self._capture.ReadFrontBufferOff()
            self._capture.ShouldRerenderOff()
            self._copy_timer = QTimer(self)
            self._copy_timer.setSingleShot(True)
            self._copy_timer.timeout.connect(self._copy_frame)
            self._observer = self._native.GetRenderWindow().AddObserver('EndEvent', self._render_finished)

        def __getattr__(self, name):
            native = self.__dict__.get('_native')
            if native is not None:
                return getattr(native, name)
            raise AttributeError(name)

        def _render_finished(self, *_):
            if not self._closed and not self._copy_timer.isActive():
                self._copy_timer.start(0)

        def _copy_frame(self):
            if self._closed or not self.isVisible():
                return
            # VTK readback must not overlap scene export/import/terrain work.
            # On Windows this can stall the graphics driver even though the
            # worker operates on a copied dataset. Retry the latest frame once
            # the owning dialog has finished the background job.
            owner = self.window()
            while owner is not None:
                if getattr(owner, '_terrain_job', None) is not None:
                    self._copy_timer.start(50)
                    return
                owner = owner.parentWidget()
            if not self._capture_lock.acquire(blocking=False):
                self._copy_timer.start(50)
                return
            try:
                self._capture.Modified()
                self._capture.Update()
                output = self._capture.GetOutput()
                width, height, _ = output.GetDimensions()
                scalars = output.GetPointData().GetScalars()
                if width <= 0 or height <= 0 or scalars is None:
                    return
                pixels = np.ascontiguousarray(vtk_to_numpy(scalars).reshape(height, width, 3)[::-1])
                self._frame = QImage(pixels.data, width, height, width * 3,
                                     QImage.Format.Format_RGB888).copy()
            finally:
                self._capture_lock.release()
            self.update()

        def paintEvent(self, event):
            painter = QPainter(self)
            painter.fillRect(self.rect(), Qt.GlobalColor.black)
            if not self._frame.isNull():
                painter.drawImage(self.rect(), self._frame)
            painter.end()

        def resizeEvent(self, event):
            self._native.resize(self.size())
            self._native.resizeEvent(event)
            super().resizeEvent(event)

        def mousePressEvent(self, event): self._native.mousePressEvent(event)
        def mouseReleaseEvent(self, event): self._native.mouseReleaseEvent(event)
        def mouseMoveEvent(self, event): self._native.mouseMoveEvent(event)
        def wheelEvent(self, event): self._native.wheelEvent(event)
        def keyPressEvent(self, event): self._native.keyPressEvent(event)
        def keyReleaseEvent(self, event): self._native.keyReleaseEvent(event)
        def enterEvent(self, event): self._native.enterEvent(event)
        def leaveEvent(self, event): self._native.leaveEvent(event)

        def closeEvent(self, event):
            if not self._closed:
                self._closed = True
                self._copy_timer.stop()
                self._native.GetRenderWindow().RemoveObserver(self._observer)
                self._native.close()
            super().closeEvent(event)
