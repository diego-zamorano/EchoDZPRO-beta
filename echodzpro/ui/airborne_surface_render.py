"""Bounded airborne display in surface-relative two-way time."""

import math

import numpy as np

from echodzpro.airborne_surface import SurfaceReference, instrument_to_surface_time
from echodzpro.domain import Modality, Profile
from .viewer import DistanceAxis, DisplayAxis, Frame, Geometry, _indices, geometry, sample_grid


class AirborneSurfaceView:
    """Nearest-sample display with the original trace order and sample masks."""

    def __init__(self, profile: Profile, reference: SurfaceReference):
        if not isinstance(profile, Profile) or profile.modality is not Modality.AIRBORNE:
            raise ValueError("Surface time requires an airborne profile.")
        if not isinstance(reference, SurfaceReference):
            raise TypeError("Expected SurfaceReference.")
        native = geometry(profile)
        if native.y.label != "TWT (ns)":
            raise ValueError("Surface time requires a uniformly increasing instrument TWT axis in ns.")
        keys = [profile.key_at(j) for j in range(profile.shape[1])]
        try:
            relative_start = instrument_to_surface_time(
                reference, keys, np.full(len(keys), native.y.origin)
            )
        except FloatingPointError as exc:
            raise ValueError("Surface offsets exceed the display coordinate range.") from exc
        self._profile = profile
        self._native_geometry = native
        self.reference = reference
        self._instrument_axis = native.y
        self._relative_start = relative_start
        with np.errstate(over="ignore"):
            self._starts = relative_start / native.y.step
        known = np.isfinite(relative_start)
        self.has_picks = bool(known.any())
        if self.has_picks:
            starts = self._starts[known]
            # The grid is anchored at zero. Limit index magnitude so half-cell
            # edges stay representable and viewport index products fit int64.
            if not np.all(np.abs(starts) < 2**47):
                raise ValueError("Surface offsets exceed the display coordinate range.")
            first = math.floor(starts.min())
            last = math.ceil(starts.max()) + native.y.count - 1
        else:
            first, last = 0, native.y.count - 1
        self._first = first
        relative = DisplayAxis(last - first + 1, first * native.y.step,
                               native.y.step, "Surface-relative TWT (ns)")
        low, high = relative.bounds
        if not (low < high and math.isfinite(high - low)):
            raise ValueError("Surface offsets exceed the display coordinate range.")
        self.geometry = Geometry(native.x, relative, False)

    def relative_time(self, trace, instrument_ns):
        return (instrument_ns - self._instrument_axis.origin) + self._relative_start[trace]

    def _native_samples(self, offsets, traces):
        positions = offsets - self._starts[traces]
        in_trace = (positions >= -.5) & (positions < self._profile.shape[0] - .5)
        # Half-sample ties resolve to the larger native index.
        samples = np.floor(np.where(in_trace, positions, 0) + .5).astype(np.intp)
        samples = np.minimum(samples, self._profile.shape[0] - 1)
        return samples, in_trace & self._profile.valid_mask[samples, traces]

    def render(self, viewport=None, *, max_samples=1024, max_traces=2048,
               processing=None, preview_cache=None, horizontal_axis=None):
        """Return a regular image, cropped and reduced to the viewport budget."""
        if not all(type(n) is int and 1 <= n <= 4096 for n in (max_samples, max_traces)):
            raise ValueError("Invalid render pixel budget.")
        g = self.geometry
        axis = g.x if horizontal_axis is None else horizontal_axis
        x, y = (axis.bounds, g.y.bounds) if viewport is None else viewport
        tw, sw = axis.window(x), g.y.window(y)
        if tw is None or sw is None:
            return None
        rows = _indices(*sw, max_samples)
        if isinstance(axis, DistanceAxis):
            display_traces, (x0, x1), blank = axis.raster(x, tw, max_traces)
            traces, inverse = np.unique(display_traces, return_inverse=True)
        else:
            display_traces = traces = _indices(*tw, max_traces)
            x0, x1 = axis.edges(*tw)
        data = np.empty((len(rows), len(traces)), dtype=float)
        offsets = rows + self._first
        active = processing is not None and any(layer.visible for layer in processing.layers)
        native_count = self._profile.shape[0]
        # Bound both the full native traces used by filtering and the mapped pixels.
        batch_width = max(1, min(48, 1_000_000 // max(native_count, len(rows))))
        native_rows = np.arange(native_count) if active else None
        for start in range(0, len(traces), batch_width):
            columns = traces[start:start + batch_width]
            samples, valid = self._native_samples(offsets[:, None], columns[None, :])
            if active:
                filtered = sample_grid(self._profile, self._native_geometry, native_rows, columns,
                                       processing, preview_cache=preview_cache)
                values = filtered[samples, np.arange(len(columns))]
            else:
                values = self._profile.amplitudes[samples, columns]
            data[:, start:start + len(columns)] = np.where(valid, values, np.nan)
        if isinstance(axis, DistanceAxis):
            data = data[:, inverse]
            data[:, blank] = np.nan
            display_traces = np.where(blank, -1, display_traces)
        y0, y1 = g.y.edges(*sw)
        return Frame(data, (x0, y0, x1 - x0, y1 - y0), rows, display_traces,
                     len(rows) < sw[1] - sw[0] or len(traces) < tw[1] - tw[0])

    @staticmethod
    def _frame_position(x, y, frame):
        x0, y0, width, height = frame.rect
        if not (x0 <= x < x0 + width and y0 <= y < y0 + height):
            return None
        cols, rows = len(frame.trace_indices), len(frame.sample_indices)
        col = min(cols - 1, math.floor((x - x0) / width * cols))
        row = min(rows - 1, math.floor((y - y0) / height * rows))
        trace = int(frame.trace_indices[col])
        return None if trace < 0 else (trace, int(frame.sample_indices[row]))

    def trace_at(self, x, y, frame):
        """Return the represented trace even when this pixel has no sample."""
        pixel = self._frame_position(x, y, frame)
        return None if pixel is None else pixel[0]

    def native_value(self, x, y, frame=None):
        """Return trace position, native sample, raw value and absent bottom.

        Supply the painted frame to inspect its representative pixel exactly,
        including when the viewport is reduced.
        """
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        g = self.geometry
        if frame is None:
            if not all(lo <= value < hi for value, (lo, hi) in zip((x, y), g.bounds)):
                return None
            trace = min(g.x.count - 1, math.floor((x - g.x.bounds[0]) / g.x.step))
            offset = y / g.y.step
        else:
            pixel = self._frame_position(x, y, frame)
            if pixel is None:
                return None
            trace, row = pixel
            offset = row + self._first
        sample, valid = self._native_samples(offset, trace)
        if not valid:
            return None
        return trace, int(sample), self._profile.amplitudes[sample, trace].item(), None
