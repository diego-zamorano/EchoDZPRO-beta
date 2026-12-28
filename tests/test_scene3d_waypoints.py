import os
from pathlib import Path
from dataclasses import replace
import numpy as np
import pytest
from echodzpro.annotations import Mark
from echodzpro.domain import Axis,NativeCoordinates,Profile,SourceIdentity
from echodzpro.projects import Entry
from echodzpro.scene3d.geometry import build_scene
from echodzpro.scene3d.waypoints import prepare_waypoints
from echodzpro.scene3d.launch import _payload
from echodzpro.scene3d.worker import validate_payload


def example():
    n=5;x=np.array([-73.,-72.99999,np.nan,-72.99997,-72.99996])
    profile=Profile(source=SourceIdentity('a'*64,'bubbles:txt'),modality='Seismics',
        amplitudes=np.ones((4,n)),record_ids=np.arange(10,10+n),amplitude_unit='raw',
        sample_axes=[Axis('two_way_time',np.arange(4.),'ms')],
        coordinates=NativeCoordinates(x,np.full(n,-50.),x_unit='deg',y_unit='deg'))
    return Entry.create('s','line.txt',profile)


def test_waypoint_uses_exact_trace_and_omits_missing_gps():
    from pyproj import Transformer
    entry=example();p=entry.profile;scene=build_scene([entry],{p.source:'EPSG:4326'},entry.id,max_points=64)
    marks=(Mark('waypoint','#22aaee',((1.,1.),),'Dock'),Mark('waypoint','#ff0000',((2.,1.),),'Gap'))
    items=((entry,False,marks,None,'EPSG:4326',None),)
    output,omitted=prepare_waypoints(scene,items)
    assert omitted==1 and len(output)==1 and output[0]['record_id']==11
    x,y=Transformer.from_crs('EPSG:4326',scene.local_crs,always_xy=True).transform(-72.99999,-50.)
    np.testing.assert_allclose(output[0]['position'],(x,y,0),atol=1e-6)
    assert 'not a reflector' in output[0]['horizontal_provenance']
    payload=_payload([entry],{p.source:'EPSG:4326'},entry.id,waypoint_inputs=items)
    assert len(payload['waypoints'])==1 and '1 waypoint(s) omitted' in payload['description']
    assert validate_payload(payload) is payload


