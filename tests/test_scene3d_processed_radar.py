from dataclasses import replace
import numpy as np
import pytest
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.processing import Stack
from echodzpro.projects import Entry
from echodzpro.scene3d.geometry import SceneError, build_scene
from echodzpro.scene3d.processed_radar import prepare_processed_gpr


def example():
    n=9; values=np.arange(81,dtype=float).reshape(9,n); values[3,4]=np.nan
    p=Profile(source=SourceIdentity('f'*64,'gpr:test'),modality='GPR',amplitudes=values,
        record_ids=np.arange(n),amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(9.)*10,'ns')],
        coordinates=NativeCoordinates(np.arange(n,dtype=float),np.zeros(n),x_unit='m',y_unit='m'))
    entry=replace(Entry.create('gpr','gpr.txt',p),processing=Stack().add('Gain',2))
    return entry,build_scene([entry],{},entry.id,max_points=64).tracks[0],values


def test_processed_gpr_matches_stack_and_preserves_original():
    entry,track,original=example()
    item=prepare_processed_gpr(entry,track,velocity_m_s=1.68e8,zero_ns=None,offset_m=0.,
                               mode='instrument_relative',max_vertices=1000)
    assert item['data_layer']=='PROCESSED' and item['processing_operations']==['1: Gain']
    assert max(item['amplitudes'])==pytest.approx(2*np.nanmax(original))
    np.testing.assert_equal(entry.profile.amplitudes,original)


def test_processed_gpr_budget_and_cancellation():
    entry,track,_=example()
    with pytest.raises(SceneError,match='working-memory'):
        prepare_processed_gpr(entry,track,velocity_m_s=1.68e8,zero_ns=None,offset_m=0.,
                              mode='instrument_relative',max_work_bytes=4096)
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        prepare_processed_gpr(entry,track,velocity_m_s=1.68e8,zero_ns=None,offset_m=0.,
                              mode='instrument_relative',check=cancel)
