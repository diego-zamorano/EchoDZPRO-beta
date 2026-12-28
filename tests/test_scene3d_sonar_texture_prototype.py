"""Unit checks of the isolated, disabled native-uint16 sonar texture prototype."""
from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.domain.profile import Modality,PingDepth
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.sonar_curtain import sonar_curtain
from echodzpro.scene3d.sonar_texture_prototype import prepare_sonar_texture,decode_sonar_texture


def sample():
    ns,nt=20,30;source=object()
    data=np.arange(ns*nt,dtype=np.uint16).reshape(ns,nt)
    data[-1,-1]=65535
    mask=np.ones((ns,nt),dtype=bool);mask[10,15]=False
    nav=np.ones(nt,dtype=bool);nav[5]=False
    start=np.linspace(0,1,nt);end=start+12;start[10]=np.nan;end[10]=np.nan
    counts=np.full(nt,ns);counts[20]=10
    profile=SimpleNamespace(source=source,modality=Modality.TRADITIONAL,shape=data.shape,
        amplitudes=data,amplitude_unit='unsigned 16-bit counts',valid_mask=mask,
        ping_depth=PingDepth(start,end,counts,np.full(nt,3.)),
        coordinates=SimpleNamespace(horizontal_valid=nav))
    track=SimpleNamespace(source=source,name='sample',positions=np.arange(nt),
        points=np.column_stack((np.arange(nt),np.zeros(nt),np.zeros(nt))),segments=((0,nt),))
    curtain=sonar_curtain(profile,track,reference_z_m=0,vertical_reference='relative',max_vertices=ns*nt)
    ids=np.unique(curtain.faces)
    return profile,track,curtain,ids


def test_native_sonar_texture_preserves_u16_and_masks_each_ping():
    profile,track,curtain,ids=sample()
    original=profile.amplitudes.copy();original_mask=profile.valid_mask.copy()
    texture=prepare_sonar_texture(profile,curtain,ids,track=track,max_pixels=600)
    values,valid,uv=decode_sonar_texture(texture,len(ids))
    np.testing.assert_array_equal(values,original)
    assert uv.shape==(len(ids),2)
    assert valid.any() and not valid.all()
    assert not valid[10,15]  # invalid sample inside footprint
    assert not valid[:,5].any()  # invalid GPS
    assert not valid[:,10].any()  # invalid range geometry
    assert not valid[10:,20].any()  # per-ping sample count is only ten
    ns,nt=profile.shape
    expected=np.zeros((ns,nt),dtype=bool)
    for i in range(ns):
        r0=max(0,i-1);r1=min(ns,i+2)
        for j in range(nt):
            c0=max(0,j-1);c1=min(nt,j+2);sl=slice(c0,c1)
            expected[i,j]=(profile.valid_mask[r0:r1,sl].all()
                and profile.coordinates.horizontal_valid[sl].all()
                and np.isfinite(profile.ping_depth.start[sl]).all()
                and np.isfinite(profile.ping_depth.end[sl]).all()
                and (profile.ping_depth.counts[sl]>=r1).all())
    np.testing.assert_array_equal(valid,expected)
    np.testing.assert_array_equal(profile.amplitudes,original)
    np.testing.assert_array_equal(profile.valid_mask,original_mask)


def test_sonar_texture_refuses_unvalidated_or_processed_data():
    profile,track,curtain,ids=sample()
    profile.amplitude_unit='raw 3-byte groups (unvalidated sample layout)'
    with pytest.raises(SceneError,match='16-bit'):
        prepare_sonar_texture(profile,curtain,ids,track=track,max_pixels=600)
    profile.amplitude_unit='unsigned 16-bit counts'
    with pytest.raises(SceneError,match='processed'):
        prepare_sonar_texture(profile,curtain,ids,track=track,max_pixels=600,
                              processing=SimpleNamespace(layers=[SimpleNamespace(visible=True)]))


def test_sonar_texture_decoder_rejects_malformed_payload():
    profile,track,curtain,ids=sample()
    texture=prepare_sonar_texture(profile,curtain,ids,track=track,max_pixels=600)
    for key,value in [('width',999999),('validity','not-base64!'),('uv',[[float('nan'),0]])]:
        corrupted=dict(texture);corrupted[key]=value
        with pytest.raises(SceneError):decode_sonar_texture(corrupted,len(ids))


