import copy
import os
from types import SimpleNamespace

import numpy as np
import pytest

from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.projects import Entry
from echodzpro.scene3d.launch import _payload
from echodzpro.scene3d.worker import validate_payload


def scene_payload(bottom=None,processing=None,picks=False):
    n=12
    profile=Profile(source=SourceIdentity('a'*64,'test'),modality='Seismics',
        amplitudes=np.arange(8*n,dtype=float).reshape(8,n),record_ids=np.arange(n),
        amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(8.),'ms')],
        coordinates=NativeCoordinates(np.arange(n,dtype=float),np.zeros(n),x_unit='m',y_unit='m'))
    entry=Entry.create('line','line.txt',profile)
    if processing is not None:
        from dataclasses import replace
        entry=replace(entry,processing=processing)
    if picks:
        from dataclasses import replace
        from echodzpro.picking import Pick
        catalog=entry.catalog.edit(1,[(profile.key_at(i),Pick(2.)) for i in (0,1,3)])
        if picks=='hidden':catalog=catalog.properties(1,visible=False)
        entry=replace(entry,catalog=catalog)
    return _payload([entry],{},entry.id,curtain_options={entry.id:(1500.,bottom,99.,False)})


def test_curtain_payload_preserves_origin_and_rejects_bad_faces():
    payload=scene_payload()
    assert len(payload['curtains'])==1
    curtain=payload['curtains'][0]
    assert curtain['data_layer']=='ORIGINAL' and curtain['velocity_m_s']==1500
    assert len(curtain['trace_indices'])==len(curtain['vertices'])
    assert min(point[2] for point in curtain['vertices'])==pytest.approx(-5.25)
    assert validate_payload(payload) is payload
    malformed=copy.deepcopy(payload)
    malformed['curtains'][0]['faces'][0][0]=999999
    with pytest.raises(ValueError,match='curtain geometry'):
        validate_payload(malformed)
    malformed=copy.deepcopy(payload);malformed['curtains'][0]['trace_indices'][0]=-1
    with pytest.raises(ValueError,match='source trace'):
        validate_payload(malformed)
    skipped=scene_payload(bottom=1)
    assert not skipped['curtains'] and 'two-velocity' in skipped['description']


def test_payload_includes_separate_processed_layer():
    from echodzpro.processing import Stack
    payload=scene_payload(processing=Stack().add('Gain',2))
    assert [item['data_layer'] for item in payload['curtains']]==['ORIGINAL','PROCESSED']
    first,processed=payload['curtains']
    np.testing.assert_allclose(processed['amplitudes'],np.asarray(first['amplitudes'])*2)
    assert processed['processing_operations']==['1: Gain']
    assert validate_payload(payload) is payload


def test_horizon_payload_preserves_gaps_and_depth():
    payload=scene_payload(picks=True)
    horizon=payload['horizons'][0]
    assert horizon['segments']==[[0,2],[2,3]]
    assert all(point[2]==pytest.approx(-1.5) for point in horizon['vertices'])
    bad=copy.deepcopy(payload)
    bad['horizons'][0]['segments']=[[0,999]]
    with pytest.raises(ValueError,match='horizon segments'):
        validate_payload(bad)


