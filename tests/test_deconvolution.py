import numpy as np
import pytest
from echodzpro.filters1d import SPIKE,PREDICT,apply
from echodzpro.processing import Stack


@pytest.mark.parametrize("lag",[1,5,13])
def test_prediction_matches_direct_regularized_least_squares(lag):
    x=np.random.default_rng(33).normal(size=256)
    design=np.zeros((len(x)+lag+8,len(range(8))))
    for j in range(8):
        design[lag+j:lag+j+len(x),j]=x
    target=np.pad(x,(0,lag+8))
    expected=np.linalg.solve(design.T@design+np.eye(8)*.02*(x@x),design.T@target)
    residual=(target-design@expected)[:len(x)]
    y=apply(PREDICT,(8,lag,2),1000,x[:,None])
    np.testing.assert_allclose(y[:,0],residual,rtol=2e-6,atol=1e-7)
    if lag==1:
        np.testing.assert_equal(y,apply(SPIKE,(8,2),1000,x[:,None]))


def test_known_wavelet_and_gap():
    x=np.zeros(512)
    x[:40]=.7**np.arange(40)
    x[256]=np.nan
    y=apply(SPIKE,(12,.01),1000,x[:,None])[:,0]
    assert y[0]==1 and np.linalg.norm(y[1:40])<.002
    assert np.isnan(y[256]) and not y[257:].any()


@pytest.mark.parametrize("p",[(0,2,1),(20,0,1),(30,5,1),(10,2,0)])
def test_invalid_deconvolution(p):
    with pytest.raises(ValueError):
        Stack().add(PREDICT,p).evaluate(np.ones((64,1)),fs=1000)

def test_delayed_negative_pulse_preserves_onset_and_polarity():
    x=np.zeros((512,1))
    x[103:143,0]=-0.8**np.arange(40)
    y=apply(SPIKE,(20,.01),1000,x)
    assert not y[:103].any() and y[103]==-1
    assert np.argmax(abs(y))==103
    assert np.linalg.norm(y[104:])<.002
