"""Opt-in variable-delay SEG-Y processing check; not geological validation."""
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest
from pyproj import Geod

from echodzpro import spatial
from echodzpro.picking.unified import SeismicDetection
from echodzpro.processing import Stack
from echodzpro.readers.seismic_extended import read_extended
from echodzpro.ui.qt_picking import SmartPreviewWorker
from echodzpro.ui.qt_viewer import ProfilePlot
from echodzpro.ui.viewer import sample_grid


def test_real_variable_delay_spatial_smart(qtbot, tmp_path):
    name = os.environ.get('ECHODZPRO_VARIABLE_SEG')
    if not name:
        pytest.skip('Real variable-delay SEG-Y not configured')
    path = Path(name)

    def digest():
        with path.open('rb') as source:
            return hashlib.file_digest(source, 'sha256').digest()

    before = digest()
    p = read_extended(path, cache_directory=tmp_path)
    assert p.shape == (5700, 1067)
    assert min(p.segy_delays_ms) < max(p.segy_delays_ms)
    c = p.coordinates
    assert (c.x_unit, c.y_unit) == ('deg', 'deg')

    # WGS84 and 50 m are test assumptions, not verified source metadata.
    stack = Stack().add(spatial.SEG_MEAN, (5, 50, 4326)).add('Gain', 2)
    stack.validate_profile(p)
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(p, processing=stack)
    cols = np.arange(50, 71)
    rows = np.arange(p.shape[0])
    actual = sample_grid(p, plot.display_geometry, rows, cols, stack)
    expected = np.full_like(actual, np.nan)
    geod = Geod(ellps='WGS84')
    valid = (np.asarray(c.horizontal_valid) & np.isfinite(c.x) & np.isfinite(c.y)
             & (np.abs(c.x) <= 180) & (np.abs(c.y) <= 90))
    for k, j in enumerate(cols):
        neighbours = []
        for n in range(j - 2, j + 3):
            lo, hi = min(j, n), max(j, n)
            if not valid[lo:hi + 1].all():
                continue
            distances = [geod.inv(float(c.x[t]), float(c.y[t]),
                                  float(c.x[t + 1]), float(c.y[t + 1]))[2]
                         for t in range(lo, hi)]
            if any(not np.isfinite(d) or d > 50 for d in distances):
                continue
            neighbours.append(n)
        assert neighbours
        values = np.where(p.valid_mask[:, neighbours], p.amplitudes[:, neighbours], np.nan)
        count = np.isfinite(values).sum(axis=1)
        mean = np.nansum(values, axis=1) / np.maximum(count, 1)
        mean[~p.valid_mask[:, j]] = np.nan
        expected[:, k] = mean.astype(np.float32).astype(float) * 2
    np.testing.assert_array_equal(np.isnan(actual), np.isnan(expected))
    np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-6, equal_nan=True)
    assert np.isnan(actual).any() and np.isfinite(actual).any()

    common = np.flatnonzero(np.all(np.isfinite(expected[:, [0, -1]]), axis=1))
    assert common.size
    i = int(common[len(common) // 2])
    anchors = [(int(cols[0]), i), (int(cols[-1]), i)]
    config = SeismicDetection(polarity='Absolute')
    worker = SmartPreviewWorker(plot, anchors, None, config, None, None)
    worker.run()
    assert worker.error is None
    assert worker.result is not None and len(worker.result) == len(cols)
    picks = dict(worker.result)
    for j, sample in anchors:
        assert picks[p.key_at(j)].value == p.sample_axes[0].values[sample]

    cancelled = SmartPreviewWorker(plot, anchors, None, config, None, None)
    cancelled.token.cancel()
    cancelled.run()
    assert cancelled.result is None and cancelled.error is None
    assert digest() == before
    worker.deleteLater()
    cancelled.deleteLater()
