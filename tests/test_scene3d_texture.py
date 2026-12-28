"""High-detail display texture stays bounded and never alters source geometry."""
from types import SimpleNamespace
import copy
import os
import numpy as np
import pytest
from echodzpro.domain import Axis, Profile, SourceIdentity, NativeCoordinates
from echodzpro.scene3d.curtain_payload import prepare_curtain
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.texture_payload import decode_texture


def fixture():
    source=SourceIdentity('c'*64,'texture')
    values=np.arange(40*40,dtype=np.float32).reshape(40,40)-800
    values[5,5]=np.nan
    x=np.arange(40,dtype=float);x[30]=np.nan
    profile=Profile(source=source,modality='Seismics',amplitudes=values,record_ids=np.arange(40),
        amplitude_unit='raw',coordinates=NativeCoordinates(x,np.zeros(40),x_unit='m',y_unit='m'),
        sample_axes=[Axis('two_way_time',np.arange(40),'ms')])
    track=SimpleNamespace(source=source,name='line.txt',positions=np.arange(40),
        points=np.column_stack((np.arange(40),np.zeros((40,2)))),segments=((0,40),))
    return profile,track


def test_texture_uses_more_samples_than_mesh_preserves_gaps_and_source():
    profile,track=fixture();before=profile.amplitudes.copy()
    common=dict(velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_vertices=25)
    plain=prepare_curtain(profile,track,**common)
    detail=prepare_curtain(profile,track,max_texture_pixels=1600,**common)
    assert detail['vertices']==plain['vertices'] and detail['faces']==plain['faces']
    texture=detail['texture']; pixels,uv,scale=decode_texture(texture,len(detail['vertices']))
    assert pixels.shape==(40,40) and pixels.size>len(detail['vertices'])
    assert np.isnan(pixels[5,5]) and np.isfinite(pixels).sum()<1599
    assert np.isnan(pixels[:,30]).all() and 'conservatively' in detail['texture_note']
    assert uv.shape==(len(detail['vertices']),2) and np.isfinite(uv).all()
    recovered=float(pixels[0,0])*scale
    assert recovered==pytest.approx(profile.amplitudes[0,0],rel=.0005)
    np.testing.assert_array_equal(profile.amplitudes,before)


def test_bad_texture_is_rejected_without_unbounded_decompression():
    profile,track=fixture()
    item=prepare_curtain(profile,track,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_vertices=25,max_texture_pixels=1600)
    texture=item['texture']
    for patch in ({'width':10000000}, {'data':'invalid!'},{'scale':float('nan')}, {'uv':[[2.,0.]]*len(item['vertices'])}):
        broken=copy.copy(texture);broken.update(patch)
        with pytest.raises(SceneError,match='Invalid or oversized'):decode_texture(broken,len(item['vertices']))


def test_texture_does_not_borrow_colour_from_a_missing_gps_trace():
    source=SourceIdentity('d'*64,'gap')
    values=np.ones((40,100));values[:,50]=100.;values[:,51:]=2.
    x=np.arange(100,dtype=float);x[50]=np.nan
    profile=Profile(source=source,modality='Seismics',amplitudes=values,record_ids=np.arange(100),
        amplitude_unit='raw',coordinates=NativeCoordinates(x,np.zeros(100),x_unit='m',y_unit='m'),
        sample_axes=[Axis('two_way_time',np.arange(40),'ms')])
    track=SimpleNamespace(source=source,name='gap',positions=np.arange(100),
        points=np.column_stack((np.arange(100),np.zeros((100,2)))),segments=((0,100),))
    item=prepare_curtain(profile,track,velocity_m_s=1500,reference_z_m=0,
        vertical_reference='relative',max_vertices=400,max_texture_pixels=640)
    pixels,_,_=decode_texture(item['texture'],len(item['vertices']))
    assert pixels.shape[1]==40 and np.isnan(pixels[:,20]).all()
    assert item['texture']['conservative_masked']>0 and 'conservatively' in item['texture_note']


def test_texture_is_omitted_when_sample_index_is_not_affine_in_depth():
    profile,track=fixture()
    kwargs=dict(velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',
                max_vertices=100,max_texture_pixels=1600)
    two_velocity=prepare_curtain(profile,track,bottom_ms=np.full(40,10.),
        sediment_velocity_m_s=2000,bottom_horizon_id=1,**kwargs)
    assert 'texture' not in two_velocity and 'Two-velocity' in two_velocity['texture_note']
    times=np.arange(40,dtype=float);times[20:]+=0.25
    irregular=Profile(source=profile.source,modality='Seismics',amplitudes=profile.amplitudes,
        record_ids=profile.record_ids,amplitude_unit='raw',coordinates=profile.coordinates,
        sample_axes=[Axis('two_way_time',times,'ms')])
    result=prepare_curtain(irregular,track,**kwargs)
    assert 'texture' not in result and 'uniform time' in result['texture_note']
    tiny_times=np.arange(40,dtype=float)*1e-20;tiny_times[20:]+=0.25e-20
    tiny=Profile(source=profile.source,modality='Seismics',amplitudes=profile.amplitudes,
        record_ids=profile.record_ids,amplitude_unit='raw',coordinates=profile.coordinates,
        sample_axes=[Axis('two_way_time',tiny_times,'ms')])
    result=prepare_curtain(tiny,track,**kwargs)
    assert 'texture' not in result and 'uniform time' in result['texture_note']


