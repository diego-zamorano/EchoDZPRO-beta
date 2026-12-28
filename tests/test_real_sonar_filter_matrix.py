"""Independent, opt-in real RSD numerical checks; not physical calibration."""
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest
from echodzpro.processing import Stack, Operation
from echodzpro.readers.traditional import import_rsd
from echodzpro.ui.sidevu import display_counts


def test_real_sonar_four_channels_independent(tmp_path):
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name: pytest.skip('Real RSD not configured')
    path=Path(name)
    def digest():
        with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest()
    entries=import_rsd(path,cache_directory=tmp_path).project.entries
    wanted=('rsd:20:1','rsd:9:4','rsd:11:2','rsd:13:3')
    for stream in wanted:
        p=next(e.profile for e in entries if e.profile.source.stream==stream)
        cols=np.array([100,1000,2000])
        raw=display_counts(p,np.arange(p.shape[0])[:,None],cols).astype(float)
        valid=p.valid_mask[:,cols]
        for op in (Operation.SONAR_MEAN,Operation.SONAR_MEDIAN):
            stack=Stack().add(op,(3,)).add(Operation.GAIN,2)
            stack.validate_profile(p)
            got=stack.evaluate(raw,valid)
            reference=np.full(raw.shape,np.nan)
            for j in range(len(cols)):
                finite=valid[:,j]
                edges=np.flatnonzero(np.diff(np.r_[False,finite,False]))
                for start,stop in zip(edges[::2],edges[1::2]):
                    for i in range(start,stop):
                        values=raw[np.clip([i-1,i,i+1],start,stop-1),j]
                        reference[i,j]=2*(np.mean(values) if op==Operation.SONAR_MEAN else np.median(values))
            np.testing.assert_array_equal(np.isnan(got),np.isnan(reference))
            np.testing.assert_allclose(got,reference,rtol=1e-12,atol=1e-9,equal_nan=True)
    assert digest()==before
