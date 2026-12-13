import pytest
from PySide6.QtWidgets import QDialog
from echodzpro.ui import qt_import, qt_merge, qt_picking
from echodzpro.readers.io import Cancelled
from echodzpro.ui.demo import demo_project
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_export import ExportDialog


@pytest.mark.parametrize("operation", ["export", "import", "merge", "bottom", "save"])
@pytest.mark.parametrize("action", ["close", "error", "cancel"])
def test_job_preserves_session(qtbot, monkeypatch, operation, action):
    from time import monotonic, sleep

    window = MainWindow()
    qtbot.addWidget(window)
    project, metadata = demo_project()
    window.attach_project(project, metadata=metadata, demo=True)
    window.show()
    original = window.session.project

    def job(*args, token, progress, **kwargs):
        if operation in ("import", "merge", "save"):
            progress("Reading", 2, 5)
        else:
            progress(2, 5)
        if action == "error":
            raise OSError("Simulated failure")
        deadline = monotonic() + 5
        while monotonic() < deadline:
            token.check()
            sleep(0.01)
        raise TimeoutError("Close did not request cancellation")

    if operation == "export":
        dialog = ExportDialog(lambda t, p: job(token=t, progress=p), window)
    elif operation == "import":
        monkeypatch.setattr(qt_import, "import_recording", job)
        dialog = qt_import.ImportDialog("example.RSD", window)
    elif operation == "save":
        monkeypatch.setattr(qt_import, "save_project", job)
        dialog = qt_import.ImportDialog("example.echo", window, operation="save", project=project)
    elif operation == "merge":
        monkeypatch.setattr(qt_merge, "write_merge", job)
        dialog = qt_merge.MergeProgress(None, "example.sgy", {}, QDialog(window))
    else:
        monkeypatch.setattr(qt_picking, "detect_bottom", job)
        dialog = qt_picking.BottomDialog(project.entries[0].profile, None, window)
    if action != "error":
        dialog.bar.valueChanged.connect(window.close if action == "close" else dialog.cancel.click)
    with pytest.raises(OSError if action == "error" else Cancelled):
        dialog.execute()
    assert dialog.bar.value() == 40
    assert not dialog.worker.isRunning()
    assert window.isVisible()
    assert window.session.project is original
    assert window.close()
