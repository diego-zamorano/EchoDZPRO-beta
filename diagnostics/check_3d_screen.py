"""Check desktop presentation, separately from VTK's internal framebuffer.

Run on an interactive Windows desktop with the test window unobscured:
    python diagnostics/check_3d_screen.py
No acquisition files or network access are used.
"""
import sys

import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from echodzpro.scene3d.worker import create_window


def main():
    app = QApplication.instance() or QApplication(sys.argv)
    payload = {'version': 1, 'tracks': [{'name': 'Diagnostic', 'modality': 'Seismics',
        'points': [[-10., 0., 0.], [10., 0., 0.]], 'segments': [[0, 2]],
        'active': True, 'color': '#ffba08'}]}
    window = create_window(payload)
    window.setWindowTitle('EchoDZPRO — 3D desktop presentation check')
    window.showMaximized()
    window._vtk_widget.Initialize()
    window._vtk_widget.GetRenderWindow().Render()
    result = {'code': 2}

    def inspect():
        widget = window._vtk_widget
        screen = widget.screen()
        pos = widget.mapToGlobal(widget.rect().topLeft())
        image = screen.grabWindow(0, pos.x(), pos.y(), widget.width(), widget.height()).toImage()
        image = image.convertToFormat(QImage.Format.Format_RGBA8888)
        if image.isNull() or image.width() < 100 or image.height() < 100:
            print('INCONCLUSIVE: desktop screenshot unavailable or too small', flush=True)
        else:
            pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
                image.height(), image.bytesPerLine())[:, :image.width() * 4].reshape(-1, 4)
            orange = ((pixels[:, 0] > 160) & (pixels[:, 1] > 80) & (pixels[:, 2] < 80)).sum()
            if orange > 10:
                print(f'PASS: {orange} visible orange track pixels on desktop', flush=True)
                result['code'] = 0
            else:
                print('FAIL: synthetic track not visible on desktop; ensure the window is unobscured', flush=True)
                result['code'] = 1
        window.close()
        app.quit()

    QTimer.singleShot(1500, inspect)
    app.exec()
    return result['code']


if __name__ == '__main__':
    raise SystemExit(main())
