from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.domain import Modality
from echodzpro.processing import Stack, Operation
from echodzpro.segy_export import export_segy
from echodzpro.layer_export import export_layer
from echodzpro.filters1d import apply
from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.readers.seismic_extended import import_extended,read_extended
from echodzpro.layer_export import export_original_variable_segy
from test_segy_delay_preflight import fixture


def test_variable_delay_export_rejected_before_file_creation(tmp_path):
    p=SimpleNamespace(segy_delays_ms=(0,1))
    with pytest.raises(ValueError,match='per-trace timing'):
        export_segy(p,tmp_path/'out.sgy')
    assert not list(tmp_path.iterdir())


def test_variable_delay_unsupported_gain_rejected():
    p=SimpleNamespace(segy_delays_ms=(0,1),modality=Modality.SEISMICS)
    with pytest.raises(ValueError,match='not been validated'):
        Stack().add('Energy decay',(6,20)).validate_profile(p)


def test_1d_filter_handles_disjoint_valid_regions():
    data=np.full((12,1),np.nan)
    data[2:7,0]=[1,2,3,4,5]
    result=apply('Remove DC',(),1000,data)
    assert np.isnan(result[:2]).all() and np.isnan(result[7:]).all()
    np.testing.assert_allclose(result[2:7,0],[-2,-1,0,1,2])


def test_original_copy_roundtrip_protects_source(tmp_path):
    source=fixture(tmp_path/'input.seg')
    entry=import_extended(source).project.entries[0]
    before=source.read_bytes()
    target=export_original_variable_segy(entry,tmp_path/'copy.seg')
    assert target.read_bytes()==before==source.read_bytes()
    restored=read_extended(target)
    assert restored.segy_delays_ms==entry.profile.segy_delays_ms
    np.testing.assert_array_equal(restored.valid_mask,entry.profile.valid_mask)
    with pytest.raises(FileExistsError):export_original_variable_segy(entry,target)
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):export_original_variable_segy(entry,tmp_path/'cancel.seg',token=token)
    assert not (tmp_path/'cancel.seg').exists()
    source.write_bytes(before[:-1]+b'X')
    with pytest.raises(ValueError,match='changed'):
        export_original_variable_segy(entry,tmp_path/'changed.seg')
