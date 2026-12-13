"""Read-only RSD inspection at the nearest clock and native acoustic range."""
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel
from .sidevu import RAW3, display_counts


def clock(profile):
    return next((a.values for a in profile.trace_axes
                 if str(a.kind) == "acquisition_time" and a.unit == "ms"), None)


def index_clock(profile):
    times = clock(profile)
    if times is None:
        return np.empty(0), np.empty(0, dtype=int)
    ids = np.flatnonzero(np.isfinite(times) & (times >= 0))
    ordered = ids[np.argsort(times[ids])]
    return times[ordered], ordered


def reading(profile, index, time, distance):
    times, ids = index
    if not len(times):
        return "Missing clock"
    k = int(np.searchsorted(times, time))
    candidates = range(max(0, k-1), min(len(times), k+1))
    k = min(candidates, key=lambda n: abs(float(times[n])-time))
    delta = float(times[k])-time
    if any(abs(float(times[n])-time) == abs(delta)
           for n in (k-1, k+1) if 0 <= n < len(times)):
        return "Ambiguous clock"
    prefix = f"Nearest {delta:+g} ms" if delta else "Exact"
    if delta and (time < times[0] or time > times[-1]):
        return "Outside clock coverage"
    j = int(ids[k])
    ping = profile.ping_depth
    pos = ping.sample_position(j, distance) if ping is not None else None
    if pos is None:
        return prefix + " | Outside range"
    i = int(np.floor(pos + .5))
    if not profile.valid_mask[i, j]:
        return prefix + " | NoData"
    actual = ping.start[j] + i*(ping.end[j]-ping.start[j])/(ping.counts[j]-1)
    value = display_counts(profile, np.asarray(i), j).item()
    unit = "provisional legacy word" if profile.amplitude_unit == RAW3 else profile.amplitude_unit
    return f"{prefix} | Ping {j+1} | {actual:.3f} m | {value} {unit}"


class ChannelComparison(QLabel):
    def __init__(self, window):
        super().__init__(window, Qt.WindowType.Tool)
        self.setWindowTitle("Compare RSD channels | Original samples")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setMargin(12)
        self.reset()

    def reset(self):
        self.channels = None
        self.setText("Move the cursor over an RSD profile.")
        self.adjustSize()

    def closeEvent(self, event):
        self.reset()
        super().closeEvent(event)

    def inspect_sample(self, profile, j, i):
        if not self.isVisible():
            return
        if profile is None:
            self.setText("No sample under cursor.")
            return
        times = clock(profile)
        ping = profile.ping_depth
        if times is None or not np.isfinite(times[j]) or times[j] < 0 or ping is None or not np.isfinite(ping.start[j]):
            self.setText("Clock or acoustic range unavailable.")
            return
        if self.channels is None:
            session = self.parent().session
            self.channels = [(session.compact_label(e, within_recording=True), e.profile, index_clock(e.profile))
                             for e in session.entries if e.profile.source.sha256 == profile.source.sha256]
        distance = ping.start[j] + i*(ping.end[j]-ping.start[j])/(ping.counts[j]-1)
        lines = [f"Clock {float(times[j]):.0f} ms | Target range {distance:.3f} m",
                 "Equal acoustic range does not imply the same location."]
        for name, channel, index in self.channels:
            lines.append(name + " | " + reading(channel, index, float(times[j]), distance))
        self.setText("\n".join(lines))
        self.adjustSize()
