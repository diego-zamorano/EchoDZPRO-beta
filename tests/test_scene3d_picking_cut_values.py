from dataclasses import replace
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest

from echodzpro.airborne_surface import SurfaceReference
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.domain.profile import PingDepth
from echodzpro.picking.catalog import Pick
from echodzpro.projects.model import Entry
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.picking_cut_values import prepare_cut_picking,view_token
from test_scene3d_airborne_integration import airborne_entry


def make_entry(modality):
    sonar=modality in ('Traditional','ClearVu')
    radar=modality=='GPR'
    axis=Axis('depth' if sonar else 'two_way_time',np.arange(5.)*(2 if sonar or not radar else 10),
              'm' if sonar else 'ns' if radar else 'ms')
    ping=PingDepth([0.,0.,0.,0.],[8.,8.,8.,8.],[5,5,5,5],[np.nan]*4) if sonar else None
    p=Profile(source=SourceIdentity(('a' if sonar else 'b' if radar else 'c')*64,'test'),
        modality=modality,amplitudes=np.ones((5,4)),record_ids=[11,20,33,47],amplitude_unit='raw',
        sample_axes=[axis],coordinates=NativeCoordinates([0.,1.,2.,3.],[0.,0.,0.,0.],x_unit='m',y_unit='m'),
        ping_depth=ping)
    e=Entry.create('file','test.dat',p)
    values=[2.,4.,None,8.] if not radar else [10.,20.,None,40.]
    updates=[(p.key_at(i),Pick.for_profile(p,value)) for i,value in enumerate(values) if value is not None]
    c=e.catalog.edit_bottom(updates) if sonar else e.catalog.edit(1,updates)
    return replace(e,catalog=c)


def prepare(e,**kwargs):
    return prepare_cut_picking(e,1,expected_entry_id=e.id,expected_view_token=view_token(e.profile),**kwargs)


def test_seismic_two_velocity_is_trace_local_and_preserves_missing_picks():
    e=make_entry('Seismics');p=e.profile
    c=e.catalog.add('Bottom').edit(2,[(p.key_at(i),Pick.for_profile(p,4.)) for i in range(4)])
    e=replace(e,catalog=c)
    plain=prepare(e,velocity_m_s=1500.)
    two=prepare(e,velocity_m_s=1500.,bottom_horizon_id=2,sediment_velocity_m_s=2000.)
    np.testing.assert_allclose(plain.z,[-1.5,-3.,np.nan,-6.],equal_nan=True)
    np.testing.assert_allclose(two.z,[-1.5,-3.,np.nan,-7.],equal_nan=True)
    assert tuple(two.record_ids)==(11,20,33,47) and two.horizon_revision==c.get(1).data_revision
    assert dict(two.conversion)['bottom_revision']==c.get(2).data_revision
    with pytest.raises(ValueError):two.z[0]=99
    with pytest.raises(SceneError,match='Two-velocity'):
        prepare(e,velocity_m_s=1500.,bottom_horizon_id=2)


def test_missing_bottom_and_navigation_remain_nan():
    original=make_entry('Seismics').profile
    p=Profile(source=original.source,modality='Seismics',amplitudes=original.amplitudes,
        record_ids=original.record_ids,amplitude_unit='raw',sample_axes=original.sample_axes,
        coordinates=NativeCoordinates([0.,1.,2.,np.nan],[0.,0.,0.,0.],x_unit='m',y_unit='m'))
    e=Entry.create('file','test.dat',p)
    c=e.catalog.edit(1,[(p.key_at(i),Pick.for_profile(p,4.)) for i in range(4)]).add('Bottom')
    c=c.edit(2,[(p.key_at(i),Pick.for_profile(p,2.)) for i in (0,2,3)])
    out=prepare(replace(e,catalog=c),velocity_m_s=1500.,bottom_horizon_id=2,sediment_velocity_m_s=2000.)
    np.testing.assert_allclose(out.z,[-3.5,np.nan,-3.5,np.nan],equal_nan=True)


@pytest.mark.parametrize('modality',['Traditional','ClearVu'])
def test_sonar_range_is_retained_without_depth_inference(modality):
    e=make_entry(modality);out=prepare(e)
    np.testing.assert_allclose(out.z,[-2.,-4.,np.nan,-8.],equal_nan=True)
    assert 'not verified physical depth' in out.reference


