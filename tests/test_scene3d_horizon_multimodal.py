from types import SimpleNamespace
import numpy as np
import pytest
import os, hashlib
from pathlib import Path
from echodzpro.domain.profile import Modality
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.horizon_multimodal import prepare_multimodal_horizon


def setup(modality,values):
    source=object(); n=len(values)
    profile=SimpleNamespace(source=source,modality=modality,shape=(10,n),
        coordinates=SimpleNamespace(horizontal_valid=np.ones(n,dtype=bool)),
        ping_depth=SimpleNamespace(start=np.zeros(n),end=np.full(n,10.),counts=np.full(n,10)))
    catalog=SimpleNamespace(profile=profile,project=lambda _: (np.asarray(values),None,None),
                            get=lambda _:SimpleNamespace(name='H',color='#00ffff'))
    track=SimpleNamespace(source=source,positions=np.arange(n),points=np.column_stack((np.arange(n),np.zeros((n,2)))),segments=((0,n),))
    return catalog,track


def test_gpr_explicit_zero_bistatic_and_gaps():
    c,t=setup(Modality.GPR,[10.,20.,float('nan'),40.])
    with pytest.raises(SceneError,match='time zero'):
        prepare_multimodal_horizon(c,1,t,reference_z_m=0,vertical_reference='relative',velocity_m_ns=.168)
    out=prepare_multimodal_horizon(c,1,t,reference_z_m=0,vertical_reference='relative',velocity_m_ns=.168,zero_ns=0.,offset_m=0.)
    assert out['segments']==[[0,2],[2,3]]
    assert out['vertices'][0][2]==pytest.approx(-.84)
    relative=prepare_multimodal_horizon(c,1,t,reference_z_m=0,vertical_reference='instrument',velocity_m_ns=.168,mode='instrument_relative')
    assert 'not physical depth' in relative['vertical_quantity'] and relative['vertices'][0][2]==pytest.approx(-.84)
    with pytest.raises(SceneError,match='zero offset'):
        prepare_multimodal_horizon(c,1,t,reference_z_m=0,vertical_reference='instrument',velocity_m_ns=.168,mode='instrument_relative',offset_m=1.)


def test_sonar_outside_ping_range_remains_gap():
    c,t=setup(Modality.CLEARVU,[1.,20.,3.])
    out=prepare_multimodal_horizon(c,1,t,reference_z_m=10.,vertical_reference='relative')
    assert out['segments']==[[0,1],[1,2]]
    assert [p[2] for p in out['vertices']]==[9.,7.]
    assert 'not verified physical depth' in out['vertical_quantity']


@pytest.mark.skipif(not os.getenv('ECHODZPRO_GPR_TXT'),reason='Real GPR not configured')
def test_real_gpr_picking_is_preserved():
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.picking.files import load_picking
    from echodzpro.projects import Entry
    from echodzpro.scene3d.geometry import build_scene
    path=Path(os.environ['ECHODZPRO_GPR_TXT']); picks=path.with_name(path.stem+'_P1.epick')
    def digest(p):
        with p.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=(digest(path),digest(picks))
    p=import_recording(path,dat_options={'samples':1024,'dt_ns':12.5}).project.entries[0].profile
    catalog=load_picking(p,picks); entry=Entry.create('gpr',path,p)
    track=build_scene([entry],{p.source:'EPSG:4326'},entry.id,max_points=5000).tracks[0]
    item=prepare_multimodal_horizon(catalog,catalog.active_id,track,reference_z_m=0,
         vertical_reference='instrument relative',velocity_m_ns=.168,mode='instrument_relative')
    assert item['vertices'] and 'not physical depth' in item['vertical_quantity']
    # Test hypothesis only: zero is explicitly supplied for geometry testing;
    # it is not asserted to be the real instrument time zero.
    physical=prepare_multimodal_horizon(catalog,catalog.active_id,track,reference_z_m=0,
         vertical_reference='synthetic GPR reference',velocity_m_ns=.168,zero_ns=0.,offset_m=0.)
    from echodzpro.scene3d.horizon_surface import interpolate_horizon_surface
    start,end=max(physical['segments'],key=lambda segment:segment[1]-segment[0])
    real=np.asarray(physical['vertices'][start:end]);assert len(real)>=3
    # A curved real line can intersect a small translation of itself. Place
    # the synthetic comparison outside its entire X extent so this test does
    # not create conflicting crossings; the offset is not survey data.
    extent=np.ptp(real[:,:2],axis=0)
    shifted=real.copy();shifted[:,0]+=float(extent[0])+20.
    lines=[SimpleNamespace(vertices=a,segments=((0,len(a)),),vertical_reference='synthetic GPR reference')
           for a in (real,shifted)]
    surface=interpolate_horizon_surface(lines,max_edge_m=float(np.linalg.norm(extent))+100.,horizontal_reference='local metric')
    assert len(surface.faces)>0 and np.ptp(surface.vertices[:,2])>0
    assert before==(digest(path),digest(picks))


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_RSD'),reason='Real RSD not configured')
def test_real_recorded_bottom_horizon_is_preserved(tmp_path):
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.picking.rsd import recorded_bottom_updates
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.domain.profile import Modality
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    entry=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    updates=recorded_bottom_updates(entry.catalog)
    catalog=entry.catalog.edit_bottom(updates)
    track=build_scene([entry],{entry.profile.source:'EPSG:4326'},entry.id,max_points=5000).tracks[0]
    item=prepare_multimodal_horizon(catalog,1,track,reference_z_m=0,vertical_reference='acoustic range')
    assert item['vertices'] and 'not verified physical depth' in item['vertical_quantity']
    assert digest()==before
