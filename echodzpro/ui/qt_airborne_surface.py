"""Cancellable background import of instrument-coordinate surface picks."""
from PySide6.QtCore import QThread, Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QProgressBar, QPushButton

from echodzpro.readers.airborne_surface_csv import read_surface_csv
from echodzpro.readers.io import CancellationToken


class SurfaceImportWorker(QThread):
    def __init__(self, path, profile, parent=None):
        super().__init__(parent)
        self.path, self.profile = path, profile
        self.token = CancellationToken()
        self.result = self.error = None

    def run(self):
        try:
            self.result = read_surface_csv(self.path, self.profile, token=self.token)
            from .airborne_surface_render import AirborneSurfaceView
            AirborneSurfaceView(self.profile, self.result[0])
            self.token.check()
        except Exception as exc:
            self.error = exc


class SurfaceImportDialog(QDialog):
    def __init__(self, path, profile, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Load airborne surface")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        layout = QVBoxLayout(self)
        self.label = QLabel("Reading instrument times (ns); ReflexW delays are not applied.")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.cancel = QPushButton("Cancel")
        for widget in (self.label, self.bar, self.cancel):
            layout.addWidget(widget)
        self.worker = SurfaceImportWorker(path, profile, self)
        self.worker.finished.connect(self.accept)
        self.cancel.clicked.connect(self.reject)

    def reject(self):
        self.worker.token.cancel()
        self.cancel.setEnabled(False)
        self.label.setText("Cancelling...")

    def execute(self):
        self.worker.start()
        self.exec()
        self.worker.wait()
        self.worker.token.check()
        if self.worker.error is not None:
            raise self.worker.error
        return self.worker.result