def test_unassigned_local_xy_stays_relative():
    entry=example();p=entry.profile
    coords=NativeCoordinates(np.arange(5.),np.arange(5.)*2,x_unit='m',y_unit='m')
    local=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,record_ids=p.record_ids,
                  amplitude_unit=p.amplitude_unit,sample_axes=p.sample_axes,coordinates=coords)
    entry=Entry.create('local','local.txt',local);scene=build_scene([entry],{},entry.id,max_points=64)
    marks=(Mark('waypoint','#22aaee',((2.,1.),),'Local'),)
    result,omitted=prepare_waypoints(scene,((entry,False,marks,None,None,None),))
    assert not omitted and result[0]['position']==[2.,4.,0.]
    assert 'not an elevation' in result[0]['vertical_reference']


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_waypoint_layer_visibility_and_reference(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    entry=example();p=entry.profile;marks=(Mark('waypoint','#22aaee',((1.,1.),),'Dock'),)
    scene=_payload([entry],{p.source:'EPSG:4326'},entry.id,
        waypoint_inputs=((entry,False,marks,None,'EPSG:4326',None),))
    window=create_window(validate_payload(scene));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    marker=next(row for row in window._scene_layers if row[0].parent().text(0)=='Waypoints')
    assert marker[1].GetVisibility() and 'Dock' in marker[0].text(0) and 'not elevation' in marker[0].toolTip(0)
    label=window._waypoint_text[id(marker[0])];assert label.GetInput()=='Dock' and label.GetVisibility()
    marker[2].setValue(40);assert label.GetTextProperty().GetOpacity()==pytest.approx(.4)
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:pytest.fail(v))
    path=tmp_path/'waypoint.zip';window._start_scene_export(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    restored=create_archive_window(*load_scene(path));qtbot.addWidget(restored)
    assert any(label.GetInput()=='Dock' for label in restored._archive_labels.values())
    assert next(iter(restored._archive_labels.values())).GetTextProperty().GetOpacity()==pytest.approx(.4)
    restored.close()
    marker[0].setCheckState(0,Qt.CheckState.Unchecked);assert not marker[1].GetVisibility() and not label.GetVisibility()
    window.close()


def test_snapshot_collects_project_waypoints(qtbot):
    from echodzpro.ui.main import MainWindow
    from echodzpro.scene3d.launch import snapshot
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.open_demo();entry=window.session.active
    from echodzpro.ui.viewer import geometry
    g=geometry(entry.profile);x=g.x.coordinate(0);y=g.y.coordinate(0)
    window.session.project.set_marks(entry.id,False,(Mark('waypoint','#33aaee',((float(x),float(y)),),'Anchor'),))
    scene=snapshot(window)
    assert len(scene['waypoints'])==1 and scene['waypoints'][0]['name']=='Anchor'


@pytest.mark.skipif(not (os.environ.get('ECHODZPRO_TEST_3D') and os.environ.get('ECHODZPRO_TEST_RSD')),
                    reason='Native VTK and real RSD required')
def test_real_paired_sidevu_marker_is_displayed_on_plan(qtbot,tmp_path):
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.worker import create_window
    from echodzpro.ui.paired import PairView
    path=Path(os.environ['ECHODZPRO_TEST_RSD']);project=import_rsd(path,cache_directory=tmp_path).project
    port=next(e for e in project.entries if e.profile.source.stream=='rsd:11:2')
    starboard=next(e for e in project.entries if e.profile.source.stream=='rsd:13:3')
    pair=PairView.create(port.profile,starboard.profile)
    row=next(i for i,(a,b) in enumerate(pair.rows) if a>=0 and port.profile.coordinates.horizontal_valid[a])
    x=float(pair.geometry.x.bounds[0]*.5)
    mark=Mark('waypoint','#00aaee',((x,float(row)),),'Object')
    ground=None
    for candidate in np.linspace(pair.geometry.x.bounds[0]*.95,pair.geometry.x.bounds[0]*.05,12):
        for row_index in range(min(len(pair.rows),500)):
            hit=pair.point(float(candidate),float(row_index))
            if hit is not None and hit[0].coordinates.horizontal_valid[hit[1]]:
                ground=(float(candidate),row_index,hit);break
        if ground is not None:break
    assert ground is not None
    ground_mark=Mark('ground','#ff33aa',((ground[0],float(ground[1])),),'Target')
    refs={port.profile.source:'EPSG:4326',starboard.profile.source:'EPSG:4326'}
    payload=_payload([port],{port.profile.source:'EPSG:4326'},port.id,
        side_inputs=((port,starboard),refs,port.id),
        waypoint_inputs=((port,True,(mark,ground_mark),starboard,'EPSG:4326','EPSG:4326'),))
    assert len(payload['waypoints'])==2 and all(w['frame']=='sidevu' for w in payload['waypoints'])
    from echodzpro.waypoints import bottom_position
    from pyproj import Transformer
    latlon=bottom_position(ground[2][0],ground[2][1],ground[2][2],'EPSG:4326')
    expected=Transformer.from_crs('EPSG:4326',payload['local_crs'],always_xy=True).transform(*latlon)
    np.testing.assert_allclose(payload['waypoints'][1]['position'][:2],expected,atol=1e-6)
    assert 'not surveyed' in payload['waypoints'][1]['horizontal_provenance']
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    marker=next(r for r in window._scene_layers if r[0].parent().text(0)=='SideVu markers')
    sides=[r for r in window._scene_layers if r[0].parent().text(0)=='SideVu plan']
    assert marker[1].GetVisibility() and len(sides)==2 and all(r[1].GetVisibility() for r in sides)
    assert window._measurement_frame_for(marker[1])['frame_id']==window._measurement_frame_for(sides[0][1])['frame_id']
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    terrain=Terrain(np.array([[0.,0.,100.],[1.,0.,100.],[0.,1.,100.]]),np.array([[0,1,2]]),
                    'DEM','EGM2008',(),(0,0))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    placement=place_navigation(np.zeros((1,3)),elevation_m=95,navigation_datum='EGM2008',terrain_datum='EGM2008',provenance='test')
    window._apply_sidevu_placement(placement)
    assert marker[1].GetVisibility() and marker[1].GetPosition()[2]==95
    assert window._waypoint_text[id(marker[0])].GetPosition()[2]==95
    window.close()
