import pytest
from echodzpro.projects import save_project
from echodzpro.readers.rsd_project import import_many, reopen_rsd
from test_rsd_project import files


def test_order_is_atomic_and_persistent(tmp_path):
    a, b = files(tmp_path)
    project = import_many([a,b]).project
    first, second, third = project.entries
    project.select(third.id)
    history = project.history()
    history.apply("add", lambda c: c.add())
    stack = project.processing_history()
    x, y = first.profile.source.sha256, second.profile.source.sha256
    for invalid in [(x,x), (x,), (x,"unknown"), (x,y,x)]:
        with pytest.raises(ValueError):
            project.reorder_recordings(invalid)
        assert [e.id for e in project.entries] == [first.id,second.id,third.id]
    assert project.reorder_recordings([y,x])
    assert not project.reorder_recordings([y,x])
    assert project.active_id == third.id
    assert project.history() is history and project.processing_history() is stack
    assert [e.id for e in project.entries] == [second.id,third.id,first.id]
    restored = reopen_rsd(save_project(project,tmp_path/"order.echo")).project
    assert restored.active_id == third.id
    assert [e.id for e in restored.entries] == [second.id,third.id,first.id]
    assert restored.history().current.horizons == history.current.horizons


def test_order_dialog(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QDialog, QListWidget, QPushButton
    from echodzpro.ui.main import MainWindow
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w,"_dirty",False))
    window.track_plot.set_provider("none")
    a,b = files(tmp_path)
    window.attach_project(import_many([a,b]).project)
    active = window.session.active.id
    for accept in (False,True):
        def interact(dialog):
            listing = dialog.findChild(QListWidget)
            buttons = {button.text(): button for button in dialog.findChildren(QPushButton)}
            listing.setCurrentRow(1)
            assert not buttons["Move down"].isEnabled()
            buttons["Move up"].click()
            assert listing.currentRow() == 0
            assert not buttons["Remove selected"].isEnabled()
            assert buttons["Apply order"].isEnabled()
            return int(accept)
        monkeypatch.setattr(QDialog,"exec",interact)
        window.manage_recordings()
        assert [p for _,p in window.session.recordings] == ([b,a] if accept else [a,b])
        assert window.session.active.id == active and window._dirty == accept
        assert window.file_selector.currentIndex() == int(accept)
    for action, expected in [("undo",[a,b]), ("redo",[b,a])]:
        window.actions[action].trigger()
        assert [p for _,p in window.session.recordings] == expected
        assert window.session.active.id == active
