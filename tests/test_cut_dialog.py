import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtCore import QPointF
from types import SimpleNamespace

from echodzpro.picking.files import load_picking
from echodzpro.projects import Project
from echodzpro.projects.cut_export import export_segments
from echodzpro.readers.io import Cancelled, CancellationToken
from echodzpro.readers.rsd_project import import_recording
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_cut import CutDialog
from echodzpro.ui.qt_tiles import TileLayer
from test_merge_026 import file


@pytest.mark.parametrize("extension", [".txt", ".sgy"])
def test_split_exports_preserve_samples_picks_and_source(tmp_path, extension):
    entry = file(tmp_path, "original.txt", 1, 30)
    before = entry.path.read_bytes()
    outputs = export_segments(entry, (1, 3), tmp_path, suffix=extension)
    assert len(outputs) == 3
    for path, start, stop in zip(outputs, (0, 1, 3), (1, 3, 4)):
        profile = import_recording(path).project.entries[0].profile
        np.testing.assert_array_equal(profile.amplitudes, entry.profile.amplitudes[:, start:stop])
        catalog = load_picking(profile, path.with_suffix(".epick"))
        assert len(catalog.get(1).picks) == stop - start
    assert entry.path.read_bytes() == before
    with pytest.raises(FileExistsError):
        export_segments(entry, (1, 3), tmp_path, suffix=extension)


def test_cancel_after_staging_leaves_no_exports(tmp_path):
    entry = file(tmp_path, "original.txt", 1, 30)
    token = CancellationToken()
    with pytest.raises(Cancelled):
        export_segments(entry, (2,), tmp_path, suffix=".txt", token=token,
                        progress=lambda *_: token.cancel())
    assert list(tmp_path.iterdir()) == [entry.path]


def test_previously_processed_segments_never_claim_raw_txt_or_original_segy(tmp_path):
    entry = file(tmp_path, 'original.txt', 1, 30)
    with pytest.raises(ValueError, match='SEG-Y'):
        export_segments(entry, (2,), tmp_path, suffix='.txt', previous_processing=True)
    outputs = export_segments(entry, (2,), tmp_path, suffix='.sgy', previous_processing=True)
    for output in outputs:
        assert b'PRODUCT filtered' in output.read_bytes()[:3200]


def test_never_overwrites_an_existing_output_or_pick(tmp_path):
    entry = file(tmp_path, "original.txt", 1, 30)
    original = entry.path.read_bytes()
    reserved = tmp_path / "original_cut002.epick"
    reserved.write_bytes(b"existing picking")
    with pytest.raises(FileExistsError):
        export_segments(entry, (2,), tmp_path, suffix=".txt")
    assert reserved.read_bytes() == b"existing picking"
    assert entry.path.read_bytes() == original
    assert set(tmp_path.iterdir()) == {entry.path, reserved}


def test_cut_output_alias_of_original_is_rejected(tmp_path):
    import os

    entry = file(tmp_path, "original.txt", 1, 30)
    original = entry.path.read_bytes()
    alias = tmp_path / "original_cut002.txt"
    os.link(entry.path, alias)
    with pytest.raises(FileExistsError):
        export_segments(entry, (2,), tmp_path, suffix=".txt")
    assert entry.path.read_bytes() == original == alias.read_bytes()
    assert set(tmp_path.iterdir()) == {entry.path, alias}


def test_cut_rolls_back_published_segments_on_write_conflict(tmp_path, monkeypatch):
    import os

    entry = file(tmp_path, "original.txt", 1, 30)
    link = os.link
    collision = tmp_path / "original_cut002.txt"

    def collide(source, destination, *args, **kwargs):
        if destination == collision:
            collision.write_bytes(b"other writer")
        return link(source, destination, *args, **kwargs)

    monkeypatch.setattr(os, "link", collide)
    with pytest.raises(FileExistsError):
        export_segments(entry, (2,), tmp_path, suffix=".txt")
    assert collision.read_bytes() == b"other writer"
    assert set(tmp_path.iterdir()) == {entry.path, collision}


def test_cut_dialog_marks_and_keeps_interval(tmp_path, qtbot, monkeypatch):
    entry = file(tmp_path, "original.txt", 1, 30)
    monkeypatch.setattr(TileLayer, "schedule", lambda *args: None)
    window = MainWindow()
    qtbot.addWidget(window)
    window.attach_project(Project([entry]))
    dialog = CutDialog(window, entry)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.indices.setText("2 3")
    assert dialog._read_indices() and dialog.split.isEnabled()
    dialog._undo()
    assert not dialog.markers
    dialog._redo()
    assert dialog.markers == (2, 3)
    dialog.indices.setText("2 4")
    assert not dialog._read_indices() and not dialog.split.isEnabled()
    dialog.first.setValue(2)
    dialog.last.setValue(4)
    qtbot.mouseClick(dialog.apply, Qt.MouseButton.LeftButton)
    assert dialog.result_options == (2, 4, False)


def test_map_interval_selection_and_merge_order(tmp_path, qtbot, monkeypatch):
    from echodzpro.ui.qt_merge import MergeDialog
    from PySide6.QtWidgets import QToolButton

    a = file(tmp_path, "a.txt", 1, 30)
    b = file(tmp_path, "b.txt", 5, 30.2)
    monkeypatch.setattr(TileLayer, "schedule", lambda *args: None)
    window = MainWindow()
    qtbot.addWidget(window)
    window.attach_project(Project([a, b]))
    cut = CutDialog(window, a)
    merge = MergeDialog(window)
    for dialog in (cut, merge):
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitExposed(dialog)

    def click(dialog, point, method):
        scene = dialog.map.getViewBox().mapViewToScene(QPointF(*point))
        method(SimpleNamespace(button=lambda: Qt.MouseButton.LeftButton, scenePos=lambda: scene))

    assert len(cut.map.listDataItems()) >= 5
    click(cut, cut.route[1], cut._click)
    assert cut.interval_start == 2 and not cut.apply.isEnabled()
    click(cut, cut.route[3], cut._click)
    assert (cut.first.value(), cut.last.value()) == (2, 4)
    home = next(w for w in cut.findChildren(QToolButton) if w.accessibleName() == "Fit tracks")
    assert home.text() == "" and not home.icon().isNull()
    right = next(w for w in cut.findChildren(QToolButton) if w.accessibleName() == "Pan right")
    start = cut.map.getViewBox().viewRange()[0]
    right.click()
    assert cut.map.getViewBox().viewRange()[0][0] > start[0]

    click(merge, merge.routes[0][1], merge.clicked)
    click(merge, merge.routes[0][2], merge.clicked)
    click(merge, merge.routes[1][1], merge.clicked)
    click(merge, merge.routes[1][3], merge.clicked)
    assert merge.plan.selected == ((0, 1, 3), (1, 1, 4))
    merge.values[1][0].setValue(1)
    assert merge.plan is None
    merge.values[0][0].setValue(2)
    assert merge.plan.entries == (b, a)
    assert merge.plan.selected == ((0, 1, 4), (1, 1, 3))
