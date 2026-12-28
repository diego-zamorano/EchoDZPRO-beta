"""Experimental radar UV geometry and original-data preservation."""
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.radar_curtain import airborne_curtain, gpr_curtain
from echodzpro.scene3d.radar_texture_prototype import prepare_radar_texture
from echodzpro.scene3d.texture_payload import decode_texture


def _palette():
    # Radar default: high amplitude black, low amplitude white.
    ramp=np.arange(255,-1,-1,dtype=np.uint8)
    return np.repeat(ramp[:,None],3,axis=1)


def _profile(modality='GPR', *, irregular=False):
    import struct
    ns,nt=16,12
    values=np.arange(ns*nt,dtype=float).reshape(ns,nt)-96
    values[5,3]=np.nan
    x=np.arange(nt,dtype=float);x[8]=np.nan
    headers=bytearray(154*nt)
    for j in range(nt):struct.pack_into('<f',headers,j*154+34,float(j*2))
    source=SourceIdentity('a'*64,'radar-texture')
    times=np.arange(ns,dtype=float)*2
    if irregular:times[5]+=0.1
    kwargs=dict(source=source,modality=modality,amplitudes=values,record_ids=np.arange(nt),
        amplitude_unit='raw',sample_axes=[Axis('two_way_time',times,'ns')],
        coordinates=NativeCoordinates(x,np.zeros(nt),x_unit='m',y_unit='m'))
    if modality=='Airborne radar':kwargs.update(trace_headers=bytes(headers),companion_sha256='b'*64)
    profile=Profile(**kwargs)
    track=SimpleNamespace(name='radar',source=source,positions=np.arange(nt),
        points=np.column_stack((np.arange(nt),np.zeros((nt,2)))),segments=((0,nt),))
    return profile,track


def _check_samples(result,profile):
    pixels,uv,scale=decode_texture(result.texture,len(result.vertex_ids))
    assert pixels.shape==profile.shape
    width,height=pixels.shape[1],pixels.shape[0]
    indices=result.vertex_ids; traces=result.curtain.trace_indices[indices]
    nc=len(np.unique(result.curtain.trace_indices)); rows=indices//nc
    pixel_x=np.rint(uv[:,0]*(width-1)).astype(int)
    pixel_y=np.rint(uv[:,1]*(height-1)).astype(int)
    np.testing.assert_array_equal(pixel_x,traces)
    np.testing.assert_array_equal(pixel_y,rows)
    sample=pixels[pixel_y,pixel_x];visible=np.isfinite(sample)
    assert visible.any()
    np.testing.assert_allclose(sample[visible].astype(float)*scale,
                               profile.amplitudes[rows[visible],traces[visible]],rtol=.0006,atol=1e-9)
    assert np.isnan(pixels[5,3])
    faces=result.curtain.faces
    assert not np.any((faces%nc)==8)  # no geometry crosses the missing GPS trace
    assert result.colors[0,0]==255 and result.colors[-1,0]==0
    assert result.levels==(-100.,100.)


def test_gpr_texture_keeps_geometry_masks_and_palette():
    profile,track=_profile();before=profile.amplitudes.copy();colors=_palette()
    result=prepare_radar_texture(profile,track,velocity_m_s=1.68e8,mode='physical',zero_ns=0.,
                                 colors=colors,levels=(-100.,100.),max_vertices=192,max_pixels=192)
    reference=gpr_curtain(profile,track,velocity_m_s=1.68e8,reference_z_m=0.,
        vertical_reference='Relative GPR depth from explicit time zero; not an absolute vertical datum',
        zero_ns=0.,offset_m=0.,max_vertices=192)
    np.testing.assert_array_equal(result.curtain.vertices,reference.vertices)
    np.testing.assert_array_equal(result.curtain.faces,reference.faces)
    _check_samples(result,profile)
    np.testing.assert_array_equal(profile.amplitudes,before)
    colors[0,0]=0
    assert result.colors[0,0]==255 and not result.colors.flags.writeable


