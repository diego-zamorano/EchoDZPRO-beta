"""Minimal Qt/PyQtGraph environment probe, not the production viewer."""
from pathlib import Path
import traceback
import os
import numpy as np
os.environ["PYQTGRAPH_QT_LIB"] = "PySide6"
import pyqtgraph as pg
from PySide6.QtCore import QFile, QIODevice, Qt, QTimer
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget, QLabel, QPushButton
from echodzpro import __version__

UI_PATH = Path(__file__).with_name("probe.ui")


def synthetic_image():
    """Deterministic asymmetric fixture: rows are samples, columns traces."""
    x = np.arange(128, dtype=np.float32)[None, :]
    y = np.arange(64, dtype=np.float32)[:, None]
    return np.sin(x / 9 + y / 4).astype(np.float32)


class ProbeWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"EchoDZPRO v{__version__} | Environment probe")
        file = QFile(str(UI_PATH))
        if not file.open(QIODevice.OpenModeFlag.ReadOnly):
            raise RuntimeError(f"Cannot open UI: {UI_PATH}: {file.errorString()}")
        loader = QUiLoader()
        try:
            panel = loader.load(file, self)
        finally:
            file.close()
        if panel is None:
            raise RuntimeError(f"Cannot load UI: {loader.errorString()}")
        self.setCentralWidget(panel)
        self.event_label = panel.findChild(QLabel, "eventLabel")
        self.reset_button = panel.findChild(QPushButton, "resetButton")
        self.close_button = panel.findChild(QPushButton, "closeButton")
        host = panel.findChild(QWidget, "plotHost")
        self.plot = pg.PlotWidget(background="k")
        host.layout().addWidget(self.plot)
        self.plot.setLabel("bottom", "Synthetic trace index")
        self.plot.setLabel("left", "Synthetic sample index")
        self.image = pg.ImageItem(axisOrder="row-major")
        self.data = synthetic_image()
        self.data.setflags(write=False)
        self.image.setImage(self.data, autoLevels=False, levels=(-1, 1))
        self.plot.addItem(self.image)
        self.plot.getViewBox().invertY(True)
        self.click_count = 0
        self.key_count = 0
        self.plot.scene().sigMouseClicked.connect(self._on_click)
        self.reset_button.clicked.connect(self.reset_view)
        self.close_button.clicked.connect(self.close)
        self.shortcuts = []
        for key, dx, dy in (("Left", -5, 0), ("Right", 5, 0), ("Up", 0, -5), ("Down", 0, 5)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(lambda dx=dx, dy=dy: self._pan(dx, dy))
            self.shortcuts.append(shortcut)
        self.resize(850, 520)
        self.reset_view()

    def reset_view(self):
        self.plot.setRange(xRange=(0, 128), yRange=(0, 64), padding=0, disableAutoRange=True)
        self.event_label.setText("View reset")

    def _pan(self, dx, dy):
        self.plot.getViewBox().translateBy(x=dx, y=dy)
        self.key_count += 1
        self.event_label.setText(f"Keyboard events: {self.key_count}")

    def _on_click(self, event):
        vb = self.plot.getViewBox()
        if vb.sceneBoundingRect().contains(event.scenePos()):
            p = vb.mapSceneToView(event.scenePos())
            self.click_count += 1
            self.event_label.setText(f"Plot click {self.click_count}: {p.x():.1f}, {p.y():.1f}")


def run(smoke=False):
    """Own the event loop; smoke mode verifies a rendered widget then exits."""
    app = QApplication(sys_argv())
    app.setApplicationName("EchoDZPRO")
    window = ProbeWindow()
    window.show()
    if smoke:
        def verify():
            try:
                pixmap = window.plot.grab()
                if pixmap.isNull() or pixmap.width() < 100 or pixmap.height() < 100:
                    raise RuntimeError("Qt render is empty")
                if not window.close() or window.isVisible():
                    raise RuntimeError("Window failed to close")
                print("GUI smoke OK", flush=True)
                app.exit(0)
            except Exception:
                traceback.print_exc()
                app.exit(1)
        QTimer.singleShot(250, verify)
        QTimer.singleShot(10000, lambda: app.exit(3))
    return app.exec()


def sys_argv():
    # Do not pass application-specific CLI flags to Qt.
    return ["EchoDZPRO"]
