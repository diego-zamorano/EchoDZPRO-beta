import numpy as np
from PySide6.QtCore import Qt
from echodzpro.picking.catalog import Pick
from echodzpro.ui.main import MainWindow


def test_checkpoint_survives_history_limit_and_branch_and_restores_plot(qtbot):
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda obj: setattr(obj, "_dirty", False))
    w.show()
    w.open_demo()
    profile = w.session.active.profile
    history = w.session.project.history()

    def pick(i):
        before = history.current
        after = history.apply("Pick", lambda c: c.edit_bottom(((profile.key_at(i), Pick.for_profile(profile, 2.0)),)))
        w._record_change("Pick", history, before, after, picking=True)

    pick(0)
    pick(1)
    w.refresh()
    assert w._save_checkpoint(0, "First pick")
    assert len(w.session.selected_horizon.picks) == 2
    assert w.history.cursor == 2
    assert w.history.undo()
    pick(1)  # Create a new branch; the checkpoint must remain independent.
    for i in range(2, 27):
        pick(i)
    w.refresh()
    assert len(w.history.actions) == 20
    assert w.history_list.item(0).text() == "📌 First pick"
    assert len(w.session.selected_horizon.picks) == 27
    qtbot.mouseClick(w.history_list.viewport(), Qt.MouseButton.LeftButton,
                     pos=w.history_list.visualItemRect(w.history_list.item(0)).center())
    assert set(w.session.selected_horizon.picks) == {profile.key_at(0)}
    assert np.isfinite(w.plot.picking_tool.curves[1].getData()[1]).sum() == 1
    assert w._checkpoints[1][0] == "Before restoring First pick"
    w._restore_checkpoint(1)
    assert len(w.session.selected_horizon.picks) == 27


def test_checkpoint_refuses_unreachable_history_without_changing_state(qtbot):
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda obj: setattr(obj, "_dirty", False))
    w.show()
    w.open_demo()
    w.history.record("First action", lambda: None, lambda: None)
    w.history.record("Cannot undo")
    w.history.record("Another action", lambda: None, lambda: None)
    w.refresh()
    assert not w._save_checkpoint(0, "No access")
    assert w.history.cursor == 3
    assert not w._checkpoints


def test_history_context_menu_saves_named_checkpoint(qtbot, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    import echodzpro.ui.main as main
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda obj: setattr(obj, "_dirty", False))
    w.show()
    w.open_demo()
    w.history.record("A state")
    w.refresh()
    class Menu:
        def __init__(self, parent): self.action = object()
        def addAction(self, label): return self.action
        def exec(self, pos): return self.action
    monkeypatch.setattr(main, "QMenu", Menu)
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: ("Fondo", True))
    qtbot.wait(100)
    pos = w.history_list.visualItemRect(w.history_list.item(0)).center()
    assert w.history_list.itemAt(pos) is not None
    w.history_list.customContextMenuRequested.emit(pos)
    assert w._checkpoints[0][0] == "Fondo"


def test_checkpoint_restores_processing_and_multiple_profiles(qtbot):
    w = MainWindow()
    qtbot.addWidget(w, before_close_func=lambda obj: setattr(obj, "_dirty", False))
    w.show()
    w.open_demo()
    first_id = w.session.active.id
    w.processing_panel.command(lambda stack: stack.add("Gain", 2), "Gain")
    first_stack = w.session.active.processing
    w.profiles.setCurrentRow(1)
    second_id = w.session.active.id
    w.processing_panel.command(lambda stack: stack.add("Gain", 3), "Gain")
    second_stack = w.session.active.processing
    assert w._save_checkpoint(1, "Both profiles")
    w.processing_panel.command(lambda stack: stack.add("Offset", 4), "Offset")
    w._restore_checkpoint(0)
    assert w.session.active.id == second_id
    assert next(e for e in w.session.entries if e.id == first_id).processing == first_stack
    assert w.session.active.processing == second_stack