def test_airborne_texture_keeps_per_trace_delay_and_surface_gaps():
    profile,track=_profile('Airborne radar');before=profile.amplitudes.copy()
    args=dict(velocity_m_s=1.68e8,mode='airborne',delay_mode='add_header_delay',
              delay_provenance='test hypothesis',colors=_palette(),levels=(-100.,100.),
              max_vertices=192,max_pixels=192)
    delayed=prepare_radar_texture(profile,track,**args)
    reference=airborne_curtain(profile,track,velocity_m_s=1.68e8,reference_z_m=0.,
        vertical_reference='Airborne signed instrumental equivalent distance; not physical depth, topography or vertical datum',
        delay_mode='add_header_delay',delay_provenance='test hypothesis',max_vertices=192)
    np.testing.assert_array_equal(delayed.curtain.vertices,reference.vertices)
    np.testing.assert_array_equal(delayed.curtain.faces,reference.faces)
    _check_samples(delayed,profile)
    surface=np.arange(profile.shape[1],dtype=float);surface[6]=np.nan
    result=prepare_radar_texture(profile,track,surface_ns=surface,surface_provenance='test reference',**args)
    assert 'test reference' in result.note
    assert not np.any((result.curtain.faces%12)==6)
    np.testing.assert_array_equal(profile.amplitudes,before)
    with pytest.raises(SceneError,match='surface reference provenance'):
        prepare_radar_texture(profile,track,surface_ns=surface,**args)


def test_nonuniform_time_or_bistatic_geometry_are_explicitly_rejected():
    profile,track=_profile(irregular=True)
    args=dict(velocity_m_s=1.68e8,mode='physical',zero_ns=0.,colors=_palette(),levels=(-1,1))
    with pytest.raises(SceneError,match='uniform increasing'):
        prepare_radar_texture(profile,track,**args)
    profile,track=_profile()
    with pytest.raises(SceneError,match='Nonzero antenna separation'):
        prepare_radar_texture(profile,track,offset_m=1.,**args)
    tiny=np.arange(16,dtype=float)*1e-20;tiny[5]+=1e-21
    irregular=Profile(source=profile.source,modality=profile.modality,amplitudes=profile.amplitudes,
        record_ids=profile.record_ids,amplitude_unit=profile.amplitude_unit,
        sample_axes=[Axis('two_way_time',tiny,'s')],coordinates=profile.coordinates)
    with pytest.raises(SceneError,match='uniform increasing'):
        prepare_radar_texture(irregular,track,**args)


def test_reduced_airborne_texture_rejects_non_affine_surface_shift():
    profile,track=_profile('Airborne radar')
    # A surface kink between mesh columns would be painted at the wrong depth.
    surface=np.zeros(profile.shape[1]);surface[1]=10.
    with pytest.raises(SceneError,match='non-affine'):
        prepare_radar_texture(profile,track,velocity_m_s=1.68e8,mode='airborne',
            delay_mode='stored_axis',delay_provenance='stored axis',surface_ns=surface,
            surface_provenance='synthetic test',colors=_palette(),levels=(-100,100),
            max_vertices=24,max_pixels=192)


