from types import SimpleNamespace
from threading import Event

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from echodzpro.ui.qt_similar_traces import SimilarTracesDialog
from echodzpro.ui.viewer import geometry, render_frame
from test_picking import profile


def dialog(qtbot, compute, p=None, **kwargs):
    p = p or profile()
    d = SimilarTracesDialog(p, render_frame(p, geometry(p)), compute, **kwargs)
    qtbot.addWidget(d)
    d.show()
    qtbot.waitUntil(d.isVisible)
    return d


def test_visual_selection_multiple_examples_preview_and_accept(qtbot):
    received = []
    def compute(examples, threshold, token, progress):
        received.append((examples, threshold))
        progress(1, 1)
        return SimpleNamespace(records=(9, 44))
    d = dialog(qtbot, compute)
    assert d.threshold.value() == .80
    # Click two trace centres on the displayed profile, then zoom/pan remains
    # independent of the positions returned to the algorithm.
    view = d.plot.getViewBox()
    for x in (1., 3.):
        point = d.plot.mapFromScene(view.mapViewToScene(QPointF(x, 2.)))
        QTest.mouseClick(d.plot.viewport(), Qt.MouseButton.LeftButton, pos=point)
    assert d.examples == [0, 2]
    d._start()
    qtbot.waitUntil(lambda: d._worker is None, timeout=10000)
    assert received == [((0, 2), .8)]
    assert d.apply_button.isEnabled() and not d.overlay.path().isEmpty()
    d.apply_button.click()
    assert d.result() == d.DialogCode.Accepted
    assert d.selection.records == (9, 44)


def test_manual_mode_can_mark_nodata_example_without_correlation(qtbot):
    mask = np.ones((5, 4), dtype=bool)
    mask[:, 2] = False
    p = profile(valid_mask=mask)
    calls = []
    def compute(examples, threshold, token, progress):
        calls.append((examples, threshold))
        return SimpleNamespace(records=(44,))
    d = dialog(qtbot, compute, p)
    d._toggle_example(2)
    assert not d.examples
    d.auto_match.setChecked(False)
    d._toggle_example(2)
    assert d.examples == [2]
    d._start()
    qtbot.waitUntil(lambda: d._worker is None, timeout=10000)
    assert calls == [((2,), None)] and d.apply_button.isEnabled()


def test_all_matches_and_stale_profile_cannot_be_applied(qtbot):
    fresh = [True]
    d = dialog(qtbot, lambda *args: SimpleNamespace(records=(9, 12, 44, 70)),
               is_current=lambda: fresh[0])
    d._toggle_example(0)
    d._start()
    qtbot.waitUntil(lambda: d._worker is None, timeout=10000)
    assert not d.apply_button.isEnabled()
    assert 'All traces' in d.status.text()
    d.compute = lambda *args: SimpleNamespace(records=(9,))
    d._start()
    qtbot.waitUntil(lambda: d._worker is None, timeout=10000)
    assert d.apply_button.isEnabled()
    fresh[0] = False
    d.apply_button.click()
    assert d.result() != d.DialogCode.Accepted and d.selection is None


def test_cancel_waits_for_worker_and_does_not_publish(qtbot):
    entered, release = Event(), Event()
    def compute(examples, threshold, token, progress):
        entered.set()
        assert release.wait(5)
        token.check()
        return SimpleNamespace(records=(9,))
    d = dialog(qtbot, compute)
    d._toggle_example(0)
    d._start()
    assert entered.wait(5)
    d.reject()
    assert d._worker is not None and d._worker.token._event.is_set()
    release.set()
    qtbot.waitUntil(lambda: d._worker is None, timeout=10000)
    assert d.result() == d.DialogCode.Rejected and d.selection is None


def test_automatic_preview_and_example_undo_redo(qtbot):
    calls=[]
    def compute(examples,threshold,token,progress):
        calls.append(tuple(examples))
        return SimpleNamespace(records=tuple((9,12,44,70)[i] for i in examples))
    d=dialog(qtbot,compute)
    d._toggle_example(0);d._toggle_example(2)
    qtbot.waitUntil(lambda: bool(calls) and d._worker is None,timeout=5000)
    assert calls[-1]==(0,2) and d.apply_button.isEnabled()
    d.plot.setFocus()
    QTest.keyClick(d,Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier)
    assert d.examples==[0]
    QTest.keyClick(d,Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
    assert d.examples==[0,2]
