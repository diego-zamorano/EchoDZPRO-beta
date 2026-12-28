import numpy as np
from threading import Event
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel

from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.ui.qt_viewer import ProfilePlot
from echodzpro.ui.viewer import geometry, render_frame
from echodzpro.ui.viewport_worker import ViewportWorker
from echodzpro.processing import Stack
from echodzpro.ui.main import MainWindow


class FakeWorker:
    generation = 2


def test_queued_old_frame_and_error_do_not_replace_new_frame(qtbot):
    profile = Profile(source=SourceIdentity('a'*64, 'bubbles:txt'), modality='Seismics',
                      amplitudes=np.arange(120, dtype=float).reshape(12, 10),
                      record_ids=np.arange(10), amplitude_unit='raw',
                      sample_axes=[Axis('two_way_time', np.arange(12)*.125, 'ms')])
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(profile)
    plot._timer.stop()
    worker = FakeWorker()
    plot._viewport_worker = worker
    plot.notice = QLabel()
    frame = render_frame(profile, geometry(profile), geometry(profile).bounds, stable_bins=True)
    plot._on_viewport_completed(2, frame)
    assert plot.frame is frame
    before = plot.image.image.copy()
    message = plot.notice.text()
    plot._on_viewport_completed(1, None)
    plot._on_viewport_failed(1, ValueError('old error'))
    assert plot.frame is frame
    np.testing.assert_array_equal(plot.image.image, before)
    assert plot.notice.text() == message
    plot._on_viewport_failed(2, ValueError('current error'))
    assert plot.frame is None and plot.image.image is None
    assert 'current error' in plot.notice.text()


def test_pending_spatial_result_cannot_replace_new_profile(qtbot):
    entered, release = Event(), Event()
    first = Profile(source=SourceIdentity('a'*64, 'bubbles:txt'), modality='Seismics',
                    amplitudes=np.arange(120, dtype=float).reshape(12, 10),
                    record_ids=np.arange(10), amplitude_unit='raw',
                    sample_axes=[Axis('two_way_time', np.arange(12)*.125, 'ms')])
    second = Profile(source=SourceIdentity('b'*64, 'bubbles:txt'), modality='Seismics',
                     amplitudes=np.full((12, 10), 7.), record_ids=np.arange(10),
                     amplitude_unit='raw', sample_axes=first.sample_axes)

    def slow_render(profile, geometry, viewport, **kwargs):
        entered.set()
        assert release.wait(5)
        return render_frame(profile, geometry, viewport, **kwargs)

    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(first)
    worker = ViewportWorker(render=slow_render)
    worker.completed.connect(plot._on_viewport_completed)
    worker.failed.connect(plot._on_viewport_failed)
    plot._viewport_worker = worker
    try:
        plot.processing = Stack().add('Running mean X', (3,))
        plot._render()
        assert entered.wait(5)
        events = []
        QTimer.singleShot(0, lambda: events.append('responsive'))
        qtbot.waitUntil(lambda: bool(events), timeout=1000)
        plot.set_profile(second)
        release.set()
        qtbot.wait(150)
        assert plot.profile is second
        np.testing.assert_array_equal(plot.frame.data, np.full((12, 10), 7.))
    finally:
        release.set()
        assert worker.close(5)


def test_close_waits_for_active_viewport_worker(qtbot):
    entered, release = Event(), Event()
    def slow_render(profile, geometry, viewport, **kwargs):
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
        assert window.isVisible() and worker.running
        release.set()
        qtbot.waitUntil(lambda: not window.isVisible(), timeout=5000)
        assert not worker.running
    finally:
        release.set()
        worker.close(5)


def test_spatial_viewport_result_matches_synchronous_render(qtbot):
    profile = Profile(source=SourceIdentity('c'*64, 'bubbles:txt'), modality='Seismics',
                      amplitudes=np.arange(2400, dtype=float).reshape(24, 100),
                      record_ids=np.arange(100), amplitude_unit='raw',
                      sample_axes=[Axis('two_way_time', np.arange(24)*.125, 'ms')])
    stack = Stack().add('Running mean X', (5,))
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.show()
    plot.set_profile(profile)
    plot.processing = stack
    plot._timer.stop()
    try:
        plot._render()
        assert plot._viewport_pending
        qtbot.waitUntil(lambda: not plot._viewport_pending, timeout=5000)
        expected = render_frame(profile, plot.display_geometry, plot.getViewBox().viewRange(),
                                processing=stack, stable_bins=True)
        np.testing.assert_allclose(plot.frame.data, expected.data, equal_nan=True)
        assert plot.frame.rect == expected.rect
    finally:
        assert plot.shutdown_viewport_worker(5)