def test_vtk_texture_keeps_radar_color_and_missing_sample_alpha():
    pytest.importorskip('vtkmodules')
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.curtain_render import build_curtain_actor
    profile,track=_profile()
    result=prepare_radar_texture(profile,track,velocity_m_s=1.68e8,mode='instrument_relative',
        colors=_palette(),levels=(-100.,100.),max_vertices=192,max_pixels=192)
    curtain=result.curtain;ids=result.vertex_ids
    compact=SimpleNamespace(vertices=curtain.vertices[ids],faces=np.searchsorted(ids,curtain.faces),
        amplitudes=curtain.amplitudes[ids],vertical_reference=curtain.vertical_reference,
        trace_indices=curtain.trace_indices[ids],texture=result.texture,
        colors=result.colors.tolist(),display_levels=result.levels,display_reversed=False)
    # Exercise the generic texture implementation; production radar wiring is
    # deliberately absent, and therefore its palette branch is not validated.
    actor=build_curtain_actor(compact,clip=100.,palette='seismic')
    rgba=vtk_to_numpy(actor.GetTexture().GetInput().GetPointData().GetScalars()).reshape(profile.shape+(4,))
    assert rgba[5,3,3]==0
    assert np.all(rgba[0,0,:3]>rgba[-1,-1,:3])
    np.testing.assert_array_equal(vtk_to_numpy(actor.GetMapper().GetInput().GetPointData().GetScalars()),curtain.amplitudes[ids])


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Explicit VTK graphical test not requested')
def test_vtk_prototype_renders_radar_without_changing_geometry():
    from vtkmodules.vtkRenderingCore import vtkRenderer,vtkRenderWindow,vtkWindowToImageFilter
    from vtkmodules.vtkRenderingOpenGL2 import vtkOpenGLRenderer  # register OpenGL backend
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.curtain_render import build_curtain_actor
    profile,track=_profile('Airborne radar')
    result=prepare_radar_texture(profile,track,velocity_m_s=1.68e8,mode='airborne',
        delay_mode='add_header_delay',delay_provenance='test hypothesis',
        colors=_palette(),levels=(-100.,100.),max_vertices=192,max_pixels=192)
    curtain=result.curtain;ids=result.vertex_ids
    compact=SimpleNamespace(vertices=curtain.vertices[ids],faces=np.searchsorted(ids,curtain.faces),
        amplitudes=curtain.amplitudes[ids],vertical_reference=curtain.vertical_reference,
        trace_indices=curtain.trace_indices[ids],texture=result.texture,
        colors=result.colors.tolist(),display_levels=result.levels,display_reversed=False)
    actor=build_curtain_actor(compact,clip=100.,palette='seismic')
    renderer=vtkRenderer();renderer.SetBackground(.2,.3,.4);renderer.AddActor(actor)
    window=vtkRenderWindow();window.SetOffScreenRendering(1);window.SetSize(400,300);window.AddRenderer(renderer)
    camera=renderer.GetActiveCamera();camera.SetPosition(0.,-1.,0.);camera.SetFocalPoint(0.,0.,0.);camera.SetViewUp(0.,0.,1.)
    renderer.ResetCamera();window.Render()
    capture=vtkWindowToImageFilter();capture.SetInput(window);capture.ReadFrontBufferOff();capture.Update()
    with_actor=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    actor.SetVisibility(False);window.Render();capture.Modified();capture.Update()
    without_actor=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    assert np.count_nonzero(np.any(with_actor[:,:3]!=without_actor[:,:3],axis=1))>100
    assert actor.GetMapper().GetInput().GetNumberOfPolys()==len(curtain.faces)
    window.Finalize()


def _digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


