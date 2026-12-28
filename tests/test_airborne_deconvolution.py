import hashlib
import os
from pathlib import Path
import numpy as np
import pytest
from echodzpro import filters1d, radar_filters
from echodzpro.processing import Stack
from echodzpro.filters1d import sample_rate
from echodzpro.readers.radar_reflex import read_radar
from test_airborne_processing_058 import airborne

@pytest.mark.parametrize('op,params,underlying,converted', [
    ('Radar shared Spiking deconvolution',(80.,1.),filters1d.SPIKE,(.00008,1.)),
    ('Radar shared Predictive deconvolution',(80.,10.,1.),filters1d.PREDICT,(.00008,.00001,1.))])
def test_airborne_deconvolution_trace_local(op,params,underlying,converted):
    rng=np.random.default_rng(12); data=rng.normal(size=(512,3)).astype('float32')
    mask=np.ones_like(data,dtype=bool);mask[200:210,1]=False
    p=airborne(data,mask);stack=Stack().add(op,params);stack.validate_profile(p)
    result=stack.evaluate(p.amplitudes,p.valid_mask,fs=sample_rate(p),records=p.record_ids)
    expected=filters1d.apply(underlying,converted,sample_rate(p),np.where(mask,data,np.nan))
    np.testing.assert_allclose(result,expected,equal_nan=True)
    np.testing.assert_array_equal(p.amplitudes,data)
    assert np.isnan(result[200:210,1]).all()

def test_real_airborne_deconvolution(tmp_path):
    name=os.getenv('ECHODZPRO_AIR_REFLEX')
    if not name:pytest.skip('Real Reflex airborne file not configured')
    path=Path(name)
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest(); p=read_radar(path,cache_directory=tmp_path).profile
    cols=np.arange(5);data=p.amplitudes[:,cols]; mask=p.valid_mask[:,cols]
    for op,params in [('Radar shared Spiking deconvolution',(80.,1.)),('Radar shared Predictive deconvolution',(80.,10.,1.))]:
        stack=Stack().add(op,params);stack.validate_profile(p)
        out=stack.evaluate(data,mask,fs=sample_rate(p),records=p.record_ids[cols])
        assert np.isfinite(out).any() and not np.isinf(out).any()
        assert np.isnan(out[~mask]).all()
    assert digest()==before
