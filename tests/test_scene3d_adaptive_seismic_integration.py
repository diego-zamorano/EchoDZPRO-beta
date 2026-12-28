from types import SimpleNamespace
import numpy as np
import pytest

from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.scene3d.adaptive_navigation_safe import preserves_visible_support
from echodzpro.scene3d.curtain_payload import prepare_curtain
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.seismic_curtain import seismic_curtain, _curtain_keep, _uniform_navigation_error


def fixture(missing=None, segments=None):
    ns, nt = 50, 101
    source = SourceIdentity('f'*64, 'adaptive-test')
    x = np.arange(nt, dtype=float)
    y = 10*np.exp(-((x-55)/6)**2)
    data = np.arange(ns*nt, dtype=float).reshape(ns,nt)
    if missing is not None:data[missing] = np.nan
    p = Profile(source=source, modality='Seismics', amplitudes=data,
        record_ids=np.arange(nt), amplitude_unit='raw',
        sample_axes=[Axis('two_way_time',np.arange(ns)*.25,'ms')],
        coordinates=NativeCoordinates(x,y,x_unit='m',y_unit='m'))
    t = SimpleNamespace(source=source,name='adaptive-test',positions=np.arange(nt),
        points=np.column_stack((x,y,np.zeros(nt))),segments=segments or ((0,nt),))
    return p,t


def curves(p,t,**kwargs):
    options=dict(velocity_m_s=1500.,reference_z_m=0.,vertical_reference='relative',max_vertices=200)
    options.update(kwargs)
    return (seismic_curtain(p,t,**options),
            seismic_curtain(p,t,adaptive_navigation=True,**options))


def columns(c):
    return np.unique(c.trace_indices)


def test_improved_xy_and_exact_support_for_curved_profile():
    p,t=fixture();before=p.amplitudes.copy()
    standard,adaptive=curves(p,t)
    old,new=columns(standard),columns(adaptive)
    assert not np.array_equal(old,new)
    old_error=_uniform_navigation_error(t.positions,t.points[:,:2],old,lambda:None)
    new_error=_uniform_navigation_error(t.positions,t.points[:,:2],new,lambda:None)
    assert new_error < old_error
    nrows=len(standard.vertices)//len(old)
    assert preserves_visible_support(old,_curtain_keep(standard,nrows,len(old)),
                                     new,_curtain_keep(adaptive,nrows,len(new)))
    np.testing.assert_equal(p.amplitudes,before)


def test_real_texture_uv_uses_original_trace_indices_with_adaptive_columns():
    p,t=fixture()
    standard,_=curves(p,t)
    out=prepare_curtain(p,t,velocity_m_s=1500.,reference_z_m=0.,vertical_reference='relative',
                        max_vertices=200,max_texture_pixels=1000)
    uv=np.asarray(out['texture']['uv'])
    assert not np.array_equal(np.unique(out['trace_indices']),columns(standard))
    np.testing.assert_allclose(uv[:,0],np.asarray(out['trace_indices'])/100,atol=1e-6)
    assert len(out['faces'])>0


def test_adaptive_falls_back_for_navigation_gap_or_insufficient_budget():
    p,t=fixture(segments=((0,50),(51,101)))
    standard,adaptive=curves(p,t)
    np.testing.assert_array_equal(standard.vertices,adaptive.vertices)
    p,t=fixture()
    ns,nt=p.shape;nr=int(np.sqrt(200*ns/nt));nc=200//nr
    single=(ns+nr)*(nt-1+nc)
    standard,adaptive=curves(p,t,max_inspected_samples=single)
    np.testing.assert_array_equal(standard.vertices,adaptive.vertices)


def test_no_visible_cells_are_lost_around_missing_amplitudes():
    for trace in (3,10,19,35,49,64,76,88,96):
        p,t=fixture(missing=(23,trace))
        standard,adaptive=curves(p,t)
        old,new=columns(standard),columns(adaptive)
        nrows=len(standard.vertices)//len(old)
        assert preserves_visible_support(old,_curtain_keep(standard,nrows,len(old)),
                                         new,_curtain_keep(adaptive,nrows,len(new)))
        # Face masks must never reveal a source NaN, regardless of selection.
        rows=np.linspace(0,p.shape[0]-1,nrows,dtype=int)
        for face in adaptive.faces[::2]:
            r,c=divmod(int(face[0]),len(new))
            assert p.valid_mask[rows[r]:rows[r+1]+1,new[c]:new[c+1]+1].all()


def test_fallback_restores_the_entire_original_mesh_when_candidate_would_hide_cells():
    p,t=fixture(missing=(23,1))
    before=p.amplitudes.copy()
    standard,adaptive=curves(p,t)
    np.testing.assert_array_equal(standard.vertices,adaptive.vertices)
    np.testing.assert_array_equal(standard.faces,adaptive.faces)
    np.testing.assert_equal(p.amplitudes,before)


