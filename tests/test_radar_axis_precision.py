"""GPR time grids: floating representation versus real sampling irregularity."""
import numpy as np
import pytest

from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.picking.unified import RadarDetection, radar_smart


def profile(times):
    return Profile(source=SourceIdentity('a'*64, 'gpr:txt'), modality='GPR',
                   amplitudes=np.ones((len(times),3)), record_ids=np.arange(3),
                   amplitude_unit='raw',
                   sample_axes=[Axis('two_way_time', times, 'ns')])


@pytest.mark.parametrize('origin,step', [(0., .1), (1000., .1), (1000., .125),
                                        (0., 12.5), (0., .3), (0., .00001)])
def test_decimal_uniform_grids_are_accepted(origin, step):
    times = origin + np.arange(8192, dtype=float)*step
    assert RadarDetection().radius_ns(profile(times)) == pytest.approx(8*step)


def test_real_small_interval_jump_is_rejected():
    times = np.arange(100, dtype=float)
    times[50:] += 9e-6
    with pytest.raises(ValueError, match='uniform'):
        RadarDetection().radius_ns(profile(times))
    with pytest.raises(ValueError, match='uniform'):
        radar_smart(profile(times), [(0, 20), (2, 20)])


def test_non_increasing_timestamps_are_rejected():
    times = 1e12 + np.arange(100, dtype=float)*.01
    times[50] = times[49]
    with pytest.raises(ValueError, match='uniform|strictly monotonic'):
        RadarDetection().radius_ns(profile(times))


def test_subsample_pick_uses_actual_axis_coordinates(monkeypatch):
    from echodzpro.picking import radar_reflector
    times = 1000. + np.arange(100, dtype=float)*.1
    p = profile(times)
    monkeypatch.setattr(radar_reflector, 'track', lambda *args: np.array([20., 50.5, 80.]))
    result = radar_smart(p, [(0, 20), (2, 80)])
    expected = times[50] + .5*(times[51]-times[50])
    assert result[1][1].value == expected
