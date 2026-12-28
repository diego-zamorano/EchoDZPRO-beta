import copy
import hashlib
import os
from pathlib import Path
import pytest

from echodzpro.scene3d.worker import validate_payload


def payload():
    def side(name,side):
        return {'name':name,'side':side,'data_layer':'ORIGINAL','depth_method':'recorded bottom',
                'vertical_reference':'Relative zero plane; not water level or a vertical datum',
                'interpretation':'legacy 16-bit view','resolution_m':2.,'processing':None,
                'points':[[1.,2.,0.],[3.,4.,0.]],'amplitudes':[10.,20.]}
    return {'version':1,'tracks':[{'name':'RSD','modality':'SideVu','points':[[0.,0.,0.],[1.,1.,0.]],
              'segments':[[0,2]],'active':True,'color':'#ffbb00'}],
            'sidevu':[side('RSD','Port'),side('RSD','Starboard')]}


def test_sidevu_payload_enforces_reference_and_budget():
    scene=payload(); assert validate_payload(scene) is scene
    scene=copy.deepcopy(scene);scene['sidevu'][0]['points'][0][2]=1
    with pytest.raises(ValueError,match='SideVu geometry'):validate_payload(scene)
    scene=copy.deepcopy(payload());scene['sidevu'][0]['depth_method']='unknown'
    with pytest.raises(ValueError,match='SideVu provenance'):validate_payload(scene)


def test_picking_provenance_requires_consistent_time_matching():
    scene=payload()
    for item in scene['sidevu']:
        item.update(depth_method='P2 nearest unique clock match',depth_horizon_id=2,
                    depth_source='rsd:0:0',depth_horizon_name='Floor',picking_time_tolerance_ms=40.)
    assert validate_payload(scene) is scene
    scene['sidevu'][0]['picking_time_tolerance_ms']=0.
    with pytest.raises(ValueError,match='SideVu provenance'):validate_payload(scene)


