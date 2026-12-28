import copy
import os
from dataclasses import replace
from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.domain import Axis,NativeCoordinates,Profile,SourceIdentity
from echodzpro.picking import Pick
from echodzpro.projects import Entry
from echodzpro.processing import Stack
from echodzpro.scene3d.geometry import SceneError,build_scene
from echodzpro.scene3d.launch import _payload
from echodzpro.scene3d.seismic_curtain import seismic_curtain
from echodzpro.scene3d.worker import validate_payload


def example():
    n=12
    p=Profile(source=SourceIdentity('e'*64,'test'),modality='Seismics',amplitudes=np.ones((8,n)),
        record_ids=np.arange(n),amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(8.),'ms')],
        coordinates=NativeCoordinates(np.arange(n,dtype=float),np.zeros(n),x_unit='m',y_unit='m'))
    entry=Entry.create('seismic','seismic.txt',p)
    bottom=[(p.key_at(i),Pick(2.)) for i in range(n) if i!=5]
    deeper=[(p.key_at(i),Pick(6.)) for i in range(n)]
    cat=entry.catalog.edit(1,bottom).add('Deeper').edit(2,deeper)
    return replace(entry,catalog=cat,processing=Stack().add('Gain',2))


def test_two_velocities_preserve_gaps_and_agree_with_2d_depth():
    from echodzpro.ui.seismic_display import SeismicDisplay
    entry=example();p=entry.profile;bottom=entry.catalog.project(1)[0]
    s=build_scene([entry],{},entry.id,max_points=4);track=s.tracks[0]
    c=seismic_curtain(p,track,velocity_m_s=1500,sediment_velocity_m_s=2000,bottom_ms=bottom,
        reference_z_m=0,vertical_reference='relative',max_vertices=32)
    z=c.vertices.reshape(8,4,3)[:,:,2];cfg=SeismicDisplay(water_velocity=1500,sediment_velocity=2000,bottom_id=1)
    np.testing.assert_allclose(-z,cfg.depth(np.arange(8)[:,None],bottom[track.positions][None,:]),equal_nan=True)
    assert not any(np.min(c.vertices[f,0])<5<np.max(c.vertices[f,0]) for f in c.faces)
    assert np.isnan(bottom[5])
    with pytest.raises(SceneError,match='both bottom picks'):
        seismic_curtain(p,track,velocity_m_s=1500,bottom_ms=bottom,reference_z_m=0,vertical_reference='relative')


def test_scene_builds_original_processed_and_horizons_with_provenance():
    entry=example();p=entry.profile
    payload=_payload([entry],{},entry.id,curtain_options={entry.id:(1500.,1,99.,False,2000.)})
    assert [c['data_layer'] for c in payload['curtains']]==['ORIGINAL','PROCESSED']
    for curtain in payload['curtains']:
        assert curtain['bottom_horizon_id']==1 and curtain['sediment_velocity_m_s']==2000.
        vertices=np.asarray(curtain['vertices']);faces=np.asarray(curtain['faces'])
        assert not any(np.min(vertices[f,0])<5<np.max(vertices[f,0]) for f in faces)
    horizons={h['horizon_id']:h for h in payload['horizons']}
    assert set(horizons)=={1,2} and len(horizons[2]['segments'])==2
    assert all(v[2]==pytest.approx(-5.5) for v in horizons[2]['vertices'])
    assert horizons[2]['bottom_horizon_id']==1 and validate_payload(payload) is payload
    broken=copy.deepcopy(payload);broken['curtains'][0]['sediment_velocity_m_s']=-1
    with pytest.raises(ValueError,match='two-velocity'):validate_payload(broken)


def test_missing_bottom_horizon_never_falls_back_to_constant_velocity():
    entry=example()
    payload=_payload([entry],{},entry.id,curtain_options={entry.id:(1500.,99,99.,False,2000.)})
    assert not payload['curtains'] and not payload['horizons'] and 'two-velocity' in payload['description']


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_viewer_identifies_both_velocities_and_bottom(qtbot):
    from echodzpro.scene3d.worker import create_window
    entry=example();payload=_payload([entry],{},entry.id,curtain_options={entry.id:(1500.,1,99.,False,2000.)})
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    row=next(row for row,_,_ in window._scene_layers if row.parent().text(0)=='Seismic curtains')
    provenance=window._scene_layer_metadata[id(row)]['provenance']
    assert 'water v=1500' in provenance and 'sediment v=2000' in provenance and 'bottom P1' in provenance
    horizon=next(row for row,_,_ in window._scene_layers if row.parent().text(0)=='Horizons')
    assert 'sediment v=2000' in horizon.toolTip(0) and 'bottom P1' in horizon.toolTip(0)
    window.close()


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_REAL_MANUAL_TXT') and os.getenv('ECHODZPRO_REAL_MANUAL_EPICK')),
                    reason='Matching manual seismic picking not configured')
def test_real_manual_picking_drives_two_velocity_curtain(tmp_path):
    import hashlib
    from pathlib import Path
    from echodzpro.picking.files import load_picking
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    paths=[Path(os.environ['ECHODZPRO_REAL_MANUAL_TXT']),Path(os.environ['ECHODZPRO_REAL_MANUAL_EPICK'])]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(p) for p in paths]
    p=read_bubbles_txt(paths[0],cache_directory=tmp_path).profile;catalog=load_picking(p,paths[1])
    entry=Entry.create('real',paths[0],p);scene=build_scene([entry],{p.source:'EPSG:4326'},entry.id,max_points=50000)
    track=scene.tracks[0];bottom=catalog.project(catalog.active_id)[0]
    valid=np.isfinite(bottom[track.positions]);runs=np.flatnonzero(np.diff(np.r_[False,valid,False].astype(int))).reshape(-1,2)
    start,end=max(runs,key=lambda row:row[1]-row[0]);assert end-start>=16
    take=slice(start,start+16)
    short=SimpleNamespace(source=track.source,positions=track.positions[take],points=track.points[take],segments=((0,16),))
    result=seismic_curtain(p,short,velocity_m_s=1500.,sediment_velocity_m_s=2000.,bottom_ms=bottom,
        reference_z_m=0.,vertical_reference='relative',max_vertices=256)
    nr=min(p.shape[0],max(2,int(np.sqrt(256*p.shape[0]/16))))
    nc=min(16,max(2,256//nr))
    if nr*nc>256:nr=256//nc
    rows=np.linspace(0,p.shape[0]-1,nr,dtype=np.int64);cols=np.linspace(0,15,nc,dtype=np.int64)
    times=np.asarray(p.sample_axes[0].values)[rows,None];b=bottom[short.positions[cols]][None,:]
    expected=(np.minimum(times,b)*1500.+np.maximum(times-b,0)*2000.)/2000.
    np.testing.assert_allclose(-result.vertices.reshape(nr,nc,3)[:,:,2],expected)
    assert len(result.faces)>0 and [digest(p) for p in paths]==before
