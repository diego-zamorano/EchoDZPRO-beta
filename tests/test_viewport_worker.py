from threading import Event, get_ident

import numpy as np
import pytest

from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.processing import Stack
from echodzpro.ui.viewer import geometry, render_frame
from echodzpro.ui.viewport_worker import ViewportWorker


@pytest.mark.parametrize('filtered', [False, True])
def test_viewport_worker_matches_synchronous_frame(qtbot, filtered):
    profile = Profile(source=SourceIdentity('a'*64, 'bubbles:txt'), modality='Seismics',
                      amplitudes=np.arange(120, dtype=float).reshape(12, 10),
                      record_ids=np.arange(10), amplitude_unit='raw',
                      sample_axes=[Axis('two_way_time', np.arange(12)*.125, 'ms')])
    display = geometry(profile)
    stack = Stack().add('Butterworth Band-pass', (100, 1200, 4)) if filtered else None
    original = profile.amplitudes.copy()
    expected = render_frame(profile, display, display.bounds, processing=stack, stable_bins=True)
    worker = ViewportWorker()
    received = []
    worker.completed.connect(lambda generation, frame: received.append((generation, frame)))
    try:
        generation = worker.request(profile, display, display.bounds, processing=stack)
        qtbot.waitUntil(lambda: bool(received), timeout=5000)
        assert received[0][0] == generation
        actual = received[0][1]
        np.testing.assert_array_equal(actual.data, expected.data)
        np.testing.assert_array_equal(profile.amplitudes, original)
        assert actual.rect == expected.rect
    finally:
        assert worker.close(5)


def test_new_request_cancels_active_and_coalesces_pending(qtbot):
    entered, release = Event(), Event()
    calls, received = [], []
    gui_thread = get_ident()

    def render(profile, geometry, viewport, **kwargs):
        calls.append((profile, viewport, get_ident()))
        if profile == 'first':
            entered.set()
            assert release.wait(5)
        kwargs['check']()
        return profile

    worker = ViewportWorker(render=render)
    worker.completed.connect(lambda generation, frame: received.append((generation, frame)))
    try:
        worker.request('first', None, [[0, 1], [0, 1]])
        assert entered.wait(5)
        worker.request('middle', None, [[0, 1], [0, 1]])
        bounds = [[2, 3], [4, 5]]
        latest = worker.request('latest', None, bounds)
        bounds[0][0] = 99
        release.set()
        qtbot.waitUntil(lambda: bool(received), timeout=5000)
        assert received == [(latest, 'latest')]
        assert [call[0] for call in calls] == ['first', 'latest']
        assert calls[-1][1] == ((2., 3.), (4., 5.))
        assert all(call[2] != gui_thread for call in calls)
    finally:
        release.set()
        assert worker.close(5)


def test_invalidate_failure_and_close(qtbot):
    entered, release = Event(), Event()
    completed, errors = [], []

    def render(profile, geometry, viewport, **kwargs):
        if profile == 'wait':
            entered.set()
            assert release.wait(5)
            kwargs['check']()
        raise ValueError('render failed')

    worker = ViewportWorker(render=render)
    worker.completed.connect(lambda *args: completed.append(args))
    worker.failed.connect(lambda *args: errors.append(args))
    try:
        worker.request('wait', None, ((0, 1), (0, 1)))
        assert entered.wait(5)
        worker.invalidate()
        release.set()
        generation = worker.request('error', None, ((0, 1), (0, 1)))
        qtbot.waitUntil(lambda: bool(errors), timeout=5000)
        assert errors[0][0] == generation and isinstance(errors[0][1], ValueError)
        assert not completed
    finally:
        release.set()
        assert worker.close(5)
    assert not worker.running
    with pytest.raises(RuntimeError):
        worker.request('closed', None, ((0, 1), (0, 1)))


def test_close_reports_unfinished_work_and_can_be_retried(qtbot):
    entered, release = Event(), Event()
    received = []

    def render(profile, geometry, viewport, **kwargs):
        entered.set()
        assert release.wait(5)
        kwargs['check']()
        return 'stale'

    worker = ViewportWorker(render=render)
    worker.completed.connect(lambda *args: received.append(args))
    try:
        worker.request(None, None, ((0, 1), (0, 1)))
        assert entered.wait(5)
        assert not worker.close(0)
        assert worker.running
        release.set()
        assert worker.close(5)
        qtbot.wait(20)
        assert not received
    finally:
        release.set()
        worker.close(5)
