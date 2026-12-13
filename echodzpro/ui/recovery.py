"""Automatic recovery snapshots, independent of explicit saves."""
from pathlib import Path
from uuid import uuid4
from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtWidgets import QApplication, QWidget
from echodzpro.projects import Project
from .qt_import import ImportWorker


def snapshot(project):
    # Entries capture the current immutable catalogs and layers. Do not copy samples.
    result = Project(project.entries, project.active_id, rsd_crs=project.rsd_crs,
                     rsd_crs_origin=project.rsd_crs_origin)
    result._annotations = dict(project._annotations)
    result._cuts = dict(project._cuts)
    result._cut_metadata = dict(project._cut_metadata)
    return result


class Recovery(QWidget):
    def __init__(self, window):
        super().__init__(window)
        self.hide()
        self.window = window
        self.directory = Path(QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation)) / "EchoDZPRO" / "Recovery"
        self.worker = None
        self.reset()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.save)
        self.timer.start(180000)

    def reset(self):
        self.reject()
        self.path = self.directory / f"Recovery-{uuid4().hex}.echo"

    def reject(self):
        if self.worker is not None:
            self.worker.token.cancel()

    def save(self):
        w = self.window
        if (self.worker is not None or not w._dirty or not w.isVisible()
                or QApplication.activeModalWidget() or not w.actions["save_project"].isEnabled()):
            return
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            self.worker = ImportWorker(self.path, self, operation="save",
                                       project=snapshot(w.session.project))
            self.worker.finished.connect(self.finished)
            self.worker.start()
        except Exception as exc:
            w.statusBar().showMessage(f"Recovery copy failed: {exc}", 20000)

    def finished(self):
        worker = self.worker
        worker.wait()
        if worker.path == self.path:
            if worker.error:
                self.window.statusBar().showMessage(f"Recovery copy failed: {worker.error}", 20000)
            elif worker.result:
                self.window.statusBar().showMessage("Recovery copy updated.", 5000)
        self.worker = None
        worker.deleteLater()
