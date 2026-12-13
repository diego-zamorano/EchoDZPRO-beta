"""Prepare trace-aligned airborne navigation without blocking the UI."""
from PySide6.QtCore import QThread, Qt
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QProgressBar, QPushButton
from echodzpro.readers.io import CancellationToken


class NavigationWorker(QThread):
    def __init__(self, profile, path, parent=None):
        super().__init__(parent)
        self.profile, self.path = profile, path
        self.token = CancellationToken()
        self.result = self.error = None

    def run(self):
        try:
            from echodzpro.readers.airborne_navigation import prepare_airborne_navigation
            self.result = prepare_airborne_navigation(self.profile, self.path, token=self.token)
        except Exception as exc:
            self.error = exc


class NavigationDialog(QDialog):
    def __init__(self, profile, path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Attach airborne navigation")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        layout = QVBoxLayout(self)
        self.label = QLabel("Verifying navigation and source...")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.cancel = QPushButton("Cancel")
        for widget in (self.label, self.bar, self.cancel):
            layout.addWidget(widget)
        self.worker = NavigationWorker(profile, path, self)
        self.worker.finished.connect(self.accept)
        self.cancel.clicked.connect(self.reject)

    def reject(self):
        self.worker.token.cancel()
        self.cancel.setEnabled(False)
        self.label.setText("Cancelling...")

    def execute(self):
        self.worker.start()
        try:
            self.exec()
            self.worker.wait()
            self.worker.token.check()
            if self.worker.error is not None:
                raise self.worker.error
            return self.worker.result, self.worker.token
        finally:
            if self.worker.isRunning():
                self.worker.token.cancel()
                self.worker.wait()
