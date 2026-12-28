import numpy as np
import pytest
import os
from pathlib import Path

from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.processing import Stack, Operation
from echodzpro.similar_traces import select_similar


def test_multiple_examples_signed_correlation_manual_and_nodata():
    data=np.array([[0,0,0,0,3,np.nan],[1,2,-1,0,3,1],[0,0,0,1,3,0],[-1,-2,1,0,3,-1]],dtype=np.float32)
    valid=np.isfinite(data);data[~valid]=0
    p=Profile(source=SourceIdentity('a'*64,'bubbles:txt'),modality='Seismics',amplitudes=data,
              record_ids=[10,11,12,13,14,15],amplitude_unit='counts',valid_mask=valid,
              sample_axes=[Axis('two_way_time',np.arange(4.),'ms')])
    before=p.amplitudes.copy()
    assert select_similar(p,None,(0,),.8).records==(10,11)
    assert select_similar(p,None,(0,3),.8).records==(10,11,13)
    assert select_similar(p,None,(4,5),.8).records==(14,15)
    assert select_similar(p,None,(0,3),.8,auto=False).records==(10,13)
    # An inverted waveform does not meet signed correlation.
    assert 12 not in select_similar(p,None,(0,),.8).records
    np.testing.assert_array_equal(p.amplitudes,before)


def test_similarity_uses_selected_processing_and_cancellation():
    data=np.array([[0,0,0,0],[1,1,1,1],[0,0,0,0],[-1,-1,-1,-1]],dtype=np.float32)
    p=Profile(source=SourceIdentity('b'*64,'bubbles:txt'),modality='Seismics',amplitudes=data,
              record_ids=[1,2,3,4],amplitude_unit='counts',sample_axes=[Axis('two_way_time',np.arange(4.),'ms')])
    stack=Stack().add(Operation.GAIN,2.)
    assert select_similar(p,stack,(0,),1.).records==(1,2,3,4)
    class VisibleStack:
        full_trace=True
        radar_grid=False
        spatial_grid=False
        def distance(self,profile):return None
        def evaluate(self,data,valid,*,records,**kwargs):
            out=np.array(data,dtype=float,copy=True)
            out[:,np.asarray(records)==2]*=-1
            return out
    assert select_similar(p,VisibleStack(),(0,),.8).records==(1,3,4)
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):select_similar(p,stack,(0,),.8,check=cancel)


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real Todos los Santos data not configured')
def test_real_filtered_full_trace_matches_independent_pearson(tmp_path):
    import hashlib
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    path=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])/'bp_trz_2024-01-19_10-37-00.txt'
    with path.open('rb') as f:before=hashlib.file_digest(f,'sha256').hexdigest()
    p=read_bubbles_txt(path,cache_directory=tmp_path).profile
    stack=Stack().add(Operation.FFT_BP,(100.,700.,10.))
    examples=(5,20);threshold=.8
    actual=select_similar(p,stack,examples,threshold)
    processed=stack.evaluate(p.amplitudes,p.valid_mask,fs=8000.,records=p.record_ids,profile=p)
    expected=[]
    for i in range(p.shape[1]):
        trace=processed[:,i]
        score=max((np.corrcoef(trace,processed[:,j])[0,1] for j in examples),default=np.nan) if np.isfinite(trace).all() else np.nan
        if i in examples or (np.isfinite(score) and score>=threshold-1e-12):expected.append(int(p.record_ids[i]))
    assert actual.records==tuple(expected)
    assert 240 not in actual.records
    with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==before
