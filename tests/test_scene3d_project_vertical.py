import copy
import os
import numpy as np
import pytest

from echodzpro.scene3d.project_scene import validate
from test_scene3d_project_state import scene


def vertical_state():
    return {'navigation':{'height':125.,'reference':'EGM2008','provenance':'survey 2024'},
            'sidevu':{'height':124.,'reference':'EGM2008','provenance':'survey 2024'},
            'water':{'height':123.,'datum':'EGM2008','provenance':'gauge 2024',
                     'terrain_datum':'EGM2008','visible':True,'opacity':42}}


def test_invalid_vertical_declarations_are_rejected():
    state=scene();state['vertical_state']=vertical_state();validate(state)
    for key,field,value in [('navigation','height',float('nan')),('sidevu','reference','unknown'),
                            ('water','terrain_datum','ellipsoid'),('water','opacity',101)]:
        bad=copy.deepcopy(state);bad['vertical_state'][key][field]=value
        with pytest.raises(ValueError):validate(bad)


def test_vertical_declarations_roundtrip_project(tmp_path):
    from echodzpro.projects import Project,save_project
    from echodzpro.readers.rsd_project import reopen_rsd
    from test_merge_026 import file
    entry=file(tmp_path,'first.txt',1,30);project=Project([entry])
    state=scene();state['vertical_state']=vertical_state();project._scene3d_state=state
    path=save_project(project,tmp_path/'session.echo')
    restored=reopen_rsd(path,mixed=True).project._scene3d_state
    assert restored['vertical_state']==state['vertical_state']


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_unpersisted_individual_transforms_always_warn(qtbot):
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.project_scene import capture_scene
    from test_scene3d_curtain_integration import scene_payload
    payload=scene_payload();window=create_window(payload);qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    row,actor,opacity=next((r,a,o) for r,a,o in window._scene_layers
                           if window._scene_layer_metadata[id(r)].get('kind')=='curtain')
    assert not any('Individual layer transforms' in w for w in capture_scene(window,payload)['unsupported'])
    actor.SetOrientation(0,0,10)
    assert any('Individual layer transforms' in w for w in capture_scene(window,payload)['unsupported'])
    actor.SetOrientation(0,0,0);actor.SetScale(1.2,1.,1.)
    assert any('Individual layer transforms' in w for w in capture_scene(window,payload)['unsupported'])
    window._force_close=True;window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_restore_user_placement_and_water_with_terrain(qtbot,tmp_path):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.project_scene import capture_scene,restore_scene
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    from echodzpro.scene3d.water_level import water_level
    from test_scene3d_curtain_integration import scene_payload
    from test_scene3d_project_terrain import sample
    payload=scene_payload();a=create_window(payload);qtbot.addWidget(a);a.show();a._vtk_widget.Initialize()
    terrain=sample()._terrain_data
    a._install_terrain(terrain,build_terrain_actors(terrain),False)
    a._apply_vertical_placement(place_navigation([[0,0,0]],elevation_m=125.,navigation_datum='EGM2008',
                                  terrain_datum='EGM2008',provenance='survey 2024'))
    a._apply_water_level(water_level(123.,'EGM2008','gauge 2024',terrain_datum='EGM2008'))
    row,actor,opacity=next(x for x in a._scene_layers if x[0].parent().text(0)=='Water level')
    opacity.setValue(42);row.setCheckState(0,Qt.CheckState.Unchecked)
    stage=tmp_path/'stage';stage.mkdir();state=capture_scene(a,payload,resource_root=stage)
    assert state['vertical_state']['navigation']['provenance']=='survey 2024'
    assert state['vertical_state']['water']['opacity']==42 and not state['vertical_state']['water']['visible']
    assert not any('placement' in warning or 'Water level' in warning for warning in state['unsupported'])
    b=create_window(payload);qtbot.addWidget(b);b.show();b._vtk_widget.Initialize()
    warnings=restore_scene(b,payload,state)
    assert not warnings
    assert b._vertical_placement.reference=='EGM2008' and b._vertical_placement.points[0,2]==125
    assert b._water_level.provenance=='gauge 2024' and b._water_level.elevation_m==123
    row,actor,opacity=next(x for x in b._scene_layers if x[0].parent().text(0)=='Water level')
    assert opacity.value()==42 and not actor.GetVisibility()
    bad=copy.deepcopy(state);bad['vertical_state']['navigation']['reference']='ellipsoid'
    c=create_window(payload);qtbot.addWidget(c);c.show();c._vtk_widget.Initialize()
    warnings=restore_scene(c,payload,bad)
    assert c._vertical_placement is None and any('datum does not match' in w for w in warnings)
    c._force_close=True;c.close()
    a._force_close=True;a.close();b._force_close=True;b.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_restore_sidevu_placement(qtbot,tmp_path):
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.project_scene import capture_scene,restore_scene
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    from test_scene3d_sidevu_integration import payload as make_payload
    from test_scene3d_project_terrain import sample
    payload=make_payload();payload['tracks'][0]['entry_id']='side'
    for item in payload['sidevu']:item['entry_id']='side'
    payload.update(local_crs='Unassigned local XY (m)',origin_lon=None,origin_lat=None,local_origin_xy=[0.,0.])
    validate_payload(payload)
    a=create_window(payload);qtbot.addWidget(a);a.show();a._vtk_widget.Initialize()
    terrain=sample()._terrain_data;a._install_terrain(terrain,build_terrain_actors(terrain),False)
    a._apply_sidevu_placement(place_navigation([[0,0,0]],elevation_m=124.,navigation_datum='EGM2008',
                                terrain_datum='EGM2008',provenance='survey 2024'))
    stage=tmp_path/'stage';stage.mkdir();state=capture_scene(a,payload,resource_root=stage)
    assert state['vertical_state']['sidevu']['height']==124.
    b=create_window(payload);qtbot.addWidget(b);b.show();b._vtk_widget.Initialize()
    warnings=restore_scene(b,payload,state)
    assert not warnings
    assert b._sidevu_placement.reference=='EGM2008' and b._sidevu_placement.points[0,2]==124
    assert any(r.parent().text(0)=='SideVu plan' and actor.GetVisibility() for r,actor,_ in b._scene_layers)
    a._force_close=True;a.close();b._force_close=True;b.close()
