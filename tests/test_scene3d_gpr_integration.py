import os
import copy
import numpy as np
import pytest
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.projects import Entry
from echodzpro.scene3d.launch import _payload
from echodzpro.scene3d.worker import validate_payload


def payload(zero=None,stack=None,picks=False):
    n=5
    profile=Profile(source=SourceIdentity('c'*64,'test:gpr'),modality='GPR',
        amplitudes=np.arange(8*n,dtype=float).reshape(8,n),record_ids=np.arange(n),
        amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(8.)*10,'ns')],
        coordinates=NativeCoordinates(np.arange(n,dtype=float),np.zeros(n),x_unit='m',y_unit='m'))
    entry=Entry.create('gpr','gpr.txt',profile)
    if stack is not None:
        from dataclasses import replace
        entry=replace(entry,processing=stack)
    if picks:
        from dataclasses import replace
        from echodzpro.picking import Pick
        entry=replace(entry,catalog=entry.catalog.edit(1,[(profile.key_at(i),Pick(20.)) for i in (0,1,3,4)]))
    return _payload([entry],{},entry.id,radar_options={entry.id:(.168,zero,0.)})


def test_gpr_payload_distinguishes_unknown_and_known_zero():
    instrument=payload()
    item=instrument['curtains'][0]
    assert item['radar_mode']=='instrument_relative' and 'not physical depth' in item['vertical_reference']
    assert item['velocity_m_s']==pytest.approx(1.68e8)
    assert validate_payload(instrument) is instrument
    physical=payload(zero=5.)
    assert physical['curtains'][0]['radar_mode']=='physical'
    assert validate_payload(physical) is physical


def test_gpr_processed_layer_is_separate_and_traceable():
    from echodzpro.processing import Stack
    scene=payload(stack=Stack().add('Gain',2))
    original,processed=scene['curtains']
    assert original['data_layer']=='ORIGINAL' and processed['data_layer']=='PROCESSED'
    assert processed['processing_operations']==['1: Gain']
    np.testing.assert_allclose(processed['amplitudes'],np.asarray(original['amplitudes'])*2)
    assert validate_payload(scene) is scene


def test_gpr_horizon_uses_same_instrument_reference_and_preserves_gaps():
    scene=payload(picks=True)
    horizon=scene['horizons'][0]
    assert horizon['segments']==[[0,2],[2,4]]
    assert horizon['vertical_reference']==scene['curtains'][0]['vertical_reference']
    assert all(p[2]==pytest.approx(-1.68) for p in horizon['vertices'])
    assert validate_payload(scene) is scene


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_processed_gpr_is_visible_without_overlaying_original(qtbot):
    from echodzpro.processing import Stack
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(payload(stack=Stack().add('Gain',2))))
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav,original,processed=window._scene_layers
    assert not nav[1].GetVisibility() and not original[1].GetVisibility() and processed[1].GetVisibility()
    assert window._scene_layer_metadata[id(processed[0])]['data_layer']=='PROCESSED' and 'Gain' in processed[0].toolTip(0)
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_gpr_horizon_and_its_curtain_share_isolated_frame(qtbot):
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(payload(picks=True)))
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav,radar,horizon=window._scene_layers
    assert not nav[1].GetVisibility() and radar[1].GetVisibility() and horizon[1].GetVisibility()
    assert window._measurement_frame_for(radar[1])['frame_id']==window._measurement_frame_for(horizon[1])['frame_id']
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_instrument_relative_radar_is_exclusive_and_explicit(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(payload()))
    qtbot.addWidget(window); window.show(); window._vtk_widget.Initialize()
    nav,radar=window._scene_layers
    assert radar[1].GetVisibility() and not nav[1].GetVisibility()
    lut=radar[1].GetMapper().GetLookupTable()
    assert lut.GetTableValue(0)[0] > lut.GetTableValue(255)[0]
    assert any('not physical depth' in label.text() for label in window.findChildren(QLabel))
    nav[0].setCheckState(0,Qt.CheckState.Checked)
    assert nav[1].GetVisibility() and not radar[1].GetVisibility()
    radar[0].setCheckState(0,Qt.CheckState.Checked)
    assert radar[1].GetVisibility() and not nav[1].GetVisibility()
    window._vtk_widget.close(); window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_independent_instrumental_origins_do_not_overlay(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window
    scene=payload(); second=copy.deepcopy(scene['curtains'][0])
    second.update(name='other radar',entry_id='other',active=False)
    scene['curtains'].append(second)
    window=create_window(validate_payload(scene));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav,one,two=window._scene_layers
    assert one[1].GetVisibility() and not two[1].GetVisibility()
    two[0].setCheckState(0,Qt.CheckState.Checked)
    assert two[1].GetVisibility() and not one[1].GetVisibility() and not nav[1].GetVisibility()
    window._vtk_widget.close();window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_known_gpr_zero_still_requires_common_vertical_reference(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(payload(zero=5.)))
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav,radar=window._scene_layers
    assert radar[1].GetVisibility() and not nav[1].GetVisibility()
    nav[0].setCheckState(0,Qt.CheckState.Checked)
    assert nav[1].GetVisibility() and not radar[1].GetVisibility()
    window._vtk_widget.close();window.close()