@pytest.mark.parametrize('kind,env', [('gpr','ECHODZPRO_GPR_TXT'),('air','ECHODZPRO_AIRBORNE_REFLEX')])
def test_real_radar_texture_preserves_source_and_geometry(kind,env,tmp_path):
    path=Path(os.environ[env]) if os.environ.get(env) else None
    if path is None or not path.is_file():pytest.skip('Real radar source not configured')
    from echodzpro.projects import Entry
    from echodzpro.scene3d.geometry import build_scene
    before=_digest(path)
    companion=path.with_suffix('.99R') if kind=='air' else None
    companion_before=_digest(companion) if companion is not None else None
    if kind=='gpr':
        from echodzpro.readers.gpr_txt import read_gpr_txt
        profile=read_gpr_txt(path,samples=1024,dt_ns=12.5,gps_crs='EPSG:4326').profile
        reference='EPSG:4326';extra=dict(mode='instrument_relative')
    else:
        from echodzpro.readers.radar_reflex import read_radar
        profile=read_radar(path,cache_directory=tmp_path).profile
        reference='EPSG:32718';extra=dict(mode='airborne',delay_mode='stored_axis',delay_provenance='stored instrument axis')
    entry=Entry.create('radar-real',path,profile)
    track=build_scene([entry],{profile.source:reference},entry.id,max_points=512).tracks[0]
    result=prepare_radar_texture(profile,track,velocity_m_s=1.68e8,colors=_palette(),levels=(-1.,1.),
                                 max_vertices=1200,max_pixels=60000,**extra)
    pixels,uv,scale=decode_texture(result.texture,len(result.vertex_ids))
    assert pixels.size>len(result.vertex_ids) and np.isfinite(uv).all() and scale>0
    trace_grid=np.unique(result.curtain.trace_indices)
    sample_rows=np.linspace(0,profile.shape[0]-1,pixels.shape[0],dtype=int)
    sample_cols=np.linspace(trace_grid[0],trace_grid[-1],pixels.shape[1],dtype=int)
    expected_samples=profile.amplitudes[np.ix_(sample_rows,sample_cols)]
    expected_valid=profile.valid_mask[np.ix_(sample_rows,sample_cols)] & np.isfinite(expected_samples)
    assert np.all(~np.isfinite(pixels) | expected_valid)
    unsaturated=np.isfinite(pixels) & (np.abs(expected_samples)<=scale*65504.)
    np.testing.assert_allclose(pixels[unsaturated].astype(float)*scale,expected_samples[unsaturated],
                               rtol=.0006,atol=scale*1e-7)
    assert result.curtain.faces.size and np.isfinite(result.curtain.vertices[result.curtain.faces]).all()
    if kind=='gpr':
        expected=gpr_curtain(profile,track,velocity_m_s=1.68e8,reference_z_m=0.,
            vertical_reference='Instrument-relative equivalent distance; not physical depth or vertical datum',
            zero_ns=0.,offset_m=0.,max_vertices=1200)
    else:
        expected=airborne_curtain(profile,track,velocity_m_s=1.68e8,reference_z_m=0.,
            vertical_reference='Airborne signed instrumental equivalent distance; not physical depth, topography or vertical datum',
            delay_mode='stored_axis',delay_provenance='stored instrument axis',max_vertices=1200)
        # Header delay is an explicit hypothesis; comparing its geometry does
        # not establish that the field is a topographic correction.
        with pytest.raises(SceneError,match='non-affine'):
            prepare_radar_texture(profile,track,velocity_m_s=1.68e8,colors=_palette(),levels=(-1.,1.),
                max_vertices=1200,max_pixels=60000,mode='airborne',delay_mode='add_header_delay',
                delay_provenance='test hypothesis; not established')
        from echodzpro.readers.radar_reflex import trace_geometry
        headers=np.frombuffer(profile.trace_headers,dtype=np.uint8).reshape(-1,154)
        delays=trace_geometry(headers)['delay_ns'];valid=profile.coordinates.horizontal_valid
        candidates=np.flatnonzero((np.diff(delays)!=0) & valid[:-1] & valid[1:])
        assert candidates.size
        i=int(candidates[0]);p=profile.take_traces(np.arange(i,i+2))
        e=Entry.create('airborne-adjacent',path,p)
        tr=build_scene([e],{p.source:reference},e.id,max_points=2).tracks[0]
        shifted=prepare_radar_texture(p,tr,velocity_m_s=1.68e8,colors=_palette(),levels=(-1.,1.),
            max_vertices=8000,max_pixels=10000,mode='airborne',delay_mode='add_header_delay',
            delay_provenance='test hypothesis; not established')
        explicit=airborne_curtain(p,tr,velocity_m_s=1.68e8,reference_z_m=0.,
            vertical_reference='Airborne signed instrumental equivalent distance; not physical depth, topography or vertical datum',
            delay_mode='add_header_delay',delay_provenance='test hypothesis; not established',max_vertices=8000)
        np.testing.assert_array_equal(shifted.curtain.vertices,explicit.vertices)
        np.testing.assert_array_equal(shifted.curtain.faces,explicit.faces)
    np.testing.assert_array_equal(result.curtain.vertices,expected.vertices)
    np.testing.assert_array_equal(result.curtain.faces,expected.faces)
    assert _digest(path)==before
    if companion is not None:assert _digest(companion)==companion_before
