"""Synthetic checks of tracking invariants, not geological accuracy claims."""
import numpy as np
from echodzpro.picking.radar_reflector import track, guide


def test_curved_weak_reflector_preserves_anchors_mask_and_scale():
    rng = np.random.default_rng(402)
    ns, nt = 160, 121
    j = np.arange(nt)
    truth = 48 + np.rint(10*np.sin(np.pi*j/120)).astype(int)
    z = np.arange(ns)[:, None]
    def pulse(center):
        q = (z-center[None,:])/2
        return (1-2*q*q)*np.exp(-q*q)
    data = pulse(truth) + 1.4*pulse(truth+20) + rng.normal(0,.04,(ns,nt))
    valid = np.ones((ns,nt),bool)
    valid[:,53:59] = False
    records = np.arange(nt); records[80:] += 4
    anchors = [(0,int(truth[0])), (120,int(truth[120]))]
    first = track(data,valid,records,anchors,30,.25,11,None)
    scaled = track(data*np.linspace(.2,3.,nt)[None,:],valid,records,anchors,30,.25,11,None)
    np.testing.assert_allclose(first,scaled,rtol=0,atol=1e-10,equal_nan=True)
    assert np.isnan(first[53:59]).all()
    assert first[0] == truth[0] and first[-1] == truth[-1]
    available = np.flatnonzero(np.isfinite(first))
    predicted = guide(np.array([0,120]),np.array([truth[0],truth[-1]]),available)
    assert np.all(np.abs(first[available]-predicted) <= 30+1e-10)
    for column in available:
        lower,upper = int(np.floor(first[column])),int(np.ceil(first[column]))
        assert 0 <= lower <= upper < ns and valid[lower:upper+1,column].all()
