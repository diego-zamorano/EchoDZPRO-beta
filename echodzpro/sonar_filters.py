"""Display-domain smoothing of recorded sonar counts, per native ping.

These operations do not decode or calibrate the instrument intensity and do
not estimate acoustic frequencies. Missing spans are kept separate.
"""
import numpy as np
from scipy.ndimage import uniform_filter1d, median_filter

MEAN = "Sonar Mean samples"
MEDIAN = "Sonar Median samples"
PARAMS = {MEAN: ("Window (samples)",), MEDIAN: ("Window (samples)",)}
NAMES = {MEAN: "Mean Time (samples)", MEDIAN: "Median Time (samples)"}


def validate(op, values, ns):
    if op not in PARAMS or len(values) != 1:
        raise ValueError("Invalid sonar smoothing parameters.")
    width = values[0]
    if not np.isfinite(width) or width != int(width) or not 1 <= width <= min(ns, 101) or int(width) % 2 != 1:
        raise ValueError("Choose an odd window from 1 to 101 native samples, no longer than the ping.")


def apply(op, values, array, *, check=None):
    validate(op, values, array.shape[0])
    width = int(values[0])
    result = np.array(array, dtype=float, copy=True)
    for j in range(result.shape[1]):
        if check and j % 32 == 0:
            check()
        finite = np.isfinite(result[:, j])
        edges = np.flatnonzero(np.diff(np.r_[False, finite, False]))
        for start, stop in zip(edges[::2], edges[1::2]):
            segment = result[start:stop, j]
            result[start:stop, j] = (uniform_filter1d(segment, size=width, mode="nearest")
                                     if op == MEAN else median_filter(segment, size=width, mode="nearest"))
    return result
