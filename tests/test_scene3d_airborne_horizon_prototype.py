from dataclasses import replace
from types import SimpleNamespace
import json
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest

from echodzpro.airborne_surface import SurfaceReference
from echodzpro.domain import Axis, NativeCoordinates, Profile
from echodzpro.picking.catalog import Pick, PickingCatalog
from echodzpro.scene3d.airborne_horizon import prepare_airborne_horizon
from echodzpro.scene3d.geometry import SceneError, build_scene
from echodzpro.scene3d.radar_curtain import airborne_curtain
from test_scene3d_airborne_integration import airborne_entry


def fixture(values=(-10., 0., 10., 20.), max_points=64):
    entry=airborne_entry(); profile=entry.profile
    catalog=PickingCatalog(profile).edit(1, [(profile.key_at(i), Pick.for_profile(profile,value))
        for i,value in enumerate(values) if value is not None])
    track=build_scene([entry],{},entry.id,max_points=max_points).tracks[0]
    return profile,catalog,track


def test_three_modes_use_same_native_z_as_airborne_curtain():
    p,catalog,track=fixture()
    kw=dict(velocity_m_s=1e8,delay_provenance='operator-confirmed interpretation')
    ref=SurfaceReference([p.key_at(i) for i in (3,2,1,0)],[30.,20.,10.,0.])
    plain=prepare_airborne_horizon(catalog,1,track,delay_mode='stored_axis',**kw)
    delayed=prepare_airborne_horizon(catalog,1,track,delay_mode='add_header_delay',**kw)
    surface=prepare_airborne_horizon(catalog,1,track,delay_mode='add_header_delay',
        surface_reference=ref,surface_provenance='surface picks',**kw)
    np.testing.assert_allclose(np.asarray(plain['vertices'])[:,2],[.5,0.,-.5,-1.])
    np.testing.assert_allclose(np.asarray(delayed['vertices'])[:,2],[.5,-.5,-1.5,-2.5])
    np.testing.assert_allclose(np.asarray(surface['vertices'])[:,2],[.5,.5,.5,.5])
    assert plain['trace_indices']==[0,1,2,3] and plain['segments']==[[0,4]]
    assert 'not physical depth' in plain['vertical_reference'] and 'not elevation' in surface['vertical_reference']
    json.dumps(surface,allow_nan=False)
    for mode,item,surface_ns in [('stored_axis',plain,None),('add_header_delay',delayed,None),
                                 ('add_header_delay',surface,np.array([0.,10.,20.,30.]))]:
        curtain=airborne_curtain(p,track,velocity_m_s=1e8,reference_z_m=0.,vertical_reference='relative',
            delay_mode=mode,delay_provenance=kw['delay_provenance'],surface_ns=surface_ns)
        mesh=curtain.vertices.reshape(8,4,3)
        np.testing.assert_allclose(np.asarray(item['vertices'])[:,2],mesh[[1,2,3,4],np.arange(4),2])


def test_gaps_in_picks_and_surface_are_never_bridged_by_decimation():
    p,catalog,track=fixture(values=(-10.,None,10.,20.),max_points=2)
    kw=dict(velocity_m_s=1e8,delay_mode='stored_axis',delay_provenance='stored axis')
    result=prepare_airborne_horizon(catalog,1,track,**kw)
    assert result['trace_indices']==[0,3] and result['segments']==[[0,1],[1,2]]
    p,catalog,track=fixture(max_points=2)
    ref=SurfaceReference([p.key_at(i) for i in range(4)],[0.,np.nan,20.,30.])
    result=prepare_airborne_horizon(catalog,1,track,surface_reference=ref,surface_provenance='measured picks',**kw)
    assert result['segments']==[[0,1],[1,2]]


def test_incompatible_identity_and_missing_delay_or_provenance_are_rejected():
    p,catalog,track=fixture()
    kw=dict(velocity_m_s=1e8,delay_mode='stored_axis',delay_provenance='stored axis')
    with pytest.raises(SceneError,match='source'):
        prepare_airborne_horizon(catalog,1,replace(track,source=object()),**kw)
    with pytest.raises(SceneError,match='interpretation'):
        prepare_airborne_horizon(catalog,1,track,**{**kw,'delay_provenance':''})
    with pytest.raises(SceneError,match='velocity'):
        prepare_airborne_horizon(catalog,1,track,**{**kw,'velocity_m_s':0})
    ref=SurfaceReference([p.key_at(i) for i in range(4)],[0.,10.,20.,30.])
    with pytest.raises(SceneError,match='provenance'):
        prepare_airborne_horizon(catalog,1,track,surface_reference=ref,**kw)
    with pytest.raises(SceneError,match='budget'):
        prepare_airborne_horizon(catalog,1,track,max_work_bytes=1,**kw)


