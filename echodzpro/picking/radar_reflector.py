"""Anchor-constrained, phase-sensitive tracking for ground radar."""
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d


def guide(positions, samples, columns):
    return PchipInterpolator(positions, samples)(columns)


def _waveforms(data, centers, offsets):
    rows = centers[:, None] + offsets
    inside = (rows >= 0) & (rows < len(data))
    waveforms = data[np.clip(rows, 0, len(data) - 1)]
    valid = inside & np.isfinite(waveforms)
    # Stay within the observed wavelet. A short valid window is permitted at
    # the ends of a trace but a masked center is always excluded.
    count = valid.sum(axis=1, keepdims=True)
    waveforms = np.where(valid, waveforms, 0.)
    mean = waveforms.sum(axis=1, keepdims=True) / np.maximum(count, 1)
    waveforms = np.where(valid, waveforms - mean, 0.)
    norm = np.linalg.norm(waveforms, axis=1)
    supported = (count[:, 0] >= len(offsets) // 2 + 1) & (norm > 0)
    return waveforms / np.where(supported, norm, 1.)[:, None], supported


def track(data, valid, records, anchors, radius, contrast, smoothing, check):
    """Return sub-sample positions, with NaNs where support is missing."""
    positions, samples = np.asarray(anchors, dtype=int).T
    nt = data.shape[1]
    predicted = guide(positions, samples, np.arange(nt))
    offsets = np.arange(-min(8, radius), min(8, radius) + 1)
    templates = []
    for j, i in anchors:
        template, supported = _waveforms(np.where(valid[:, j], data[:, j], np.nan),
                                         np.array([i]), offsets)
        templates.append(template[0] if supported[0] else np.zeros(len(offsets)))
    templates = np.asarray(templates)
    if not np.any(templates):
        raise ValueError("Anchors contain no matching reflection contrast.")
    candidates = []
    rewards = []
    for j, center in enumerate(predicted):
        if check:
            check()
        segment = int(np.clip(np.searchsorted(positions, j) - 1, 0, len(anchors) - 2))
        a, b = positions[segment:segment + 2]
        weight = (j - a) / (b - a)
        template = (1 - weight) * templates[segment] + weight * templates[segment + 1]
        ii = np.arange(max(0, int(np.ceil(center - radius))),
                       min(data.shape[0], int(np.floor(center + radius)) + 1))
        if j == a or j == b:
            ii = np.array([samples[segment + int(j == b)]])
            similarity = np.ones(1)
        else:
            trace = np.where(valid[:, j], data[:, j], np.nan)
            waves, supported = _waveforms(trace, ii, offsets)
            similarity = waves @ template
            keep = supported & np.isfinite(trace[ii]) & (similarity >= max(.05, contrast))
            ii, similarity = ii[keep], similarity[keep]
        reward = similarity - .4 * ((ii - center) / radius) ** 2
        if len(ii) > 32:
            keep = np.argsort(-reward, kind="stable")[:32]
            ii, reward = ii[keep], reward[keep]
        candidates.append(ii)
        rewards.append(reward)

    result = np.full(nt, np.nan)
    columns = np.flatnonzero([len(ii) for ii in candidates])
    breaks = np.flatnonzero((np.diff(columns) != 1) | (np.diff(records[columns]) != 1)) + 1
    for run in np.split(columns, breaks):
        if not len(run):
            continue
        score = rewards[run[0]].copy()
        back = []
        for previous, current in zip(run[:-1], run[1:]):
            if check:
                check()
            shifts = candidates[current][None, :] - candidates[previous][:, None]
            transitions = score[:, None] - .12 * shifts ** 2
            best = np.argmax(transitions, axis=0)
            back.append(best)
            score = rewards[current] + transitions[best, np.arange(len(best))]
        selected = int(np.argmax(score))
        for k in range(len(run) - 1, -1, -1):
            result[run[k]] = candidates[run[k]][selected]
            if k:
                selected = back[k - 1][selected]
        # An isolated abrupt change outside the anchor-implied slope is an
        # uncertain crossing. Display a break instead of linking the events.
        jumps = np.flatnonzero(np.abs(np.diff(result[run])) >
                               np.maximum(4., 2. * np.abs(np.diff(predicted[run]))))
        for jump in jumps + 1:
            left, right = run[jump - 1:jump + 1]
            rejected = left if right in positions else right
            if rejected not in positions:
                result[rejected] = np.nan
        # Smooth each observed interval and taper the adjustment toward its
        # anchors. Preserve local support and keep the path in the search band.
        supported = run[np.isfinite(result[run])]
        for subrun in np.split(supported, np.flatnonzero(np.diff(supported) != 1) + 1):
            if len(subrun) < 5:
                continue
            if check:
                check()
            original = result[subrun].copy()
            sigma = min(max(1., smoothing / 4.), len(subrun) / 8.)
            smooth = gaussian_filter1d(original, sigma, mode="nearest")
            indices = np.flatnonzero(np.isin(subrun, positions))
            if len(indices):
                grid = np.arange(len(subrun))
                trend = np.interp(grid, indices, (original - smooth)[indices])
                distance = np.min(np.abs(grid[:, None] - indices), axis=1)
                smooth += trend * np.exp(-.5 * (distance / sigma) ** 2)
            smooth = np.clip(smooth, original - 2., original + 2.)
            smooth = np.clip(smooth, predicted[subrun] - radius, predicted[subrun] + radius)
            for j, value in zip(subrun, smooth):
                low, high = int(np.floor(value)), int(np.ceil(value))
                if (0 <= low <= high < data.shape[0] and valid[low:high + 1, j].all()
                        and np.isfinite(data[low:high + 1, j]).all()):
                    result[j] = value
    result[positions] = samples
    return result
