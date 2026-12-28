"""Single-consumer viewport rendering with cooperative cancellation.

This component does not touch Qt widgets. Consumers must compare the emitted
generation with ``generation`` on the Qt thread before using a result: a queued
signal can be delivered after a newer request or an invalidation.
"""
from threading import Condition, Thread

from PySide6.QtCore import QObject, Signal

from echodzpro.readers.io import Cancelled, CancellationToken
from .viewer import TracePreviewCache, render_frame


class ViewportWorker(QObject):
    completed = Signal(int, object)
    failed = Signal(int, object)

    def __init__(self, parent=None, *, render=render_frame):
        super().__init__(parent)
        self._condition = Condition()
        self._render = render
        self._generation = 0
        self._pending = None
        self._active_token = None
        self._closed = False
        self._thread = Thread(target=self._run, name='EchoDZPRO-viewport', daemon=True)
        self._thread.start()

    @property
    def generation(self):
        with self._condition:
            return self._generation

    @property
    def running(self):
        return self._thread.is_alive()

    def request(self, profile, geometry, viewport, processing=None):
        # Copy mutable view ranges before the UI can change them.
        bounds = tuple(tuple(float(value) for value in axis) for axis in viewport)
        if len(bounds) != 2 or any(len(axis) != 2 for axis in bounds):
            raise ValueError('Viewport must contain two ranges of two values.')
        with self._condition:
            if self._closed:
                raise RuntimeError('Viewport worker is closed.')
            self._generation += 1
            if self._active_token is not None:
                self._active_token.cancel()
            self._pending = (self._generation, profile, geometry, bounds, processing)
            self._condition.notify()
            return self._generation

    def invalidate(self):
        with self._condition:
            self._generation += 1
            self._pending = None
            if self._active_token is not None:
                self._active_token.cancel()
            return self._generation

    def close(self, timeout=None):
        with self._condition:
            self._closed = True
            self._generation += 1
            self._pending = None
            if self._active_token is not None:
                self._active_token.cancel()
            self._condition.notify()
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def _run(self):
        # The cache never crosses threads and is retained only by this worker.
        cache = TracePreviewCache()
        while True:
            with self._condition:
                while self._pending is None and not self._closed:
                    self._condition.wait()
                if self._closed:
                    return
                generation, profile, geometry, viewport, processing = self._pending
                self._pending = None
                token = self._active_token = CancellationToken()
            try:
                frame = self._render(profile, geometry, viewport, processing=processing,
                                     preview_cache=cache, stable_bins=True, check=token.check)
                token.check()
            except Cancelled:
                continue
            except Exception as error:
                with self._condition:
                    current = not self._closed and generation == self._generation
                if current:
                    self.failed.emit(generation, error)
            else:
                with self._condition:
                    current = not self._closed and generation == self._generation
                if current:
                    self.completed.emit(generation, frame)
            finally:
                with self._condition:
                    if self._active_token is token:
                        self._active_token = None