def test_sidevu_identity_must_refer_to_a_sidevu_track():
    scene=payload();scene['tracks'][0]['entry_id']='side'
    scene['tracks'].append(dict(scene['tracks'][0],entry_id='seismic',modality='Seismics',active=False))
    scene['sidevu'][0]['entry_id']='seismic'
    with pytest.raises(ValueError,match='SideVu track identity'):validate_payload(scene)
    scene['sidevu'][0]['entry_id']='side'
    assert validate_payload(scene) is scene


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_recorded_bottom_and_sidevu_are_both_available_in_one_scene(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window

    scene=payload()
    scene['tracks'][0]['entry_id']='side'
    for item in scene['sidevu']:item['entry_id']='side'
    scene['tracks'].append({'name':'RSD bottom','modality':'Traditional','entry_id':'bottom',
        'points':[[0.,0.,0.],[1.,1.,0.]],'positions':[0,1],
        'segments':[[0,2]],'active':False,'color':'#00ffff'})
    scene['recorded_bottom']=[{'entry_id':'bottom','profile_name':'RSD bottom','name':'Recorded bottom',
        'color':'#00ffff','vertices':[[0.,0.,-1.],[1.,1.,-2.]],'positions':[0,1],
        'segments':[[0,2]],
        'vertical_reference':'User-confirmed depth below transducer; relative, not an elevation or vertical datum',
        'provenance':'Instrument-recorded bottom; depth convention confirmed by user; no draft, water level or datum correction'}]
    window=create_window(validate_payload(scene));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    bottom=next(r for r in window._scene_layers if r[0].parent().text(0)=='Recorded bottom (relative)')
    sides=[r for r in window._scene_layers if r[0].parent().text(0)=='SideVu plan']
    assert len(sides)==2 and bottom[1].GetVisibility()
    assert all(not row[1].GetVisibility() for row in sides)
    sides[0][0].parent().setCheckState(0,Qt.CheckState.Checked)
    assert all(row[1].GetVisibility() for row in sides) and not bottom[1].GetVisibility()
    bottom[0].parent().setCheckState(0,Qt.CheckState.Checked)
    assert bottom[1].GetVisibility() and all(not row[1].GetVisibility() for row in sides)
    window.close()


@pytest.mark.skipif(not (os.environ.get('ECHODZPRO_TEST_3D') and os.environ.get('ECHODZPRO_TEST_RSD')),
                    reason='Native VTK and real RSD not configured')
def test_real_recorded_bottom_and_sidevu_coexist(qtbot,tmp_path):
    import numpy as np
    from PySide6.QtCore import Qt
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    raw_side=[e for e in project.entries if e.profile.modality is Modality.SIDEVU]
    raw_bottom=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    def subset(entry):
        profile=entry.profile.take_traces(np.arange(min(512,entry.profile.shape[1])))
        return Entry.create(entry.profile.source.stream,path,profile)
    sides=tuple(subset(entry) for entry in raw_side);bottom=subset(raw_bottom)
    assert len(sides)>=2
    entries=(sides[0],bottom)
    refs={entry.profile.source:'EPSG:4326' for entry in (*sides,bottom)}
    scene=_payload(entries,refs,sides[0].id,side_inputs=(sides,refs,sides[0].id),recorded_ids=(bottom.id,))
    assert len(scene['sidevu'])==2 and len(scene['recorded_bottom'])==1
    window=create_window(validate_payload(scene));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    projected=[r for r in window._scene_layers if r[0].parent().text(0)=='SideVu plan']
    recorded=next(r for r in window._scene_layers if r[0].parent().text(0)=='Recorded bottom (relative)')
    assert len(projected)==2 and recorded[1].GetVisibility()
    projected[0][0].parent().setCheckState(0,Qt.CheckState.Checked)
    assert all(r[1].GetVisibility() for r in projected) and not recorded[1].GetVisibility()
    recorded[0].parent().setCheckState(0,Qt.CheckState.Checked)
    assert recorded[1].GetVisibility() and all(not r[1].GetVisibility() for r in projected)
    window.close();assert digest()==before


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_sidevu_both_sides_visible_and_isolated(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    from echodzpro.scene3d.worker import create_window
    from echodzpro.ui.palettes import palette
    scene=payload()
    colors=palette('Inferno').tolist()
    for item in scene['sidevu']:
        item.update(colors=colors,display_levels=[0.,30.],palette_name='Inferno')
    window=create_window(validate_payload(scene))
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav,port,starboard=window._scene_layers
    assert not nav[1].GetVisibility() and port[1].GetVisibility() and starboard[1].GetVisibility()
    assert any('not measured bathymetry' in label.text() for label in window.findChildren(QLabel))
    assert port[1].GetMapper().GetInput().GetNumberOfVerts()==2
    assert 'Inferno' in port[0].toolTip(0)
    np_color=port[1].GetMapper().GetLookupTable().GetTableValue(128)
    assert np_color[0]==pytest.approx(colors[128][0]/255.,abs=1/255)
    nav[0].setCheckState(0,Qt.CheckState.Checked)
    assert nav[1].GetVisibility() and not port[1].GetVisibility() and not starboard[1].GetVisibility()
    window._vtk_widget.close();window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_sidevu_terrain_overlay_requires_documented_plane(qtbot):
    import numpy as np
    from PySide6.QtWidgets import QDoubleSpinBox
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(payload()));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav,port,starboard=window._scene_layers
    terrain=Terrain(np.array([[0.,0.,100.],[1.,0.,100.],[0.,1.,100.]]),np.array([[0,1,2]]),
                    'Copernicus DEM GLO-30','EGM2008 geoid (metres)',(),(0,0))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    assert not port[1].GetVisibility() and not starboard[1].GetVisibility()
    bad=place_navigation(np.zeros((1,3)),elevation_m=95,navigation_datum='other',terrain_datum='other',provenance='report')
    with pytest.raises(ValueError,match='datums do not match'):window._apply_sidevu_placement(bad)
    placement=place_navigation(np.zeros((1,3)),elevation_m=95,navigation_datum='EGM2008',terrain_datum='EGM2008',provenance='survey')
    window._apply_sidevu_placement(placement)
    assert port[1].GetVisibility() and starboard[1].GetVisibility() and window._scene_layers[-1][1].GetVisibility()
    assert port[1].GetPosition()[2]==95 and not nav[1].GetVisibility()
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(2)
    assert port[1].GetPosition()[2]==190 and terrain.vertices[0,2]==100
    other=Terrain(np.array([[0.,0.,200.],[1.,0.,200.],[0.,1.,200.]]),np.array([[0,1,2]]),
                  'New DEM','Unknown vertical datum',(),(0,0))
    window._install_terrain(other,build_terrain_actors(other),False)
    assert window._sidevu_placement is None and port[1].GetPosition()[2]==0 and not port[1].GetVisibility()
    window._vtk_widget.close();window.close()


@pytest.mark.skipif(not (os.environ.get('ECHODZPRO_TEST_3D') and os.environ.get('ECHODZPRO_TEST_RSD')),
                    reason='Native VTK and real RSD not configured')
def test_real_rsd_sidevu_snapshot_both_sides(qtbot,tmp_path):
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest(); project=import_rsd(path,cache_directory=tmp_path).project
    sides=tuple(e for e in project.entries if str(e.profile.modality)=='SideVu')
    assert len(sides)>=2
    active=sides[0];refs={e.profile.source:'EPSG:4326' for e in sides}
    scene=_payload((active,),{active.profile.source:'EPSG:4326'},active.id,
                   side_inputs=(sides,refs,active.id))
    assert {item['side'] for item in scene['sidevu']}=={'Port','Starboard'},scene['description']
    window=create_window(validate_payload(scene));qtbot.addWidget(window);window.show()
    window._vtk_widget.Initialize();window._vtk_widget.GetRenderWindow().Render()
    assert sum(1 for item,actor,_ in window._scene_layers if item.parent().text(0)=='SideVu plan' and actor.GetVisibility())==2
    assert digest()==before
    window.close()
