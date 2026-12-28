"""Filtering across recordings publishes a reversible, atomic recipe change."""
from pathlib import Path

import numpy as np
import pytest

from echodzpro.domain import Axis, Modality, Profile, SourceIdentity
from echodzpro.processing import Operation
from echodzpro.projects import Entry, Project


def _project(directory, radar=False, shapes=None):
    entries = []
    for index, rate in enumerate((8000., 8000., 1000.)):
        samples, traces = (64, 5) if shapes is None else shapes[index]
        profile = Profile(
            source=SourceIdentity(str(index) * 64, "gpr:txt" if radar else "bubbles:txt"),
            modality=Modality.GPR if radar else Modality.SEISMICS,
            amplitudes=np.zeros((samples, traces), dtype="f4"),
            record_ids=np.arange(1, traces + 1),
            amplitude_unit="count",
            sample_axes=[Axis("two_way_time", np.arange(samples) * (12.5 if radar else 1000. / rate),
                              "ns" if radar else "ms")],
        )
        entries.append(Entry.create(str(index), Path(directory) / f"recording-{index}.txt", profile))
    return Project(entries)


def test_filter_scope_rejects_invalid_all_and_reapplies_selected_atomically(qtbot, tmp_path, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QListWidget
    from echodzpro.ui.main import MainWindow

    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.track_plot.set_provider("none")
    project = _project(tmp_path)
    window.attach_project(project)
    history = [project.processing_history(str(i)) for i in range(3)]
    initial = [h.current for h in history]

    def edit(dialog):
        scope = dialog.findChild(QComboBox, "filterApplyScope")
        targets = dialog.findChild(QListWidget, "filterTargetProfiles")
        apply = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply)
        assert scope is not None and targets.count() == 3
        assert scope.currentText() == "Current profile"
        scope.setCurrentIndex(1)
        apply.click()  # Default 700 Hz exceeds Nyquist on recording-2.
        assert [h.current for h in history] == initial
        assert not window.history.can_undo

        scope.setCurrentIndex(2)
        targets.item(1).setCheckState(Qt.CheckState.Checked)
        apply.click()
        first = [h.current for h in history]
        assert [len(s.layers) for s in first] == [1, 1, 0]
        assert window.history.can_undo
        dialog.findChildren(QDoubleSpinBox)[1].setValue(450)
        apply.click()
        second = [h.current for h in history]
        assert [len(s.layers) for s in second] == [1, 1, 0]
        assert second[0].layers[0].value == second[1].layers[0].value == (100., 450., 10.)
        assert [s.layers[0].id for s in second[:2]] == [s.layers[0].id for s in first[:2]]
        assert window.history.undo()
        assert [h.current for h in history] == first
        assert window.history.undo()
        assert [h.current for h in history] == initial
        assert window.history.redo() and window.history.redo()
        assert [h.current for h in history] == second
        return 0

    monkeypatch.setattr(QDialog, "exec", edit)
    window.processing_panel.add(Operation.FFT_BP)


def test_cancelling_second_radar_destination_preserves_entire_batch(qtbot, tmp_path, monkeypatch):
    from echodzpro.readers.io import Cancelled
    from echodzpro.ui import qt_gpr
    from echodzpro.ui.main import MainWindow

    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.track_plot.set_provider("none")
    project = _project(tmp_path, radar=True)
    window.attach_project(project)
    before = [entry.processing for entry in project.entries]
    seen = []

    def evaluate(_, profile, recipe):
        seen.append(profile)
        if len(seen) == 2:
            raise Cancelled()
        return recipe.evaluate(profile.amplitudes, profile.valid_mask, fs=80e6)

    monkeypatch.setattr(qt_gpr, "compute_radar", evaluate)
    publish = window.processing_panel._publisher(Operation.RADAR_SHARED_DC, None)
    with pytest.raises(ValueError, match="cancelled"):
        publish((), ("0", "1", "2"))
    assert len(seen) == 2
    assert [entry.processing for entry in project.entries] == before
    assert not window.history.can_undo
    assert not window._dirty


def test_filter_scope_rolls_back_failed_render_and_can_retry(qtbot, tmp_path, monkeypatch):
    from echodzpro.ui.main import MainWindow

    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.track_plot.set_provider("none")
    project = _project(tmp_path)
    window.attach_project(project)
    original_refresh = window.refresh
    publish = window.processing_panel._publisher(Operation.FFT_BP, None)
    histories = [project.processing_history(str(i)) for i in range(3)]
    initial = [h.current for h in histories]

    def refresh():
        if histories[0].current is not initial[0]:
            raise ValueError("render failed")
        original_refresh()

    monkeypatch.setattr(window, "refresh", refresh)
    with pytest.raises(ValueError, match="render failed"):
        publish((100., 700., 10.), ("0", "1"))
    assert [h.current for h in histories] == initial
    assert not window.history.can_undo and not window._dirty
    monkeypatch.setattr(window, "refresh", original_refresh)
    publish((100., 700., 10.), ("0", "1"))
    assert [len(h.current.layers) for h in histories] == [1, 1, 0]


def test_migration_block_budget_on_inactive_destination(qtbot, tmp_path):
    from echodzpro.ui.main import MainWindow

    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.track_plot.set_provider("none")
    project = _project(tmp_path, shapes=((16, 8), (4096, 2100), (16, 8)))
    window.attach_project(project)
    publish = window.processing_panel._publisher(Operation.DIFFRACTION, None)
    with pytest.raises(ValueError, match=r"recording-1.txt: Aperture exceeds"):
        publish((1500, 4000, 3, 0, 0, 0, 0, .5), ("0", "1"))
    assert not any(entry.processing.layers for entry in project.entries)
    assert not window.history.can_undo and not window._dirty