def test_texture_renderer_uses_palette_and_polarity_without_changing_scalar_values():
    pytest.importorskip('vtkmodules')
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.curtain_render import build_curtain_actor
    profile,track=fixture()
    item=prepare_curtain(profile,track,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_vertices=25,max_texture_pixels=1600)
    item.update(colors=[[0,0,255],[255,255,255],[255,0,0]],display_levels=[-800.,800.],display_reversed=False)
    c=SimpleNamespace(**item); actor=build_curtain_actor(c,clip=800.)
    assert actor.GetTexture() and actor.GetMapper().GetInput().GetPointData().GetTCoords()
    assert not actor.GetMapper().GetScalarVisibility()
    rgba=vtk_to_numpy(actor.GetTexture().GetInput().GetPointData().GetScalars()).reshape(40,40,4)
    assert rgba[5,5,3]==0 and rgba[0,0,2]>rgba[0,0,0]
    c.display_reversed=True;reversed_actor=build_curtain_actor(c,clip=800.)
    reversed_rgba=vtk_to_numpy(reversed_actor.GetTexture().GetInput().GetPointData().GetScalars()).reshape(40,40,4)
    assert reversed_rgba[0,0,0]>reversed_rgba[0,0,2]
    np.testing.assert_array_equal(vtk_to_numpy(actor.GetMapper().GetInput().GetPointData().GetScalars()),item['amplitudes'])


def test_textured_scene_archive_roundtrip_preserves_uv_rgba_and_transparency(tmp_path):
    pytest.importorskip('vtkmodules')
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.curtain_render import build_curtain_actor
    from echodzpro.scene3d.texture_payload import extract_actor_texture
    from echodzpro.scene3d.export_scene import export_scene
    from echodzpro.scene3d.import_scene import load_scene
    profile,track=fixture()
    item=prepare_curtain(profile,track,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_vertices=25,max_texture_pixels=1600)
    item.update(colors=[[0,0,255],[255,255,255],[255,0,0]],display_levels=[-800.,800.],display_reversed=False)
    actor=build_curtain_actor(SimpleNamespace(**item),clip=800.)
    data=actor.GetMapper().GetInput(); texture=extract_actor_texture(actor)
    scene=[dict(data=data,name='line.txt',group='Seismic curtains',vertical_reference='relative',
        provenance='display texture; source unchanged',texture=texture)]
    target=tmp_path/'texture_scene.zip'
    export_scene(scene,target,horizontal_reference='local',camera={'test':True})
    manifest,parts=load_scene(target)
    meta,restored=parts[0]
    assert manifest['layers'][0]['texture']['width']==40
    assert meta['_texture_rgba']==texture['rgba']
    rgba=np.frombuffer(meta['_texture_rgba'],dtype=np.uint8).reshape(40,40,4)
    assert rgba[5,5,3]==0 and rgba[0,0,2]>rgba[0,0,0]
    np.testing.assert_allclose(vtk_to_numpy(restored.GetPointData().GetTCoords()),
                               vtk_to_numpy(data.GetPointData().GetTCoords()))
    np.testing.assert_array_equal(vtk_to_numpy(restored.GetPointData().GetScalars()),
                                  vtk_to_numpy(data.GetPointData().GetScalars()))


def test_textured_archive_rejects_tampering_and_declared_texture_bombs(tmp_path):
    pytest.importorskip('vtkmodules')
    import json
    from zipfile import ZipFile,ZIP_DEFLATED
    from echodzpro.scene3d.curtain_render import build_curtain_actor
    from echodzpro.scene3d.texture_payload import extract_actor_texture
    from echodzpro.scene3d.export_scene import export_scene
    from echodzpro.scene3d.import_scene import load_scene
    profile,track=fixture()
    item=prepare_curtain(profile,track,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_vertices=25,max_texture_pixels=1600)
    actor=build_curtain_actor(SimpleNamespace(**item),clip=800.)
    scene=[dict(data=actor.GetMapper().GetInput(),name='line',group='seismic',vertical_reference='relative',
        provenance='display',texture=extract_actor_texture(actor))]
    original=tmp_path/'original.zip';export_scene(scene,original,horizontal_reference='local',camera={})
    with ZipFile(original) as archive:
        contents={name:archive.read(name) for name in archive.namelist()}
    texture_name='textures/0001.rgba'
    altered=dict(contents);altered[texture_name]=bytes(len(contents[texture_name]))
    target=tmp_path/'tampered.zip'
    with ZipFile(target,'w',ZIP_DEFLATED) as archive:
        for name,data in altered.items():archive.writestr(name,data)
    with pytest.raises(SceneError,match='checksum'):load_scene(target)
    manifest=json.loads(contents['manifest.json']);manifest['layers'][0]['texture']['width']=10**9
    altered=dict(contents);altered['manifest.json']=json.dumps(manifest).encode()
    target=tmp_path/'bomb.zip'
    with ZipFile(target,'w',ZIP_DEFLATED) as archive:
        for name,data in altered.items():archive.writestr(name,data)
    with pytest.raises(SceneError,match='oversized'):load_scene(target)




