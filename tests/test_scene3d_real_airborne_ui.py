import hashlib
import os
from pathlib import Path

import numpy as np
import pytest


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_AIRBORNE_REFLEX')),
                    reason='Native VTK and real airborne ReflexW recording required')
def test_real_airborne_timing_modes_render_without_changing_source(qtbot,tmp_path):
    from dataclasses import replace
    from PySide6.QtCore import Qt
    from echodzpro import radar_filters
    from echodzpro.processing import Stack
    from echodzpro.readers.radar_reflex import read_radar
    from echodzpro.projects import Entry
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window, validate_payload
    path=Path(os.environ['ECHODZPRO_AIRBORNE_REFLEX'])
    def digest():
        with path.open('rb') as stream:
            return hashlib.file_digest(stream,'sha256').digest()
    before=digest()
    original=read_radar(path,cache_directory=tmp_path).profile
    profile=original.take_traces(np.arange(min(32,original.shape[1])))
    entry=replace(Entry.create('airborne-real',path,profile),processing=Stack().add(radar_filters.DC,()))
    references={profile.source:'EPSG:32718'}
    snapshots=[]
    for mode,provenance in (('stored_axis',None),('add_header_delay','Exploratory test hypothesis; not confirmed')):
        payload=_payload((entry,),references,entry.id,radar_options={entry.id:(.168,None,0.)},
                         airborne_timing={entry.id:(mode,provenance)})
        assert validate_payload(payload) is payload
        curtain,processed=payload['curtains']
        assert curtain['delay_mode']==mode and 'not physical depth' in curtain['vertical_reference']
        assert processed['data_layer']=='PROCESSED' and processed['delay_mode']==mode
        np.testing.assert_array_equal(processed['vertices'],curtain['vertices'])
        assert not np.allclose(processed['amplitudes'],curtain['amplitudes'])
        assert curtain['faces'] and curtain['delay_provenance']
        window=create_window(payload);qtbot.addWidget(window);window.show()
        window._vtk_widget.Initialize();window._vtk_widget.GetRenderWindow().Render()
        records=[r for r in window._scene_layers if r[0].parent().text(0)=='Airborne instrument-relative']
        assert len(records)==2 and 'not physical depth' in records[0][0].text(0)
        assert not records[0][1].GetVisibility() and records[1][1].GetVisibility()
        records[0][0].setCheckState(0,Qt.CheckState.Checked)
        assert records[0][1].GetVisibility() and not records[1][1].GetVisibility()
        assert records[0][1].GetMapper().GetInput().GetNumberOfPolys()==len(curtain['faces'])
        from test_scene3d_real_pick_helper import assert_curtain_click
        assert_curtain_click(window,entry,payload,'EPSG:32718',records[0][1])
        snapshots.append(np.asarray(curtain['vertices']))
        window.close()
    assert snapshots[0].shape==snapshots[1].shape
    assert not np.allclose(snapshots[0][:,2],snapshots[1][:,2])
    assert digest()==before


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_AIRBORNE_REFLEX')),
                    reason='Native VTK and real airborne ReflexW recording required')
