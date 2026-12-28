"""Independent time-gain comparison for a real variable-delay SEG-Y."""
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest
from echodzpro import gains, spatial
from echodzpro.processing import Stack
from echodzpro.readers.seismic_extended import read_extended


def test_real_variable_delay_time_gain_independent(tmp_path):
    name=os.environ.get('ECHODZPRO_VARIABLE_SEG')
    if not name: pytest.skip('Real variable-delay SEG-Y not configured')
    path=Path(name)
    def digest():
        with path.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()
    before=digest()
    p=read_extended(path,cache_directory=tmp_path)
    delay=np.asarray(p.segy_delays_ms)
    columns=np.unique([int(np.argmin(delay)),len(delay)//2,int(np.argmax(delay))])
    assert len(columns)>=2 and np.ptp(delay[columns])>0
    rows=np.arange(p.shape[0]); stack=Stack().add(gains.TIMED_ENERGY,(10.,40.))
    stack.validate_profile(p)
    actual=spatial.grid(stack,p,rows,columns)
    time=np.maximum(np.asarray(p.sample_axes[0].values,dtype=float),0.)
    factor=10**(np.clip(time/10.,-80.,40.)/20.)
    expected=np.where(p.valid_mask[:,columns],p.amplitudes[:,columns]*factor[:,None],np.nan).astype(np.float32)
    np.testing.assert_array_equal(np.isnan(actual),np.isnan(expected))
    np.testing.assert_allclose(actual,expected,rtol=1e-6,atol=1e-5,equal_nan=True)
    assert digest()==before
