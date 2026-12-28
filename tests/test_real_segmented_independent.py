"""Independent opt-in comparison on a real variable-delay SEG-Y acquisition."""
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest
from pyproj import Geod
from echodzpro.readers.seismic_extended import read_extended
from echodzpro.processing import Stack
from echodzpro import spatial


def test_real_segmented_mean_independent(tmp_path):
    name = os.environ.get('ECHODZPRO_VARIABLE_SEG')
    if not name:
        pytest.skip('Real variable-delay SEG-Y not configured')
    path = Path(name)
    def digest():
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    before = digest()
    p = read_extended(path, cache_directory=tmp_path)
    assert p.shape == (5700, 1067)
    c = p.coordinates
    assert (c.x_unit, c.y_unit) == ('deg', 'deg')
    # WGS84 and 50 m are test assumptions, not verified acquisition metadata.
    good = np.asarray(c.horizontal_valid) & np.isfinite(c.x) & np.isfinite(c.y)
    good &= (np.abs(c.x) <= 180) & (np.abs(c.y) <= 90)
    _, _, delta = Geod(ellps='WGS84').inv(c.x[:-1], c.y[:-1], c.x[1:], c.y[1:])
    breaks = (~good[:-1] | ~good[1:] | ~np.isfinite(delta) | (delta > 50)
              | (np.abs(np.diff(p.record_ids)) != 1))
    labels = np.zeros(p.shape[1], dtype=int)
    label = 0
    for j in range(p.shape[1]):
        if good[j]:
            if j == 0 or breaks[j-1]:
                label += 1
            labels[j] = label
    rows = np.arange(p.shape[0]); cols = np.arange(p.shape[1])
    block_width = min(256, 1500000 // p.shape[0])
    assert len(cols) > 4 * block_width
    expected = np.full((len(rows), len(cols)), np.nan)
    # 5-trace window shrinks at profile and navigation boundaries; NoData
    # samples are excluded, while a missing centre always remains NoData.
    for k, j in enumerate(cols):
        if labels[j] == 0:
            continue
        neighbors = np.arange(max(0,j-2), min(p.shape[1],j+3))
        neighbors = neighbors[labels[neighbors] == labels[j]]
        a = np.where(p.valid_mask[:,neighbors], p.amplitudes[:,neighbors], np.nan)
        count = np.isfinite(a).sum(axis=1)
        mean = np.nansum(a, axis=1) / np.maximum(count, 1)
        mean[~p.valid_mask[:,j]] = np.nan
        expected[:,k] = mean.astype(np.float32).astype(float)
    stack = Stack().add(spatial.SEG_MEAN, (5, 50, 4326))
    got = spatial.grid(stack, p, rows, cols)
    np.testing.assert_array_equal(np.isnan(got), np.isnan(expected))
    np.testing.assert_allclose(got, expected, rtol=1e-6, atol=1e-6, equal_nan=True)
    assert np.isnan(expected).any() and np.isfinite(expected).any()
    assert digest() == before
