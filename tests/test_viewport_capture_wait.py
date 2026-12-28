from threading import Event

import numpy as np

from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.readers.io import Cancelled
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_viewer import ProfilePlot
from echodzpro.ui.viewer import geometry, render_frame
from echodzpro.ui.viewport_worker import ViewportWorker
from echodzpro.processing import Stack


def make_profile(identity, value):
    return Profile(source=SourceIdentity(identity*64, 'bubbles:txt'), modality='Seismics',
                   amplitudes=np.full((12, 10), value), record_ids=np.arange(10),
                   amplitude_unit='raw', sample_axes=[Axis('two_way_time', np.arange(12)*.125, 'ms')])


def test_capture_waits_for_current_frame_without_second_render(qtbot):
    entered, release = Event(), Event()
    calls, ready, errors = [], [], []
    p = make_profile('a', 4.)

    def slow_render(profile, display, viewport, **kwargs):
        calls.append(profile)
        entered.set()
        assert release.wait(5)
        return render_frame(profile, display, viewport, **kwargs)

    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(p)
    plot._timer.stop()
    worker = ViewportWorker(render=slow_render)
    worker.completed.connect(plot._on_viewport_completed)
    worker.failed.connect(plot._on_viewport_failed)
    plot._viewport_worker = worker
    try:
        plot._viewport_pending = True
        worker.request(p, geometry(p), geometry(p).bounds)
        assert entered.wait(5)
        plot.when_viewport_ready(lambda: ready.append(plot.frame), errors.append)
        qtbot.wait(30)
        assert not ready and not errors and len(calls) == 1
        release.set()
        qtbot.waitUntil(lambda: bool(ready), timeout=5000)
        assert len(ready) == 1 and ready[0] is plot.frame and not errors
        assert len(calls) == 1
    finally:
        release.set()
        assert worker.close(5)


def test_capture_is_cancelled_on_profile_change(qtbot):
    entered, release = Event(), Event()
    ready, errors = [], []
    p, other = make_profile('a', 4.), make_profile('b', 7.)

    def slow_render(profile, display, viewport, **kwargs):
        entered.set()
        assert release.wait(5)
        kwargs['check']()

    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(p)
    plot._timer.stop()
    worker = ViewportWorker(render=slow_render)
    worker.completed.connect(plot._on_viewport_completed)
    worker.failed.connect(plot._on_viewport_failed)
    plot._viewport_worker = worker
    try:
        plot._viewport_pending = True
        worker.request(p, geometry(p), geometry(p).bounds)
        assert entered.wait(5)
        plot.when_viewport_ready(lambda: ready.append(True), errors.append)
        plot.set_profile(other)
        release.set()
        qtbot.waitUntil(lambda: bool(errors), timeout=5000)
        assert not ready and len(errors) == 1 and isinstance(errors[0], Cancelled)
    finally:
        release.set()
        assert worker.close(5)


def test_capture_waits_until_pan_finishes_and_contrast_is_updated(qtbot, monkeypatch):
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(make_profile('c', 4.))
    plot._timer.stop()
    plot._window_contrast_enabled = True
    plot._panning = True
    calls, ready, errors = [], [], []
    original = plot._update_window_contrast

    def update():
        assert not plot._panning
        original()
        calls.append(tuple(plot._levels))

    monkeypatch.setattr(plot, '_update_window_contrast', update)
    plot.when_viewport_ready(lambda: ready.append(tuple(plot._levels)), errors.append)
    qtbot.wait(30)
    assert not ready and not calls and not errors
    plot._finish_pan()
    qtbot.waitUntil(lambda: bool(ready), timeout=5000)
    assert calls and ready == [calls[-1]] and not errors


def test_capture_reports_render_failure_and_can_retry(qtbot):
    entered, release = Event(), Event()
    errors, ready = [], []
    p = make_profile('a', 4.)

    def fail(profile, display, viewport, **kwargs):
        entered.set()
        assert release.wait(5)
        raise ValueError('simulated render failure')

    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(p)
    plot._timer.stop()
    worker = ViewportWorker(render=fail)
    worker.completed.connect(plot._on_viewport_completed)
    worker.failed.connect(plot._on_viewport_failed)
    plot._viewport_worker = worker
    try:
        plot._viewport_pending = True
        worker.request(p, geometry(p), geometry(p).bounds)
        assert entered.wait(5)
        plot.when_viewport_ready(lambda: ready.append(True), errors.append)
        release.set()
        qtbot.waitUntil(lambda: bool(errors), timeout=5000)
        assert not ready and 'simulated render failure' in str(errors[0])
        assert plot.frame is None
        plot.when_viewport_ready(lambda: ready.append(True), errors.append)
        assert ready == [True] and plot.frame is not None
    finally:
        release.set()
        assert worker.close(5)


def test_capture_reports_cancellation_when_processing_changes(qtbot):
    entered, release = Event(), Event()
    errors, ready = [], []
    p = make_profile('a', 4.)
    def slow(profile, display, viewport, **kwargs):
        entered.set()
        assert release.wait(5)
        kwargs['check']()
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(p)
    plot._timer.stop()
    worker = ViewportWorker(render=slow)
    worker.completed.connect(plot._on_viewport_completed)
    worker.failed.connect(plot._on_viewport_failed)
    plot._viewport_worker = worker
    try:
        plot._viewport_pending = True
        worker.request(p, geometry(p), geometry(p).bounds)
        assert entered.wait(5)
        plot.when_viewport_ready(lambda: ready.append(True), errors.append)
        plot.set_processing(Stack().add('Gain', 2))
        assert len(errors) == 1 and isinstance(errors[0], Cancelled)
        assert not ready
    finally:
        release.set()
        assert worker.close(5)


def test_main_window_is_disabled_while_waiting_for_worker_shutdown(qtbot):
    entered, release = Event(), Event()

    def slow_render(profile, display, viewport, **kwargs):
        entered.set()
        assert release.wait(5)
        kwargs['check']()

    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, '_dirty', False))
    worker = ViewportWorker(render=slow_render)
    window.plot._viewport_worker = worker
    window.show()
    try:
        worker.request(None, None, ((0, 1), (0, 1)))
        assert entered.wait(5)
        window.close()
        assert window.isVisible() and not window.isEnabled()
        release.set()
        qtbot.waitUntil(lambda: not window.isVisible(), timeout=5000)
        assert not worker.running
    finally:
        release.set()
        worker.close(5)
