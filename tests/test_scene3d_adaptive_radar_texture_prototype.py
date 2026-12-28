"""Error-bounded radar mesh experiment; never changes acquisition files."""
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.scene3d.adaptive_radar_texture_prototype import prepare_adaptive_radar_texture
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.texture_payload import decode_texture
from test_scene3d_radar_texture_prototype import _profile, _palette


def _check_cells(result,profile):
    n=len(result.trace_positions)
    for face in result.curtain.faces[::2]:
        a=int(face[0]);r=a//n;c=a%n
        left,right=result.trace_positions[c:c+2]
        top,bottom=result.sample_rows[r:r+2]
        assert profile.valid_mask[top:bottom+1,left:right+1].all()
        assert profile.coordinates.horizontal_valid[left:right+1].all()


def _check_uv(result,profile):
    pixels,uv,scale=decode_texture(result.texture,len(result.vertex_ids))
    n=len(result.trace_positions);ids=result.vertex_ids
    expected_rows=result.sample_rows[ids//n]
    expected_cols=result.trace_positions[ids%n]
    expected_u=(expected_cols-result.trace_positions[0])/(result.trace_positions[-1]-result.trace_positions[0])
    np.testing.assert_allclose(uv[:,0],expected_u,atol=5.1e-7)
    np.testing.assert_allclose(uv[:,1],expected_rows/(profile.shape[0]-1),atol=5.1e-7)
    assert np.isfinite(pixels).any() and scale>0


def test_bistatic_gpr_adaptive_rows_bound_error_and_keep_gaps():
    profile,track=_profile();before=profile.amplitudes.copy()
    result=prepare_adaptive_radar_texture(profile,track,velocity_m_s=1.68e8,
        colors=_palette(),levels=(-100.,100.),mode='physical',zero_ns=0.,offset_m=.5,
        max_horizontal_error_m=.01,max_vertical_error_m=.001,max_vertices=192,max_pixels=192)
    path=np.asarray(profile.sample_axes[0].values)*.168
    valid=path>=.5;z=np.full(path.shape,np.nan);z[valid]=-.5*np.sqrt(path[valid]-.5)*np.sqrt(path[valid]+.5)
    for a,b in zip(result.sample_rows[:-1],result.sample_rows[1:]):
        interp=np.interp(np.arange(a,b+1),[a,b],[z[a],z[b]])
        assert np.max(np.abs(z[a:b+1]-interp))<=.001+1e-12
    assert result.max_sample_vertical_error_m<=.001+1e-12
    assert result.max_horizontal_error_m<=.01+1e-12
    assert len(result.sample_rows)>2
    _check_cells(result,profile);_check_uv(result,profile)
    np.testing.assert_array_equal(profile.amplitudes,before)


def test_bistatic_offset_at_first_valid_sample_never_exposes_invalid_rows():
    profile,track=_profile()
    threshold=float(profile.sample_axes[0].values[1])*1.68e8*1e-9
    for offset in (threshold, np.nextafter(threshold, np.inf)):
        result=prepare_adaptive_radar_texture(profile,track,velocity_m_s=1.68e8,
            colors=_palette(),levels=(-100.,100.),mode='physical',zero_ns=0.,offset_m=offset,
            max_horizontal_error_m=.01,max_vertical_error_m=.001,max_vertices=192,max_pixels=192)
        paths=np.asarray(profile.sample_axes[0].values)*1.68e8*1e-9
        assert result.sample_rows[0]==np.flatnonzero(paths>=offset)[0]
        assert np.isfinite(result.curtain.vertices[result.curtain.faces]).all()
        _check_cells(result,profile)


def test_airborne_adapts_non_affine_surface_and_splits_missing_reference():
    profile,track=_profile('Airborne radar');surface=np.zeros(profile.shape[1])
    surface[2]=5.;surface[6]=np.nan
    result=prepare_adaptive_radar_texture(profile,track,velocity_m_s=1.68e8,
        colors=_palette(),levels=(-100.,100.),mode='airborne',delay_mode='stored_axis',
        delay_provenance='test',surface_ns=surface,surface_provenance='synthetic reference',
        max_horizontal_error_m=.01,max_vertical_error_m=.001,max_vertices=192,max_pixels=192)
    assert 2 in result.trace_positions and 6 not in result.trace_positions
    n=len(result.trace_positions)
    for face in result.curtain.faces:
        traces=result.trace_positions[face%n]
        assert not (min(traces)<6<max(traces))
    assert result.max_trace_vertical_error_m<=.001+1e-12
    _check_cells(result,profile);_check_uv(result,profile)
    assert 'not elevation' in result.vertical_reference


def test_adaptive_budget_and_missing_full_navigation_fail_explicitly():
    profile,track=_profile('Airborne radar');surface=np.arange(profile.shape[1],dtype=float)**2
    args=dict(velocity_m_s=1.68e8,colors=_palette(),levels=(-1.,1.),mode='airborne',
        delay_mode='stored_axis',delay_provenance='test',surface_ns=surface,surface_provenance='test',
        max_horizontal_error_m=.01,max_vertical_error_m=.001,max_pixels=192)
    with pytest.raises(SceneError,match='requires .* vertices'):
        prepare_adaptive_radar_texture(profile,track,max_vertices=4,**args)
    partial=SimpleNamespace(source=track.source,name=track.name,positions=track.positions[::2],
        points=track.points[::2],segments=((0,len(track.positions[::2])),))
    with pytest.raises(SceneError,match='undecimated navigation'):
        prepare_adaptive_radar_texture(profile,partial,max_vertices=192,**args)
    with pytest.raises(SceneError,match='refinement exceeds'):
        prepare_adaptive_radar_texture(profile,track,max_vertices=192,max_refinement_work=4,**args)
    wrong=SimpleNamespace(source=None,name=track.name,positions=track.positions,
        points=track.points,segments=track.segments)
    with pytest.raises(SceneError,match='explicit full-navigation'):
        prepare_adaptive_radar_texture(profile,wrong,max_vertices=192,**args)


def test_nearest_texture_masks_gps_and_amplitude_gap_footprints():
    source=SourceIdentity('d'*64,'gap-test');values=np.ones((10,100));values[:,50]=100.;values[:,51:]=2.
    values[5,22]=np.nan
    x=np.arange(100,dtype=float);x[50]=np.nan
    profile=Profile(source=source,modality='GPR',amplitudes=values,record_ids=np.arange(100),
        amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(10.),'ns')],
        coordinates=NativeCoordinates(x,np.zeros(100),x_unit='m',y_unit='m'))
    track=SimpleNamespace(source=source,name='gap',positions=np.arange(100),
        points=np.column_stack((np.arange(100),np.zeros((100,2)))),segments=((0,100),))
    result=prepare_adaptive_radar_texture(profile,track,velocity_m_s=1.68e8,
        colors=_palette(),levels=(-1.,100.),mode='instrument_relative',
        max_horizontal_error_m=.01,max_vertical_error_m=.001,max_vertices=1000,max_pixels=160)
    pixels,uv,scale=decode_texture(result.texture,len(result.vertex_ids))
    assert pixels.shape==(4,40)
    # In the unmasked texture, nearest UV for valid trace 51 selects texel 20,
    # whose sampled source column 50 has missing GPS but amplitude 100.
    trace51=np.flatnonzero(result.curtain.trace_indices[result.vertex_ids]==51)[0]
    texel=min(int(np.floor(uv[trace51,0]*pixels.shape[1])),pixels.shape[1]-1)
    assert texel==20 and np.isnan(pixels[:,texel]).all()
    assert np.isfinite(pixels[:,3]).any() and np.isfinite(pixels[:,-4]).any()
    assert 'conservatively masked' in result.note
    _check_cells(result,profile)


