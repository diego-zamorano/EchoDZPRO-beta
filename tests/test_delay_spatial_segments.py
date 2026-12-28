import numpy as np
import pytest
from echodzpro.spatial import moving_segmented,MEAN,SUB


def test_segments_do_not_mix_and_keep_missing_centres():
    x=np.array([[1.,1.,100.,100.],[np.nan,2.,8.,np.nan]])
    mean=moving_segmented(x,3,np.array([1,1,2,2]),MEAN)
    np.testing.assert_equal(mean,[[1.,1.,100.,100.],[np.nan,2.,8.,np.nan]])
    subtract=moving_segmented(x,3,np.array([1,1,2,2]),SUB)
    np.testing.assert_equal(subtract,[[0.,0.,0.,0.],[np.nan,0.,0.,np.nan]])


def test_segment_zero_and_ambiguous_labels():
    x=np.array([[1.,7.,100.]])
    np.testing.assert_equal(moving_segmented(x,3,np.array([1,0,2]),MEAN),[[1,np.nan,100]])
    with pytest.raises(ValueError,match='contiguous'):
        moving_segmented(x,3,np.array([1,2,1]),MEAN)

def test_navigation_segments_breaks_gaps_and_preserves_repeated_positions():
    from types import SimpleNamespace
    from echodzpro.domain import NativeCoordinates
    from echodzpro.spatial import navigation_segments
    coords=NativeCoordinates([0,0,.001,np.nan,.002,.01],[0,0,0,np.nan,0,0],x_unit='deg',y_unit='deg')
    p=SimpleNamespace(coordinates=coords,record_ids=np.arange(6))
    np.testing.assert_array_equal(navigation_segments(p,200,'EPSG:4326'),[1,1,1,0,2,3])
    with pytest.raises(ValueError):navigation_segments(p,0,'EPSG:4326')
    p.coordinates=NativeCoordinates([0,1],[0,0],x_unit='deg',y_unit='deg',crs='EPSG:4326')
    p.record_ids=np.arange(2)
    with pytest.raises(ValueError,match='conflicts'):
        navigation_segments(p,200,'EPSG:4269')

def test_segmented_recipe_grid_and_persistence():
    from echodzpro.domain import NativeCoordinates
    from echodzpro.processing import Stack
    from echodzpro import spatial
    from test_segy_delay_model import profile
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,
              coordinates=NativeCoordinates([0,.0001,.01],[0,0,0],x_unit='deg',y_unit='deg'))
    stack=Stack().add(spatial.SEG_MEAN,(3,100,4326))
    stack.validate_profile(p)
    restored=Stack.load(stack.dump())
    assert restored==stack
    out=spatial.grid(restored,p,np.arange(10),np.arange(3))
    expected=spatial.moving_segmented(np.where(p.valid_mask,p.amplitudes,np.nan),3,np.array([1,1,2]),spatial.MEAN)
    np.testing.assert_equal(out,expected)


def test_partial_trace_difference_does_not_invent_zero_at_block_start():
    from echodzpro.domain import NativeCoordinates
    from echodzpro.processing import Stack
    from echodzpro import spatial
    from test_segy_delay_model import profile
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,
              coordinates=NativeCoordinates([0,.0001,.0002],[0,0,0],x_unit='deg',y_unit='deg'))
    stack=Stack().add(spatial.SEG_DIFF,(100,4326))
    full=stack.evaluate(p.amplitudes,p.valid_mask,fs=1000,records=p.record_ids,profile=p)
    part=stack.evaluate(p.amplitudes[:,1:],p.valid_mask[:,1:],fs=1000,
                        records=p.record_ids[1:],profile=p,offset=1,total=3)
    assert np.isnan(part[:,0]).all()
    np.testing.assert_equal(part[:,1],full[:,2])

def test_segmented_blocks_do_not_mix_across_gap_and_cancel():
    from echodzpro.domain import NativeCoordinates,Profile,SourceIdentity,Axis
    from echodzpro.processing import Stack
    from echodzpro import spatial
    from echodzpro.readers.io import Cancelled
    n=600;x=np.arange(n,dtype=float)*.00001;x[300:]+=.01
    data=np.ones((5,n));data[:,300:]=100
    p=Profile(source=SourceIdentity('a'*64,'segy:section'),modality='Seismics',amplitudes=data,
        record_ids=np.arange(n),amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(5),'ms')],
        coordinates=NativeCoordinates(x,np.zeros(n),x_unit='deg',y_unit='deg'),segy_delays_ms=[0]*n,segy_native_samples=5)
    stack=Stack().add(spatial.SEG_MEAN,(5,100,4326));stack.validate_profile(p)
    result=spatial.grid(stack,p,np.arange(5),np.arange(n))
    np.testing.assert_equal(result,data)
    def cancel():raise Cancelled('cancelled')
    with pytest.raises(Cancelled):spatial.grid(stack,p,np.arange(5),np.arange(n),check=cancel)


def test_segmented_difference_full_blocks_cut_and_persistence():
    from echodzpro.domain import NativeCoordinates,Profile,SourceIdentity,Axis
    from echodzpro.processing import Stack
    from echodzpro.projects.cut import subset
    from echodzpro import spatial
    n=600; x=np.arange(n,dtype=float)*.00001; x[300:]+=.01; x[400]=np.nan
    data=np.broadcast_to(np.arange(n,dtype=float),(5,n)).copy()
    valid=np.ones_like(data,dtype=bool); valid[2,255]=False
    records=np.arange(n);records[500:]+=1
    p=Profile(source=SourceIdentity('a'*64,'segy:section'),modality='Seismics',amplitudes=data,
        valid_mask=valid,record_ids=records,amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(5),'ms')],
        coordinates=NativeCoordinates(x,np.where(np.isfinite(x),0,np.nan),x_unit='deg',y_unit='deg'),
        segy_delays_ms=[0]*n,segy_native_samples=5)
    stack=Stack().add(spatial.SEG_DIFF,(100,4326));stack.validate_profile(p)
    assert Stack.load(stack.dump())==stack
    expected=np.ones_like(data);expected[:,[0,300,401,500]]=0;expected[:,400]=np.nan
    expected[2,255:257]=np.nan
    full=stack.evaluate(p.amplitudes,p.valid_mask,fs=1000,records=p.record_ids,profile=p)
    np.testing.assert_equal(full,expected)
    result=spatial.grid(stack,p,np.arange(5),np.arange(n))
    np.testing.assert_equal(result,expected)
    positions=np.arange(240,325)
    np.testing.assert_equal(spatial.grid(stack,p,np.arange(5),positions),expected[:,positions])
    cut=subset(p,list(map(int,p.record_ids[240:325])),stack)
    np.testing.assert_equal(cut.amplitudes,expected[:,positions])