def test_long_texture_rejects_before_scanning(monkeypatch):
    import echodzpro.scene3d.sonar_texture_prototype as prototype
    ns,nt=2048,103534
    profile=SimpleNamespace(amplitudes=np.broadcast_to(np.uint16(1),(ns,nt)),
        amplitude_unit='unsigned 16-bit counts',shape=(ns,nt),ping_depth=object(),coordinates=object())
    traces=np.tile(np.arange(nt,dtype=np.int32),2)
    curtain=SimpleNamespace(trace_indices=traces,vertices=np.empty((len(traces),0)))
    def no_scan(*args,**kwargs):pytest.fail('Budget must reject before inspecting any samples')
    monkeypatch.setattr(prototype,'conservative_texture_mask',no_scan)
    with pytest.raises(SceneError,match='work budget'):
        prototype.prepare_sonar_texture(profile,curtain,np.array([0]),track=object())


def test_sonar_detail_texture_renders_native_values_and_mask():
    pytest.importorskip('vtkmodules')
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.sonar_curtain import prepare_sonar_curtain
    from echodzpro.scene3d.curtain_render import build_curtain_actor
    from echodzpro.ui.palettes import palette
    profile,track,_,_=sample()
    item=prepare_sonar_curtain(profile,track,reference_z_m=0,vertical_reference='relative',
                               max_vertices=profile.shape[0]*profile.shape[1],detail_texture=True)
    assert item['texture']['format']=='sonar_u16_v1'
    samples,valid,_=decode_sonar_texture(item['texture'],len(item['vertices']))
    lut=palette('Thermal')
    actor=build_curtain_actor(SimpleNamespace(**item),palette='sonar',levels=(0,65535),lut_rgb=lut)
    assert actor.GetTexture() is not None and not actor.GetMapper().GetScalarVisibility()
    colors=vtk_to_numpy(actor.GetTexture().GetInput().GetPointData().GetScalars()).reshape(*samples.shape,4)
    np.testing.assert_array_equal(colors[:,:,3],valid.astype(np.uint8)*255)
    i,j=np.argwhere(valid)[0]
    idx=round(int(samples[i,j])/65535*(len(lut)-1))
    np.testing.assert_array_equal(colors[i,j,:3],lut[idx])


def test_sonar_detail_fallback_preserves_mesh(monkeypatch):
    import echodzpro.scene3d.sonar_texture_prototype as module
    from echodzpro.scene3d.sonar_curtain import prepare_sonar_curtain
    profile,track,_,_=sample()
    def unsupported(*args,**kwargs):raise SceneError('unsupported format')
    monkeypatch.setattr(module,'prepare_sonar_texture',unsupported)
    item=prepare_sonar_curtain(profile,track,reference_z_m=0,vertical_reference='relative',
                               max_vertices=profile.shape[0]*profile.shape[1],detail_texture=True)
    assert 'texture' not in item and 'unsupported format' in item['texture_note']
    assert len(item['faces'])>0


def test_only_selected_original_sonar_has_texture_and_scene_validates():
    from echodzpro.domain import Axis,NativeCoordinates,Profile,SourceIdentity
    from echodzpro.projects import Entry
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import validate_payload
    from echodzpro.ui.palettes import palette
    template,_,_,_=sample();ns,nt=template.shape
    valid=template.valid_mask.copy()
    for j,count in enumerate(template.ping_depth.counts):valid[count:,j]=False
    entries=[]
    for ch in ('a','b'):
        source=SourceIdentity(ch*64,'rsd:0:1')
        coords=NativeCoordinates(-73+np.arange(nt)*.00001,np.full(nt,-50.),x_unit='deg',y_unit='deg')
        p=Profile(source=source,modality='Traditional',amplitudes=template.amplitudes,
                  valid_mask=valid,record_ids=np.arange(nt),amplitude_unit=template.amplitude_unit,
                  ping_depth=template.ping_depth,sample_axes=[Axis('depth',np.arange(ns),'m')],coordinates=coords)
        entries.append(Entry.create(ch,ch+'.rsd',p))
    refs={entry.profile.source:'EPSG:4326' for entry in entries}
    colors=palette('Thermal').tolist()
    options={entry.id:('Thermal',colors,None,0.,1.) for entry in entries}
    payload=_payload(entries,refs,entries[0].id,sonar_options=options)
    validate_payload(payload)
    curtains={item['entry_id']:item for item in payload['curtains']}
    assert len(curtains)==2 and 'texture' in curtains[entries[0].id]
    assert 'texture' not in curtains[entries[1].id]