def test_two_velocity_uses_unmodified_original_mesh():
    p,t=fixture()
    standard,adaptive=curves(p,t,bottom_ms=np.full(p.shape[1],4.),sediment_velocity_m_s=2000.)
    np.testing.assert_array_equal(standard.vertices,adaptive.vertices)
    np.testing.assert_array_equal(standard.faces,adaptive.faces)


def test_cancellation_during_optional_refinement_propagates(monkeypatch):
    import echodzpro.scene3d.adaptive_navigation_prototype as nav
    p,t=fixture()
    def stop(*args,**kwargs):raise RuntimeError('cancelled')
    monkeypatch.setattr(nav,'select_navigation',stop)
    with pytest.raises(RuntimeError,match='cancelled'):
        seismic_curtain(p,t,velocity_m_s=1500.,reference_z_m=0.,vertical_reference='relative',
                        max_vertices=200,adaptive_navigation=True)


def test_callback_sceneerror_is_not_mistaken_for_a_refinement_budget_failure(monkeypatch):
    import echodzpro.scene3d.adaptive_navigation_prototype as nav
    p,t=fixture();active=[False];original=nav.select_navigation
    def selected(*args,**kwargs):
        active[0]=True
        return original(*args,**kwargs)
    def check():
        if active[0]:raise SceneError('Adaptive navigation work budget exceeded; cancelled')
    monkeypatch.setattr(nav,'select_navigation',selected)
    with pytest.raises(SceneError,match='cancelled'):
        seismic_curtain(p,t,velocity_m_s=1500.,reference_z_m=0.,vertical_reference='relative',
                        max_vertices=200,adaptive_navigation=True,check=check)


def test_selector_budget_failure_keeps_the_original_mesh(monkeypatch):
    import echodzpro.scene3d.adaptive_navigation_prototype as nav
    p,t=fixture()
    def fail(*args,**kwargs):raise SceneError('Adaptive navigation work budget exceeded')
    monkeypatch.setattr(nav,'select_navigation',fail)
    baseline,adaptive=curves(p,t)
    np.testing.assert_array_equal(adaptive.vertices,baseline.vertices)
    np.testing.assert_array_equal(adaptive.faces,baseline.faces)


@pytest.mark.parametrize('failure', ['nonuniform', 'texture_budget', 'texture_nodata'])
def test_failed_texture_restores_uniform_geometry_without_third_scan(monkeypatch,failure):
    import echodzpro.scene3d.seismic_curtain as seismic
    import echodzpro.scene3d.texture_payload as texture
    p,t=fixture()
    if failure=='nonuniform':
        times=np.arange(p.shape[0],dtype=float)*.25
        times[25:]+=.05
        p=Profile(source=p.source,modality='Seismics',amplitudes=p.amplitudes,
            record_ids=p.record_ids,amplitude_unit='raw',
            sample_axes=[Axis('two_way_time',times,'ms')],coordinates=p.coordinates)
    before=p.amplitudes.copy()
    args=dict(velocity_m_s=1500.,reference_z_m=0.,vertical_reference='relative',max_vertices=200)
    baseline=prepare_curtain(p,t,**args)
    calls=[]; original=seismic._seismic_curtain_once
    def counted(*args,**kwargs):
        calls.append(1)
        return original(*args,**kwargs)
    monkeypatch.setattr(seismic,'_seismic_curtain_once',counted)
    if failure!='nonuniform':
        def failed(*args,**kwargs):raise SceneError('Forced '+failure)
        monkeypatch.setattr(texture,'prepare_texture',failed)
    out=prepare_curtain(p,t,max_texture_pixels=1000,**args)
    assert len(calls)==2
    assert 'texture' not in out and out['texture_note'].startswith('Texture unavailable:')
    for key in ('vertices','faces','amplitudes','trace_indices'):
        np.testing.assert_array_equal(out[key],baseline[key])
    np.testing.assert_equal(p.amplitudes,before)


def test_texture_cancellation_sceneerror_propagates(monkeypatch):
    import echodzpro.scene3d.texture_payload as texture
    p,t=fixture();active=[False]
    def cancel(*args,**kwargs):
        active[0]=True
        kwargs['check']()
    def check():
        if active[0]:raise SceneError('cancelled')
    monkeypatch.setattr(texture,'prepare_texture',cancel)
    with pytest.raises(SceneError,match='cancelled'):
        prepare_curtain(p,t,velocity_m_s=1500.,reference_z_m=0.,vertical_reference='relative',
                        max_vertices=200,max_texture_pixels=1000,check=check)
