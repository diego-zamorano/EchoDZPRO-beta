import struct
import pytest
from echodzpro.readers.segy_delay_preflight import inspect_delay_geometry
from echodzpro.readers.io import CancellationToken, Cancelled, UnsupportedFormat, BudgetExceeded


def fixture(path, delays=(-2,0,3),dt=50):
    b=bytearray(3600);struct.pack_into('>HHH',b,3216,dt,0,4);struct.pack_into('>H',b,3224,3)
    for delay in delays:
        h=bytearray(240);struct.pack_into('>h',h,108,delay);struct.pack_into('>HH',h,114,4,dt)
        b.extend(h);b.extend(bytes(8))
    path.write_bytes(b);return path


def test_geometry_preserves_source_and_offsets(tmp_path):
    p=fixture(tmp_path/'a.seg');before=p.read_bytes(); g=inspect_delay_geometry(p)
    assert (g.samples,g.interval_us,g.delays_ms)==(4,50,(-2,0,3))
    assert (g.first_us,g.last_us,g.grid_samples)==(-2000,3150,104)
    assert g.aligned and p.read_bytes()==before


def test_single_positive_delay_uses_native_time_axis(tmp_path):
    import numpy as np
    from echodzpro.readers.seismic_extended import read_extended
    path=fixture(tmp_path/'one.seg',delays=(3,))
    before=path.read_bytes()
    profile=read_extended(path)
    assert profile.segy_delays_ms is None
    np.testing.assert_allclose(profile.sample_axes[0].values,[3,3.05,3.10,3.15])
    assert profile.valid_mask.all() and path.read_bytes()==before


def test_unaligned_and_budgets(tmp_path):
    p=fixture(tmp_path/'a.seg',delays=(0,1),dt=300)
    assert not inspect_delay_geometry(p).aligned
    with pytest.raises(BudgetExceeded):inspect_delay_geometry(p,max_traces=1)
    p=fixture(tmp_path/'b.seg')
    with pytest.raises(BudgetExceeded):inspect_delay_geometry(p,max_grid_cells=10)


def test_truncated_and_cancelled(tmp_path):
    p=fixture(tmp_path/'a.seg');p.write_bytes(p.read_bytes()[:-1])
    with pytest.raises(UnsupportedFormat):inspect_delay_geometry(p)
    p=fixture(p);t=CancellationToken();t.cancel()
    with pytest.raises(Cancelled):inspect_delay_geometry(p,token=t)


def test_variable_delay_import_and_project_reopen(tmp_path):
    import numpy as np
    from echodzpro.readers.rsd_project import import_many, reopen_rsd
    from echodzpro.projects import save_project
    p=fixture(tmp_path/'line.seg',delays=(0,1,3));before=p.read_bytes()
    project=import_many([p],mixed=True).project
    original=project.entries[0].profile
    assert original.shape==(64,3)
    assert original.segy_delays_ms==(0,1,3) and original.segy_native_samples==4
    for j,start in enumerate((0,20,60)):
        assert original.valid_mask[:,j].sum()==4
        assert original.valid_mask[start:start+4,j].all()
    saved=save_project(project,tmp_path/'result.echo')
    restored=reopen_rsd(saved,mixed=True).project.entries[0].profile
    assert restored.segy_delays_ms==original.segy_delays_ms
    np.testing.assert_array_equal(restored.valid_mask,original.valid_mask)
    np.testing.assert_array_equal(restored.amplitudes,original.amplitudes)
    assert p.read_bytes()==before


def test_constant_negative_delay_is_importable_and_reopens(tmp_path):
    from echodzpro.readers.rsd_project import import_many, reopen_rsd
    from echodzpro.projects import save_project
    p=fixture(tmp_path/'negative.seg',delays=(-2,-2,-2))
    original=import_many([p],mixed=True).project
    profile=original.entries[0].profile
    assert profile.segy_delays_ms==(-2,-2,-2)
    assert profile.segy_native_samples==4 and profile.sample_axes[0].values[0]==-2
    assert profile.valid_mask.all()
    path=save_project(original,tmp_path/'negative.echo')
    restored=reopen_rsd(path,mixed=True).project.entries[0].profile
    assert restored.segy_delays_ms==profile.segy_delays_ms