def test_real_airborne_with_synthetic_surface_reference(qtbot,tmp_path):
    from dataclasses import replace
    from echodzpro.airborne_surface import SurfaceReference
    from echodzpro.readers.radar_reflex import read_radar
    from echodzpro.projects import Entry
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.scene3d.radar_curtain import airborne_curtain
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    path=Path(os.environ['ECHODZPRO_AIRBORNE_REFLEX'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();original=read_radar(path,cache_directory=tmp_path).profile
    profile=original.take_traces(np.arange(min(32,original.shape[1])));n=profile.shape[1]
    axis=np.asarray(profile.sample_axes[0].values,dtype=float);assert profile.sample_axes[0].unit=='ns'
    synthetic=axis[min(10,len(axis)-1)]+np.arange(n,dtype=float)*.25;synthetic[15]=np.nan
    reference=SurfaceReference([profile.key_at(i) for i in range(n)],synthetic)
    entry=replace(Entry.create('airborne-real',path,profile),surface_reference=reference)
    scene=build_scene([entry],{profile.source:'EPSG:32718'},entry.id,max_points=64);track=scene.tracks[0]
    result=airborne_curtain(profile,track,velocity_m_s=1.68e8,reference_z_m=0,
        vertical_reference='synthetic reference',delay_mode='stored_axis',delay_provenance='test',surface_ns=synthetic,max_vertices=256)
    nr=min(profile.shape[0],max(2,int(np.sqrt(256*profile.shape[0]/len(track.positions)))))
    nc=min(len(track.positions),max(2,256//nr))
    if nr*nc>256:nr=256//nc
    rows=np.linspace(0,profile.shape[0]-1,nr,dtype=int);cols=np.linspace(0,len(track.positions)-1,nc,dtype=int)
    expected=-(axis[rows,None]-synthetic[track.positions[cols]][None,:])*.084
    np.testing.assert_allclose(result.vertices.reshape(nr,nc,3)[:,:,2],expected,equal_nan=True)
    payload=_payload([entry],{profile.source:'EPSG:32718'},entry.id,radar_options={entry.id:(.168,None,0.)},
        airborne_timing={entry.id:('stored_axis',None,'surface_relative',reference,None)})
    assert payload['curtains'][0]['airborne_reference']=='surface_relative'
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    assert any('surface-relative' in row.text(0) for row,_,_ in window._scene_layers)
    window.close();assert digest()==before


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_AIRBORNE_REFLEX')),
                    reason='Native VTK and real airborne ReflexW recording required')
def test_real_airborne_aligned_to_synthetic_dem_preserves_source(tmp_path):
    from dataclasses import replace
    from types import SimpleNamespace
    from echodzpro.airborne_surface import SurfaceReference
    from echodzpro.readers.radar_reflex import read_radar
    from echodzpro.projects import Entry
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.terrain_curtain import align_curtain_to_terrain
    path=Path(os.environ['ECHODZPRO_AIRBORNE_REFLEX'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();original=read_radar(path,cache_directory=tmp_path).profile
    p=original.take_traces(np.arange(min(32,original.shape[1])));axis=np.asarray(p.sample_axes[0].values)
    reference=SurfaceReference([p.key_at(i) for i in range(p.shape[1])],np.full(p.shape[1],axis[10]))
    entry=replace(Entry.create('real',path,p),surface_reference=reference)
    scene=_payload([entry],{p.source:'EPSG:32718'},entry.id,radar_options={entry.id:(.168,None,0.)},
        airborne_timing={entry.id:('stored_axis',None,'surface_relative',reference,None)})
    item=scene['curtains'][0];v=np.asarray(item['vertices']);f=np.asarray(item['faces']);a=np.asarray(item['amplitudes'])
    lo=v[:,:2].min(axis=0)-10;hi=v[:,:2].max(axis=0)+10
    xx,yy=np.meshgrid(np.linspace(lo[0],hi[0],20),np.linspace(lo[1],hi[1],20))
    terrain_vertices=np.column_stack((xx.ravel(),yy.ravel(),(100+.1*xx+.05*yy).ravel()))
    faces=[]
    for row in range(19):
        for col in range(19):
            i=row*20+col;faces.extend([[i,i+20,i+1],[i+1,i+20,i+21]])
    terrain=SimpleNamespace(vertices=terrain_vertices,faces=np.asarray(faces))
    result=align_curtain_to_terrain(terrain,v,f,a)
    assert len(result.faces)==len(f) and result.covered_intervals==result.total_intervals
    used=np.unique(result.faces)
    np.testing.assert_allclose(result.vertices[used,2],v[used,2]+100+.1*v[used,0]+.05*v[used,1],atol=1e-5)
    assert digest()==before