def test_invalid_track_segments_and_all_missing_picks_fail_closed():
    _,catalog,track=fixture(values=(None,None,None,None))
    kw=dict(velocity_m_s=1e8,delay_mode='stored_axis',delay_provenance='stored axis')
    with pytest.raises(SceneError,match='No valid'):
        prepare_airborne_horizon(catalog,1,track,**kw)
    with pytest.raises(SceneError,match='segments'):
        prepare_airborne_horizon(catalog,1,replace(track,segments=((0,1),(2,4))),**kw)


def test_ms_axis_and_nonsequential_record_ids_preserve_trace_identity():
    original,_,track=fixture()
    p=Profile(source=original.source,modality='Airborne radar',amplitudes=original.amplitudes,
        record_ids=np.array([19,42,80,101]),amplitude_unit='raw',
        sample_axes=[Axis('two_way_time',np.arange(-2,6,dtype=float)*1e-5,'ms')],
        coordinates=original.coordinates)
    catalog=PickingCatalog(p).edit(1,[(p.key_at(0),Pick.for_profile(p,-10.)),
                                      (p.key_at(3),Pick.for_profile(p,20.))])
    result=prepare_airborne_horizon(catalog,1,track,velocity_m_s=1e8,
        delay_mode='stored_axis',delay_provenance='stored ms axis')
    assert result['trace_indices']==[0,3] and result['segments']==[[0,1],[1,2]]
    np.testing.assert_allclose(np.asarray(result['vertices'])[:,2],[.5,-1.])
    with pytest.raises(SceneError,match='headers'):
        prepare_airborne_horizon(catalog,1,track,velocity_m_s=1e8,
            delay_mode='add_header_delay',delay_provenance='test')


def test_missing_navigation_at_omitted_trace_breaks_segment():
    original,_,track=fixture(max_points=2)
    p=Profile(source=original.source,modality='Airborne radar',amplitudes=original.amplitudes,
        record_ids=original.record_ids,amplitude_unit='raw',sample_axes=original.sample_axes,
        coordinates=NativeCoordinates([0.,np.nan,2.,3.],[0.,0.,0.,0.],x_unit='m',y_unit='m'))
    catalog=PickingCatalog(p).edit(1,[(p.key_at(i),Pick.for_profile(p,float(i)*10-10)) for i in range(4)])
    result=prepare_airborne_horizon(catalog,1,track,velocity_m_s=1e8,
        delay_mode='stored_axis',delay_provenance='stored axis')
    assert result['segments']==[[0,1],[1,2]]


@pytest.mark.skipif(not os.getenv('ECHODZPRO_AIR_T'),reason='Explicit real airborne profile required')
def test_real_cipreses_picks_compare_to_curtain_and_leave_sources_intact():
    from echodzpro.projects import Entry
    from echodzpro.readers.radar_reflex import read_radar
    path=Path(os.environ['ECHODZPRO_AIR_T']); sources=(path,path.with_suffix('.99R'))
    def digest(source):
        with source.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(source) for source in sources]
    p=read_radar(path).profile.take_traces(np.arange(32))
    entry=Entry.create('airborne test',path,p)
    track=build_scene([entry],{p.source:'EPSG:32718'},entry.id,max_points=32).tracks[0]
    row=next(i for i in range(p.shape[0]) if np.all(p.valid_mask[i,track.positions]))
    axis=p.sample_axes[0]
    factor={'s':1e9,'ms':1e6,'us':1e3,'ns':1.}[axis.unit]
    pick_ns=float(axis.values[row])*factor
    catalog=PickingCatalog(p).edit(1,[(p.key_at(int(i)),Pick.for_profile(p,pick_ns)) for i in track.positions])
    out=prepare_airborne_horizon(catalog,1,track,velocity_m_s=1.68e8,
        delay_mode='add_header_delay',delay_provenance='test hypothesis')
    from echodzpro.readers.radar_reflex import trace_geometry
    headers=np.frombuffer(p.trace_headers,dtype=np.uint8).reshape(-1,154)
    delays=trace_geometry(headers)['delay_ns'].astype(np.float64)
    expected=-(pick_ns+delays[np.asarray(out['trace_indices'])])*.084
    np.testing.assert_allclose(np.asarray(out['vertices'])[:,2],expected,rtol=1e-12,atol=1e-9)
    assert before==[digest(source) for source in sources]