def test_texture_preserves_contrast_with_extreme_outlier_and_asymmetric_levels():
    pytest.importorskip('vtkmodules')
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.curtain_render import build_curtain_actor
    profile,track=fixture()
    values=np.linspace(-1.,3.,1600).reshape(40,40);values[2,2]=1e12;values[5,5]=np.nan
    profile=Profile(source=profile.source,modality='Seismics',amplitudes=values,record_ids=np.arange(40),
        amplitude_unit='raw',coordinates=NativeCoordinates(np.arange(40),np.zeros(40),x_unit='m',y_unit='m'),
        sample_axes=[Axis('two_way_time',np.arange(40),'ms')])
    item=prepare_curtain(profile,track,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_vertices=25,max_texture_pixels=1600)
    tex=item['texture'];pixels,_,scale=decode_texture(tex,len(item['vertices']))
    assert tex['saturated']==1 and 'saturated' in item['texture_note']
    for row,col in ((0,0),(10,10),(20,20),(35,35)):
        assert float(pixels[row,col])*scale==pytest.approx(values[row,col],rel=.0006,abs=1e-8)
    item.update(colors=[[0,0,255],[255,255,255],[255,0,0]],display_levels=[-1.,3.])
    actor=build_curtain_actor(SimpleNamespace(**item),clip=item['source_clip'])
    rgba=vtk_to_numpy(actor.GetTexture().GetInput().GetPointData().GetScalars()).reshape(40,40,4)
    assert tuple(rgba[0,0,:3])==(0,0,255) and tuple(rgba[39,39,:3])==(255,0,0)
    assert tuple(rgba[2,2,:3])==(255,0,0) and rgba[5,5,3]==0


def test_texture_preserves_very_small_and_sparse_nonzero_values():
    profile,track=fixture()
    values=np.zeros((40,40),dtype=np.float64);values[10,10]=1e-300;values[20,20]=-2e-300
    profile=Profile(source=profile.source,modality='Seismics',amplitudes=values,record_ids=np.arange(40),
        amplitude_unit='raw',coordinates=NativeCoordinates(np.arange(40),np.zeros(40),x_unit='m',y_unit='m'),
        sample_axes=[Axis('two_way_time',np.arange(40),'ms')])
    item=prepare_curtain(profile,track,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_vertices=25,max_texture_pixels=1600)
    pixels,_,scale=decode_texture(item['texture'],len(item['vertices']))
    assert 0<scale<1e-299
    assert float(pixels[10,10])*scale==pytest.approx(1e-300,rel=.001,abs=0)
    assert float(pixels[20,20])*scale==pytest.approx(-2e-300,rel=.001,abs=0)
    assert np.isfinite(pixels).all()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_worker_clip_and_archive_reopen_preserve_texture(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    from test_scene3d_curtain_integration import scene_payload
    warnings=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    original=next(r for r in window._scene_layers if r[0].parent().text(0)=='Seismic curtains')
    assert original[1].GetTexture() is not None
    window._start_curtain_clip(original[0],(-4.,-1.))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    clipped=next(r for r in window._scene_layers if ' — Z [' in r[0].text(0))
    assert clipped[1].GetTexture() is original[1].GetTexture()
    assert clipped[1].GetMapper().GetInput().GetPointData().GetTCoords() is not None
    target=tmp_path/'scene.zip';window._start_scene_export(str(target))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings and target.is_file()
    manifest,parts=load_scene(target)
    meta,data=next((m,d) for m,d in parts if ' — Z [' in m['name'])
    expected=vtk_to_numpy(clipped[1].GetTexture().GetInput().GetPointData().GetScalars()).copy()
    np.testing.assert_array_equal(np.frombuffer(meta['_texture_rgba'],dtype=np.uint8).reshape(-1,4),expected)
    reopened=create_archive_window(manifest,parts);qtbot.addWidget(reopened);reopened.show();reopened._vtk_widget.Initialize()
    archive=next(r for r in reopened._archive_rows if ' — Z [' in r[0].text(0))
    assert archive[1].GetTexture() is not None
    np.testing.assert_array_equal(vtk_to_numpy(archive[1].GetTexture().GetInput().GetPointData().GetScalars()),expected)
    np.testing.assert_allclose(vtk_to_numpy(archive[1].GetMapper().GetInput().GetPointData().GetTCoords()),
        vtk_to_numpy(clipped[1].GetMapper().GetInput().GetPointData().GetTCoords()))
    reopened.close();window.close()

