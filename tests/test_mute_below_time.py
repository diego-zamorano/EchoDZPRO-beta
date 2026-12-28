import json
import numpy as np
import pytest

from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.horizon_layers import Frozen
from echodzpro.picking import PickingCatalog, Pick
from echodzpro.processing import Operation, Stack


def profile(t0=10.):
    data=np.ones((5,3),dtype=np.float32)
    valid=np.ones((5,3),dtype=bool);valid[2,1]=False
    return Profile(source=SourceIdentity('a'*64,'bubbles:txt'),modality='Seismics',
                   amplitudes=data,valid_mask=valid,record_ids=[10,20,30],amplitude_unit='count',
                   sample_axes=[Axis('two_way_time',t0+np.arange(5.),'ms')])


@pytest.mark.parametrize('shape,taper,expected',[
    ('direct',0.,[1,1,0,0,0]),
    ('linear',2.,[1,1,.5,0,0]),
    ('cosine',2.,[1,1,.5,0,0]),
    ('exponential',2.,[1,1,(np.exp(2)-1)/(np.exp(4)-1),0,0]),
])
def test_fixed_boundary_and_transition_use_absolute_twt(shape,taper,expected):
    p=profile();raw=p.amplitudes.copy()
    value=Frozen.capture_fixed(p,11.,taper,shape=shape)
    stack=Stack().add(Operation.BELOW,value);stack.validate_profile(p)
    restored=Stack.load(json.loads(json.dumps(stack.dump(),allow_nan=False)))
    assert restored==stack and restored.layers[0].value.fixed_time==11.
    out=restored.evaluate(p.amplitudes,p.valid_mask,records=p.record_ids)
    np.testing.assert_allclose(out[:,0],expected,atol=1e-12)
    assert np.isnan(out[2,1])
    np.testing.assert_array_equal(p.amplitudes,raw)


def test_zero_time_and_validation():
    p=profile(t0=0.)
    layer=Frozen.capture_fixed(p,0.,shape='direct')
    out=Stack().add(Operation.BELOW,layer).evaluate(p.amplitudes,p.valid_mask,records=p.record_ids)
    np.testing.assert_array_equal(out[:,0],[1,0,0,0,0])
    for value in (-1.,5.,float('nan')):
        with pytest.raises(ValueError):Frozen.capture_fixed(p,value)
    with pytest.raises(ValueError):Frozen.capture_fixed(p,1.,2.,shape='direct')
    with pytest.raises(ValueError):Stack().add(Operation.TOP,layer)


@pytest.mark.parametrize('shape',['direct','linear','cosine','exponential'])
def test_picking_boundary_accepts_transitions_and_preserves_missing(shape):
    p=profile();catalog=PickingCatalog(p).edit(1,[(p.key_at(0),Pick.for_profile(p,11.))])
    value=Frozen.capture(catalog,[1],taper=0 if shape=='direct' else 2.,shape=shape)
    assert value.fixed_time is None and 'fixed_time' not in value.dump()
    stack=Stack().add(Operation.BELOW,value)
    restored=Stack.load(json.loads(json.dumps(stack.dump())))
    assert restored==stack
    result=restored.evaluate(p.amplitudes,p.valid_mask,records=p.record_ids)
    assert result[-1,0]==0 and result[-1,2]==1


def test_fixed_mute_rejects_mismatched_source_or_sampling():
    p=profile();snap=Frozen.capture_fixed(p,11.)
    other=profile(t0=11.)
    with pytest.raises(ValueError,match='sampling'):snap.validate(other)
