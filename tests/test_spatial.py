import json
import numpy as np
import pytest
from echodzpro import spatial as s
from echodzpro.processing import Stack
from echodzpro.ui.viewer import geometry, sample_grid
from echodzpro.projects.cut import subset
from test_viewer import profile


@pytest.mark.parametrize('op',list(s.PARAMS))
def test_blocks(op):
    p=profile(shape=(24,600))
    param=s.defaults(op,4000,24)
    stack=Stack().add(op,param).add(s.MEAN,(4,)).add(s.DIFF,())
    stack.validate_profile(p)
    assert stack==Stack.load(json.loads(json.dumps(stack.dump())))
    expected=stack.evaluate(p.amplitudes,p.valid_mask,fs=4000)
    si=np.arange(0,24,3)
    ti=np.array([0,3,247,255,256,257,514,599])
    actual=sample_grid(p,geometry(p),si,ti,processing=stack)
    np.testing.assert_allclose(actual,expected[np.ix_(si,ti)],atol=1e-5)
    q=subset(p,list(map(int,p.record_ids[242:260])),stack)
    np.testing.assert_allclose(q.amplitudes,expected[:,242:260],atol=1e-5)


def test_2d_statistics_and_gaps():
    x=np.array([[1.,2.,10.,20.,np.nan,80.]])
    np.testing.assert_allclose(s.moving(x,4,1,s.MED),[[1.5,2.,6.,10.,np.nan,50.]])
    np.testing.assert_allclose(s.moving(x,4,1,s.AVG),[[1.5,13/3,33/4,32/3,np.nan,50.]])
    np.testing.assert_allclose(s.moving(x,4,1,s.ERODE),[[1,1,1,2,np.nan,20.]])
    np.testing.assert_allclose(s.moving(x,4,1,s.DILATE),[[2,10,20,20,np.nan,80.]])


def test_dropout_opt_in_original_only():
    x=np.tile(np.arange(1.,11.)[:,None],(1,3))
    x[2:7,1]=0
    x[8,1]=np.nan
    masked=s.apply(s.MASK,(4,),1000,x)
    repaired=s.apply(s.REPAIR,(4,.9),1000,x)
    assert np.isnan(masked[2:7,1]).all()
    np.testing.assert_equal(repaired[2:7,1],x[2:7,0])
    assert np.isnan(repaired[8,1])
    assert not x[2:7,1].any()
    with pytest.raises(ValueError):
        Stack().add("Gain",2).add(s.REPAIR,(1,.9)).validate_profile(profile())


@pytest.mark.parametrize("disk", [False, True])
def test_global_background_after_local_filter(tmp_path,disk):
    p=profile(shape=(21,600))
    if disk:
        from echodzpro.domain import Profile
        from echodzpro.domain.arrays import grid_snapshots
        raw, valid = grid_snapshots(np.asfortranarray(p.amplitudes),p.valid_mask,tmp_path,8192)
        p = Profile(source=p.source, modality=p.modality, amplitudes=raw, valid_mask=valid,
                    record_ids=p.record_ids, amplitude_unit=p.amplitude_unit,
                    sample_axes=p.sample_axes, trace_axes=p.trace_axes, coordinates=p.coordinates)
    stack=Stack().add(s.AVG,(1,4)).add(s.BACKGROUND,()).add(s.TAPER,(.5,4))
    expected=stack.evaluate(p.amplitudes,fs=4000)
    actual=s.grid(stack,p,np.arange(21),np.arange(0,600,3))
    np.testing.assert_allclose(actual,expected[:,::3],atol=1e-5)
    if disk:
        cut=subset(p,list(map(int,p.record_ids[100:510])),stack,cache_directory=tmp_path)
        assert cut._amplitudes.resident_bytes == 0
        np.testing.assert_allclose(cut.amplitudes,expected[:,100:510],atol=1e-5)