def test_gpr_instrumental_and_bistatic_physical_conversions():
    e=make_entry('GPR')
    relative=prepare(e,velocity_m_s=1.68e8,radar_mode='instrument_relative')
    np.testing.assert_allclose(relative.z,[-.84,-1.68,np.nan,-3.36],equal_nan=True)
    physical=prepare(e,velocity_m_s=1.68e8,radar_mode='physical',zero_ns=0.,offset_m=1.)
    paths=np.array([1.68,3.36,np.nan,6.72])
    np.testing.assert_allclose(physical.z,-.5*np.sqrt(paths**2-1),equal_nan=True)
    with pytest.raises(SceneError,match='time zero'):
        prepare(e,velocity_m_s=1.68e8,radar_mode='physical')
    with pytest.raises(SceneError,match='antenna offset'):
        prepare(e,velocity_m_s=1.68e8,radar_mode='instrument_relative',offset_m=1.)


def test_airborne_modes_delay_and_surface_align_by_trace_key():
    e=airborne_entry();p=e.profile
    c=e.catalog.edit(1,[(p.key_at(i),Pick.for_profile(p,v)) for i,v in enumerate([-10.,0.,10.,20.])])
    ref=SurfaceReference([p.key_at(i) for i in (3,2,1,0)],[30.,20.,np.nan,0.])
    e=replace(e,catalog=c,surface_reference=ref)
    kw=dict(velocity_m_s=1e8,delay_provenance='documented test')
    plain=prepare(e,delay_mode='stored_axis',**kw)
    delay=prepare(e,delay_mode='add_header_delay',**kw)
    surface=prepare(e,delay_mode='add_header_delay',surface_reference=ref,surface_provenance='test surface',**kw)
    np.testing.assert_allclose(plain.z,[.5,0.,-.5,-1.]);np.testing.assert_allclose(delay.z,[.5,-.5,-1.5,-2.5])
    np.testing.assert_allclose(surface.z,[.5,np.nan,.5,.5],equal_nan=True)
    assert dict(surface.conversion)['surface_sha256'] is not None
    with pytest.raises(SceneError,match='exact entry surface'):
        prepare(replace(e,surface_reference=None),delay_mode='stored_axis',surface_reference=ref,surface_provenance='test',**kw)


def test_identity_gaps_cancellation_and_resource_limits():
    e=make_entry('Seismics');token=view_token(e.profile)
    kw=dict(velocity_m_s=1500.,expected_entry_id=e.id,expected_view_token=token)
    with pytest.raises(SceneError,match='Entry identity'):
        prepare_cut_picking(e,1,**{**kw,'expected_entry_id':'different'})
    altered=e.profile.take_traces(np.array([3,2,1,0]))
    other=Entry.create(e.id,'other',altered)
    with pytest.raises(SceneError,match='view no longer matches'):
        prepare_cut_picking(other,1,**kw)
    with pytest.raises(SceneError,match='budget'):
        prepare_cut_picking(e,1,max_work_bytes=1,**kw)
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        prepare_cut_picking(e,1,check=cancel,**kw)
    with pytest.raises(SceneError,match='Airborne timing'):
        prepare(e,velocity_m_s=1500.,delay_mode='stored_axis')


@pytest.mark.skipif(not os.getenv('ECHODZPRO_GPR_TXT'),reason='Real GPR and picking not configured')
def test_real_gpr_manual_picking_full_trace_and_source_hashes():
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.picking.files import load_picking
    path=Path(os.environ['ECHODZPRO_GPR_TXT']);pick_path=path.with_name(path.stem+'_P1.epick')
    def digest(source):
        with source.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=(digest(path),digest(pick_path))
    p=import_recording(path,dat_options={'samples':1024,'dt_ns':12.5}).project.entries[0].profile
    catalog=load_picking(p,pick_path);entry=replace(Entry.create('real-gpr',path,p),catalog=catalog)
    out=prepare_cut_picking(entry,catalog.active_id,expected_entry_id=entry.id,expected_view_token=view_token(p),
                            velocity_m_s=1.68e8,radar_mode='instrument_relative')
    values=catalog.project(catalog.active_id)[0]
    expected=np.where(np.isfinite(values)&p.coordinates.horizontal_valid& (values>=0),-values*.084,np.nan)
    np.testing.assert_allclose(out.z,expected,equal_nan=True)
    assert len(out.z)==p.shape[1] and np.isfinite(out.z).any()
    assert before==(digest(path),digest(pick_path))