def _digest(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def test_real_99t_adapts_delay_without_inventing_topography(tmp_path):
    name=os.environ.get('ECHODZPRO_AIRBORNE_REFLEX')
    if not name or not Path(name).is_file():pytest.skip('Real 99T not configured')
    from echodzpro.projects import Entry
    from echodzpro.readers.radar_reflex import read_radar, trace_geometry
    from echodzpro.scene3d.geometry import build_scene
    path=Path(name);companion=path.with_suffix('.99R');before=(_digest(path),_digest(companion))
    profile=read_radar(path,cache_directory=tmp_path).profile
    entry=Entry.create('airborne-real',path,profile)
    track=build_scene([entry],{profile.source:'EPSG:32718'},entry.id,max_points=profile.shape[1]).tracks[0]
    assert len(track.positions)==profile.shape[1]
    args=dict(velocity_m_s=1.68e8,colors=_palette(),levels=(-1.,1.),mode='airborne',
        delay_mode='add_header_delay',delay_provenance='test hypothesis; not established',
        max_horizontal_error_m=.5,max_vertical_error_m=.05,max_vertices=50000,max_pixels=60000)
    result=prepare_adaptive_radar_texture(profile,track,**args)
    headers=np.frombuffer(profile.trace_headers,dtype=np.uint8).reshape(-1,154)
    delays=trace_geometry(headers)['delay_ns'];times=np.asarray(profile.sample_axes[0].values)
    vertices=result.curtain.vertices.reshape(len(result.sample_rows),len(result.trace_positions),3)
    expected=-(times[result.sample_rows,None]+delays[result.trace_positions][None,:])*.084
    np.testing.assert_allclose(vertices[:,:,2],expected,atol=1e-10)
    assert result.max_horizontal_error_m<=.5+1e-10
    assert result.max_trace_vertical_error_m+result.max_sample_vertical_error_m<=.05+1e-10
    # Inspect every native trace between selected columns, not just vertices.
    for a,b in zip(result.trace_positions[:-1],result.trace_positions[1:]):
        if b<=a+1:continue
        line=np.interp(np.arange(a,b+1),[a,b],[delays[a],delays[b]])
        assert np.max(np.abs(delays[a:b+1]-line))*.084<=.05+1e-10
        fraction=np.arange(b-a+1,dtype=float)/(b-a)
        expected_xy=track.points[a,:2]+fraction[:,None]*(track.points[b,:2]-track.points[a,:2])
        assert np.max(np.linalg.norm(track.points[a:b+1,:2]-expected_xy,axis=1))<=.5+1e-10
    assert len(result.trace_positions)>2 and 'not physical depth' in result.vertical_reference
    _check_cells(result,profile);_check_uv(result,profile)
    assert (_digest(path),_digest(companion))==before
