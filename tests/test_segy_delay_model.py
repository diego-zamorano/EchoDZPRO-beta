import numpy as np
import pytest
from echodzpro.domain import Profile, SourceIdentity, Axis
from echodzpro.projects.storage import fingerprint


def profile(**changes):
    values=dict(source=SourceIdentity('a'*64,'segy:section'),modality='Seismics',
                amplitudes=np.ones((10,3)),record_ids=[1,2,3],amplitude_unit='raw',
                sample_axes=[Axis('two_way_time',np.arange(10)-7,'ms')])
    if changes.get('segy_delays_ms') is not None:
        mask=np.zeros((10,3),dtype=bool)
        for j,k in enumerate((0,2,4)):mask[k:k+5,j]=True
        values['valid_mask']=mask
    values.update(changes)
    return Profile(**values)


def test_delays_immutable_reordered_and_fingerprint():
    data=[-7,-5,-3]
    p=profile(segy_delays_ms=data,segy_native_samples=5)
    data[0]=42
    assert p.segy_delays_ms==(-7,-5,-3)
    q=p.take_traces([2,0])
    assert q.segy_delays_ms==(-3,-7) and q.segy_native_samples==5
    assert fingerprint(p)!=fingerprint(profile())
    assert fingerprint(profile())==fingerprint(profile(segy_delays_ms=None,segy_native_samples=None))


@pytest.mark.parametrize('kw',[
    {'segy_delays_ms':[1,2,3]},
    {'segy_native_samples':5},
    {'segy_delays_ms':[1,2], 'segy_native_samples':5},
    {'segy_delays_ms':[1.,2.,3.], 'segy_native_samples':5},
    {'segy_delays_ms':[1,2,40000], 'segy_native_samples':5},
    {'segy_delays_ms':[1,2,3], 'segy_native_samples':11},
    {'segy_delays_ms':[1,2,3], 'segy_native_samples':5, 'source':SourceIdentity('b'*64,'bubbles:txt')},
])
def test_invalid_delays_rejected(kw):
    with pytest.raises(ValueError):profile(**kw)
