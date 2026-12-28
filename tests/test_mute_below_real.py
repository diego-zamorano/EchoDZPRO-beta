import hashlib
import os
from pathlib import Path
import numpy as np
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real Todos los Santos data not configured')
def test_real_seismic_mute_below_400ms_preserves_trace_mask_and_source(tmp_path):
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.horizon_layers import Frozen
    from echodzpro.processing import Operation,Stack
    path=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])/'bp_trz_2024-01-19_10-37-00.txt'
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest();p=read_bubbles_txt(path,cache_directory=tmp_path).profile
    stack=Stack().add(Operation.BELOW,Frozen.capture_fixed(p,400.,shape='direct'))
    stack.validate_profile(p)
    block=stack.evaluate(p.amplitudes[:,[0,239]],p.valid_mask[:,[0,239]],records=p.record_ids[[0,239]])
    np.testing.assert_array_equal(block[:3201,0],p.amplitudes[:3201,0])
    assert np.all(block[3201:,0]==0.) and np.isnan(block[:,1]).all()
    assert digest()==before