def test_each_seismic_source_uses_its_own_display_velocity():
    from echodzpro.domain.profile import Modality
    from echodzpro.scene3d.launch import _curtain_options
    from echodzpro.ui.seismic_display import SeismicDisplay
    first=SimpleNamespace(id='one',profile=SimpleNamespace(source='first',modality=Modality.SEISMICS))
    second=SimpleNamespace(id='two',profile=SimpleNamespace(source='second',modality=Modality.SEISMICS))
    window=SimpleNamespace(session=SimpleNamespace(active=first),plot=SimpleNamespace(
        seismic_display=SeismicDisplay(water_velocity=1450),
        _display_states={('second',False):(None,None,None,None,SeismicDisplay(water_velocity=1550))}))
    options=_curtain_options(window,[first,second])
    assert options['one'][0]==1450 and options['two'][0]==1550


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_curtain_is_rendered_as_individual_layer(qtbot):
    from echodzpro.scene3d.worker import create_window
    payload=scene_payload()
    window=create_window(validate_payload(payload))
    qtbot.addWidget(window)
    window.show(); window._vtk_widget.Initialize()
    tree=window._scene_layers_tree
    assert tree.topLevelItem(1).text(0)=='Seismic curtains'
    item,actor,opacity=window._scene_layers[1]
    assert item.text(0)=='line.txt' and window._scene_layer_metadata[id(item)]['data_layer']=='ORIGINAL'
    assert actor.GetMapper().GetInput().GetNumberOfPolys()==len(payload['curtains'][0]['faces'])
    opacity.setValue(45)
    assert actor.GetProperty().GetOpacity()==pytest.approx(.45)
    window._vtk_widget.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_processed_curtain_visible_and_original_available(qtbot):
    from echodzpro.processing import Stack
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(scene_payload(processing=Stack().add('Gain',2))))
    qtbot.addWidget(window)
    window.show(); window._vtk_widget.Initialize()
    nav,original,processed=window._scene_layers
    assert not original[1].GetVisibility() and processed[1].GetVisibility()
    assert processed[0].text(0)=='line.txt' and original[0].isHidden() and not processed[0].isHidden()
    assert window._scene_layer_metadata[id(processed[0])]['data_layer']=='PROCESSED' and 'Gain' in processed[0].toolTip(0)
    window._vtk_widget.close()
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_horizon_is_rendered_as_a_separate_layer(qtbot):
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(scene_payload(picks=True)))
    qtbot.addWidget(window)
    window.show(); window._vtk_widget.Initialize()
    assert window._scene_layers_tree.topLevelItem(2).text(0)=='Horizons'
    item,actor,_=window._scene_layers[2]
    assert 'P1' in item.text(0)
    assert actor.GetMapper().GetInput().GetNumberOfLines()==1
    assert actor.GetMapper().GetInput().GetNumberOfVerts()==1
    window._vtk_widget.close(); window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_hidden_horizon_can_be_enabled_in_3d(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(scene_payload(picks='hidden')))
    qtbot.addWidget(window); window.show(); window._vtk_widget.Initialize()
    item,actor,_=window._scene_layers[-1]
    assert not actor.GetVisibility()
    item.setCheckState(0,Qt.CheckState.Checked)
    assert actor.GetVisibility()
    window._vtk_widget.close(); window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_vertical_placement_is_explicit_and_applies_to_all_relative_layers(qtbot):
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    from echodzpro.scene3d.worker import create_window
    # The display is relative until a documented matching datum is supplied.
    window=create_window(validate_payload(scene_payload()))
    qtbot.addWidget(window)
    window.show(); window._vtk_widget.Initialize()
    nav,curtain=window._scene_layers
    assert nav[1].GetPosition()[2]==0 and curtain[1].GetPosition()[2]==0
    placement=place_navigation(np.zeros((1,3)),elevation_m=120.,navigation_datum='EGM2008',
                               terrain_datum='EGM2008',provenance='Survey report')
    # Use a small local GeoTIFF through the public load path in other tests;
    # install via the same internal callback here to exercise all layer types.
    terrain=Terrain(np.array([[0.,0.,100.],[1.,0.,100.],[0.,1.,100.]]),
                    np.array([[0,1,2]]),'Synthetic DEM','EGM2008',(),(0,0))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    assert not nav[1].GetVisibility() and not curtain[1].GetVisibility()
    window._apply_vertical_placement(placement)
    assert all(record[1].GetVisibility() for record in window._scene_layers)
    assert nav[1].GetPosition()[2]==120 and curtain[1].GetPosition()[2]==120
    from PySide6.QtWidgets import QDoubleSpinBox
    exaggeration=window.findChild(QDoubleSpinBox,'verticalExaggeration3D')
    exaggeration.setValue(2.)
    assert nav[1].GetPosition()[2]==240 and curtain[1].GetPosition()[2]==240
    assert curtain[1].GetScale()[2]==2 and window._scene_layers[-1][1].assembly.GetScale()[2]==2
    assert terrain.vertices[0,2]==100
    # Loading another DEM invalidates the previously declared reference.
    other=Terrain(np.array([[0.,0.,200.],[1.,0.,200.],[0.,1.,200.]]),
                  np.array([[0,1,2]]),'Other DEM','Unknown vertical datum',(),(0,0))
    window._install_terrain(other,build_terrain_actors(other),False)
    assert window._vertical_placement is None
    assert nav[1].GetPosition()[2]==0 and curtain[1].GetPosition()[2]==0
    assert not nav[1].GetVisibility() and not curtain[1].GetVisibility()
    assert window._scene_layers[-1][1].GetVisibility()
    window._vtk_widget.close()
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_vertical_placement_preserves_original_processed_visibility(qtbot):
    from echodzpro.processing import Stack
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(scene_payload(processing=Stack().add('Gain',2))))
    qtbot.addWidget(window); window.show(); window._vtk_widget.Initialize()
    nav,original,processed=window._scene_layers
    assert not original[1].GetVisibility() and processed[1].GetVisibility()
    terrain=Terrain(np.array([[0.,0.,100.],[1.,0.,100.],[0.,1.,100.]]),
                    np.array([[0,1,2]]),'Synthetic DEM','EGM2008',(),(0,0))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    placement=place_navigation(np.zeros((1,3)),elevation_m=120.,navigation_datum='EGM2008',
                               terrain_datum='EGM2008',provenance='Survey report')
    window._apply_vertical_placement(placement)
    assert nav[1].GetVisibility() and not original[1].GetVisibility() and processed[1].GetVisibility()
    window._vtk_widget.close(); window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_measurement_uses_physical_units_despite_vertical_exaggeration(qtbot):
    from PySide6.QtWidgets import QDoubleSpinBox
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(scene_payload()))
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    curtain=window._scene_layers[1][1]
    class Picker:
        def __init__(self):self.position=(0.,0.,0.)
        def Pick(self,*args):return True
        def GetActor(self):return curtain
        def GetPickPosition(self):return self.position
    picker=Picker();tool=window._measurement_tool;tool.picker=picker
    camera_style=window._vtk_interactor.GetInteractorStyle()
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(2.)
    window._measurement_button.setChecked(True)
    assert window._vtk_interactor.GetInteractorStyle()!=camera_style
    tool._click(None,None);picker.position=(3.,4.,-20.);tool._click(None,None)
    assert tool.last_measurement.distance_m==pytest.approx(np.sqrt(125.))
    assert tool.last_measurement.vertical_m==pytest.approx(-10.)
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(3.)
    assert tool.last_measurement.distance_m==pytest.approx(np.sqrt(125.)) and tool.actor.GetVisibility()
    assert tool.line.GetPoint2()==pytest.approx((3.,4.,-30.))
    window._measurement_button.setChecked(False)
    assert window._vtk_interactor.GetInteractorStyle()==camera_style
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_measurement_picks_actual_vtk_curtain(qtbot):
    from echodzpro.scene3d.worker import create_window
    scene=scene_payload();window=create_window(validate_payload(scene))
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._vtk_widget.GetRenderWindow().Render()
    window._measurement_button.setChecked(True)
    renderer=window._vtk_renderer;interactor=window._vtk_interactor
    item=scene['curtains'][0];vertices=np.asarray(item['vertices']);faces=np.asarray(item['faces'])
    # Project two triangle centres using the actual VTK camera and pick them.
    selected=(faces[len(faces)//3],faces[2*len(faces)//3])
    for face in selected:
        x,y,z=vertices[face].mean(axis=0)
        renderer.SetWorldPoint(float(x),float(y),float(z),1.)
        renderer.WorldToDisplay()
        px,py,_=renderer.GetDisplayPoint()
        interactor.SetEventPosition(int(round(px)),int(round(py)))
        window._measurement_tool._click(interactor,'LeftButtonPressEvent')
    result=window._measurement_tool.last_measurement
    assert result is not None and result.distance_m>0
    window.close()
