import numpy as np
import pytest
from echodzpro import gains,spatial
from echodzpro.processing import Stack
from test_segy_delay_model import profile

@pytest.mark.parametrize('op,params',[(gains.TIMED_ENERGY,(10.,40.)),(gains.TIMED_FUNCTION,(1.,1.,40.))])
def test_gain_uses_recorded_axis_and_preserves_mask(op,params):
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5)
    s=Stack().add(op,params);s.validate_profile(p)
    out=spatial.grid(s,p,np.arange(10),np.arange(3))
    time=np.maximum(p.sample_axes[0].values,0)
    factor=10**(np.clip(time/10,-80,40)/20) if op==gains.TIMED_ENERGY else np.minimum(np.maximum(time,1),100)
    expected=np.where(p.valid_mask,p.amplitudes*factor[:,None],np.nan).astype(np.float32)
    np.testing.assert_allclose(out,expected,equal_nan=True,rtol=1e-6)
    assert Stack.load(s.dump())==s
    with pytest.raises(ValueError):s.validate_profile(profile())

def test_axis_gain_processed_export_roundtrip(tmp_path):
    from dataclasses import replace
    from echodzpro.layer_export import export_layer
    from echodzpro.readers.seismic_extended import import_extended,read_extended
    from test_segy_delay_preflight import fixture
    source=fixture(tmp_path/'input.seg'); before=source.read_bytes()
    entry=import_extended(source).project.entries[0]
    entry=replace(entry,processing=Stack().add(gains.TIMED_ENERGY,(10.,40.)))
    output=read_extended(export_layer(entry,1,tmp_path/'gain.sgy'))
    np.testing.assert_array_equal(output.valid_mask,entry.profile.valid_mask)
    assert output.segy_delays_ms==entry.profile.segy_delays_ms
    t=np.maximum(entry.profile.sample_axes[0].values,0)
    expected=(entry.profile.amplitudes.astype(np.float32)*
              (10**(np.clip(t/10,-80,40)/20)).astype(np.float32)[:,None]).astype(np.float32)
    np.testing.assert_allclose(output.amplitudes[output.valid_mask],expected[output.valid_mask])
    assert source.read_bytes()==before

@pytest.mark.parametrize('disk',[False,True])
def test_axis_gain_render_and_filtered_cut_reopen(tmp_path,disk):
    from echodzpro.projects import save_project,load_project
    from echodzpro.projects.cut import apply_cut
    from echodzpro.readers.seismic_extended import import_extended
    from echodzpro.ui.viewer import _filtered_traces
    from test_segy_delay_preflight import fixture
    source=fixture(tmp_path/'input.seg')
    project=import_extended(source).project
    p=project.entries[0].profile
    stack=project.processing_history().apply(lambda s:s.add(gains.TIMED_ENERGY,(10.,40.)))
    expected=spatial.grid(stack,p,np.arange(p.shape[0]),np.arange(p.shape[1]))
    actual=_filtered_traces(p,stack,np.arange(p.shape[0]),np.arange(p.shape[1]),None)
    np.testing.assert_equal(actual,expected)
    apply_cut(project,project.active_id,0,2,filtered=True,cache_directory=tmp_path if disk else None)
    cut=project.entries[0].profile
    assert cut.segy_delays_ms==p.segy_delays_ms[:2] and cut.segy_native_samples==p.segy_native_samples
    np.testing.assert_equal(np.where(cut.valid_mask,cut.amplitudes,np.nan),expected[:,:2])
    saved=save_project(project,tmp_path/'cut.echo')
    restored=load_project(saved,lambda *args:p,cache_directory=tmp_path if disk else None).entries[0].profile
    assert restored.segy_delays_ms==cut.segy_delays_ms
    np.testing.assert_equal(restored.valid_mask,cut.valid_mask)
    np.testing.assert_equal(restored.amplitudes,cut.amplitudes)
