from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.radar_curtain import airborne_curtain, gpr_curtain


def test_gpr_depth_and_mask_are_preserved():
    values=np.ones((4,3)); values[1,1]=np.nan
    source=SourceIdentity('b'*64,'radar')
    p=Profile(source=source,modality='GPR',amplitudes=values,record_ids=np.arange(3),
              amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(4.),'ns')],
              coordinates=NativeCoordinates(np.arange(3.),np.zeros(3),x_unit='m',y_unit='m'))
    track=SimpleNamespace(source=source,positions=np.arange(3),points=np.column_stack((np.arange(3.),np.zeros((3,2)))),segments=((0,3),))
    c=gpr_curtain(p,track,velocity_m_s=1.68e8,reference_z_m=0,vertical_reference='relative',zero_ns=0,offset_m=0)
    assert c.vertices[-1,2]==pytest.approx(-.252)
    assert len(c.faces)==4
    with pytest.raises(SceneError,match='ground radar'):
        gpr_curtain(SimpleNamespace(modality='Airborne radar'),track,velocity_m_s=1.68e8,reference_z_m=0,vertical_reference='relative',zero_ns=0,offset_m=0)


def test_gpr_requires_time_zero_and_applies_bistatic_offset():
    from echodzpro.ui.radar_display import RadarDisplay
    source=SourceIdentity('e'*64,'radar')
    p=Profile(source=source,modality='GPR',amplitudes=np.ones((5,2)),record_ids=np.arange(2),
        amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(5.)*10,'ns')],
        coordinates=NativeCoordinates(np.arange(2.),np.zeros(2),x_unit='m',y_unit='m'))
    track=SimpleNamespace(source=source,positions=np.arange(2),points=np.column_stack((np.arange(2.),np.zeros((2,2)))),segments=((0,2),))
    args=dict(velocity_m_s=1.68e8,reference_z_m=0,vertical_reference='relative',offset_m=1.)
    with pytest.raises(SceneError,match='time zero'):
        gpr_curtain(p,track,zero_ns=None,**args)
    result=gpr_curtain(p,track,zero_ns=5.,**args)
    expected=RadarDisplay(zero_ns=5.,velocity=.168,offset_m=1.).depth(np.arange(5.)*10)
    np.testing.assert_allclose(result.vertices[:,2].reshape(5,2)[:,0],-expected,equal_nan=True)
    assert np.all(np.isfinite(result.vertices[result.faces]))


def test_airborne_delay_requires_explicit_interpretation_and_shifts_each_trace():
    import struct
    source=SourceIdentity('c'*64,'air:reflex:99')
    headers=bytearray(154*3)
    for j,delay in enumerate((0.,10.,20.)):
        struct.pack_into('<f',headers,j*154+34,delay)
    p=Profile(source=source,modality='Airborne radar',amplitudes=np.ones((4,3)),
        record_ids=np.arange(3),amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(4.),'ns')],
        coordinates=NativeCoordinates(np.arange(3.),np.zeros(3),x_unit='m',y_unit='m'),
        trace_headers=bytes(headers),companion_sha256='d'*64)
    track=SimpleNamespace(source=source,positions=np.arange(3),points=np.column_stack((np.arange(3.),np.zeros((3,2)))),segments=((0,3),))
    kw=dict(velocity_m_s=1e8,reference_z_m=0,vertical_reference='relative',delay_provenance='operator interpretation')
    c=airborne_curtain(p,track,delay_mode='add_header_delay',**kw)
    np.testing.assert_allclose(c.vertices[:3,2],[0.,-.5,-1.])
    plain=airborne_curtain(p,track,delay_mode='stored_axis',**kw)
    np.testing.assert_allclose(plain.vertices[:3,2],0.)
    with pytest.raises(SceneError,match='interpretation'):
        airborne_curtain(p,track,delay_mode='guess',**kw)


def test_gpr_payload_distinguishes_instrumental_equivalent_from_depth():
    import json
    from echodzpro.scene3d.radar_curtain_payload import prepare_gpr_curtain
    source=SourceIdentity('f'*64,'radar')
    p=Profile(source=source,modality='GPR',amplitudes=np.ones((5,2)),record_ids=np.arange(2),
        amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(5.)*10,'ns')],
        coordinates=NativeCoordinates(np.arange(2.),np.zeros(2),x_unit='m',y_unit='m'))
    track=SimpleNamespace(name='radar',source=source,positions=np.arange(2),points=np.column_stack((np.arange(2.),np.zeros((2,2)))),segments=((0,2),))
    instrument=prepare_gpr_curtain(p,track,velocity_m_s=1.68e8,zero_ns=None,offset_m=0.,mode='instrument_relative')
    assert 'not physical depth' in instrument['vertical_reference'] and instrument['zero_ns'] is None
    json.dumps(instrument,allow_nan=False)
    physical=prepare_gpr_curtain(p,track,velocity_m_s=1.68e8,zero_ns=5.,offset_m=1.,mode='physical')
    assert physical['zero_ns']==5 and physical['offset_m']==1
    with pytest.raises(SceneError,match='zero offset'):
        prepare_gpr_curtain(p,track,velocity_m_s=1.68e8,zero_ns=None,offset_m=1.,mode='instrument_relative')


def test_airborne_signed_times_are_preserved_in_both_modes():
    import struct
    source=SourceIdentity('a'*64,'air:reflex:99')
    headers=bytearray(154*2)
    for j,delay in enumerate((-3.,2.)):
        struct.pack_into('<f',headers,j*154+34,delay)
    p=Profile(source=source,modality='Airborne radar',amplitudes=np.ones((3,2)),record_ids=np.arange(2),
        amplitude_unit='raw',sample_axes=[Axis('two_way_time',[-10.,0.,10.],'ns')],
        coordinates=NativeCoordinates(np.arange(2.),np.zeros(2),x_unit='m',y_unit='m'),
        trace_headers=bytes(headers),companion_sha256='d'*64)
    track=SimpleNamespace(source=source,positions=np.arange(2),points=np.column_stack((np.arange(2.),np.zeros((2,2)))),segments=((0,2),))
    kw=dict(velocity_m_s=1e8,reference_z_m=0,vertical_reference='signed equivalent time; not depth',delay_provenance='test hypothesis')
    plain=airborne_curtain(p,track,delay_mode='stored_axis',**kw)
    adjusted=airborne_curtain(p,track,delay_mode='add_header_delay',**kw)
    np.testing.assert_allclose(plain.vertices[:2,2],[.5,.5])
    np.testing.assert_allclose(adjusted.vertices[:2,2],[.65,.4])
    assert len(plain.faces)==len(adjusted.faces)==4
    from echodzpro.scene3d.radar_curtain_payload import prepare_airborne_curtain
    track.name='Air'
    item=prepare_airborne_curtain(p,track,velocity_m_s=1e8)
    assert item['delay_mode']=='stored_axis' and 'not physical depth' in item['vertical_reference']
    assert max(v[2] for v in item['vertices'])==pytest.approx(.5)
    with pytest.raises(SceneError,match='Document'):
        prepare_airborne_curtain(p,track,velocity_m_s=1e8,delay_mode='add_header_delay')
    shifted=prepare_airborne_curtain(p,track,velocity_m_s=1e8,delay_mode='add_header_delay',delay_provenance='test hypothesis')
    assert max(v[2] for v in shifted['vertices'])==pytest.approx(.65)
