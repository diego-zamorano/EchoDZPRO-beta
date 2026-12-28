import numpy as np
import pytest
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.seismic_texture_experimental import prepare_seismic_texture

LUT = np.array([[0, 0, 255], [255, 255, 255], [255, 0, 0]], dtype=np.uint8)


def test_texture_keeps_missing_samples_and_gps_gaps_without_mutation():
    data = np.arange(48, dtype=float).reshape(6, 8) - 24
    data[2, 1] = np.nan
    original = data.copy()
    mask = np.ones_like(data, dtype=bool)
    mask[3, 4] = False
    gps = np.array([1, 1, 1, 0, 1, 1, 1, 1], dtype=bool)
    result = prepare_seismic_texture(data, mask, gps, [(0, 3), (4, 8)], LUT, max_pixels=48)
    assert result.rgba[2, 1, 3] == 0
    assert result.rgba[3, 4, 3] == 0
    assert not result.rgba[:, 3, 3].any()
    assert not result.connected[2:4].any()
    assert result.connected[4:].all()
    np.testing.assert_equal(data, original)
    assert not result.rgba.flags.writeable


def test_downsampling_does_not_hide_a_missing_sample_or_bridge_gap():
    data = np.ones((8, 8), dtype=float)
    mask = np.ones_like(data, dtype=bool)
    mask[1, 1] = False
    gps = np.ones(8, dtype=bool)
    gps[3] = False
    result = prepare_seismic_texture(data, mask, gps, [(0, 3), (4, 8)], LUT, max_pixels=16)
    assert result.rgba[0, 0, 3] == 0
    assert not result.connected[1]
    assert not result.rgba[:, 1, 3].any()


def test_budget_and_cooperative_cancellation():
    data = np.ones((8, 8))
    mask = np.ones((8, 8), dtype=bool)
    gps = np.ones(8, dtype=bool)
    with pytest.raises(SceneError):
        prepare_seismic_texture(data, mask, gps, [(0, 8)], LUT, max_inspected_samples=63)
    def cancel():
        raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError, match='cancelled'):
        prepare_seismic_texture(data, mask, gps, [(0, 8)], LUT, check=cancel)
