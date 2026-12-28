import os
import struct
from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.projects import Entry
from echodzpro.scene3d.launch import _payload
from echodzpro.scene3d.worker import validate_payload


def airborne_entry():
    n=4
    headers=bytearray(154*n)
    for j in range(n):struct.pack_into('<f',headers,j*154+34,float(j*10))
    profile=Profile(source=SourceIdentity('d'*64,'air:reflex:99'),modality='Airborne radar',
        amplitudes=np.arange(8*n,dtype=float).reshape(8,n),record_ids=np.arange(n),
        amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(-2,6,dtype=float)*10,'ns')],
        coordinates=NativeCoordinates(np.arange(n,dtype=float),np.zeros(n),x_unit='m',y_unit='m'),
        trace_headers=bytes(headers),companion_sha256='e'*64)
    entry=Entry.create('air','air.99T',profile)
    return entry


def payload(mode='stored_axis'):
    entry=airborne_entry()
    timing={entry.id:(mode,'documented hypothesis' if mode=='add_header_delay' else None)}
    return _payload([entry],{},entry.id,radar_options={entry.id:(.168,None,0.)},airborne_timing=timing)


def test_airborne_signed_time_and_optional_delay_are_explicit():
    stored=payload(); shifted=payload('add_header_delay')
    a,b=stored['curtains'][0],shifted['curtains'][0]
    assert a['delay_mode']=='stored_axis' and b['delay_mode']=='add_header_delay'
    assert 'not physical depth' in a['vertical_reference']
    assert max(p[2] for p in a['vertices'])>0
    assert a['vertices']!=b['vertices']
    assert validate_payload(stored) is stored and validate_payload(shifted) is shifted


@pytest.mark.parametrize('mode',['stored_axis','add_header_delay'])
def test_processed_airborne_matches_native_filter_and_keeps_geometry(mode):
    from dataclasses import replace
    from echodzpro import radar_filters
    from echodzpro.processing import Stack
    entry=airborne_entry();entry=replace(entry,processing=Stack().add(radar_filters.DC,()))
    timing={entry.id:(mode,'documented hypothesis' if mode=='add_header_delay' else None)}
    scene=_payload([entry],{},entry.id,radar_options={entry.id:(.168,None,0.)},airborne_timing=timing)
    assert validate_payload(scene) is scene
    original,processed=scene['curtains']
    assert processed['data_layer']=='PROCESSED' and processed['processing_operations']==['1: Radar remove DC']
    np.testing.assert_array_equal(processed['vertices'],original['vertices'])
    np.testing.assert_array_equal(processed['faces'],original['faces'])
    actual=np.asarray(processed['amplitudes']);raw=np.asarray(original['amplitudes'])
    # Eight native rows and four traces; each column is demeaned independently.
    np.testing.assert_allclose(actual,raw-np.tile(np.mean(entry.profile.amplitudes,axis=0),8))


def test_processed_airborne_memory_budget_and_cancellation():
    from dataclasses import replace
    from echodzpro import radar_filters
    from echodzpro.processing import Stack
    from echodzpro.scene3d.geometry import build_scene,SceneError
    from echodzpro.scene3d.processed_radar import prepare_processed_airborne
    entry=airborne_entry();entry=replace(entry,processing=Stack().add(radar_filters.DC,()))
    track=build_scene([entry],{},entry.id,max_points=64).tracks[0]
    with pytest.raises(SceneError,match='memory budget'):
        prepare_processed_airborne(entry,track,velocity_m_s=1.68e8,delay_mode='stored_axis',delay_provenance=None,max_work_bytes=100)
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        prepare_processed_airborne(entry,track,velocity_m_s=1.68e8,delay_mode='stored_axis',delay_provenance=None,check=cancel)


def test_processed_airborne_segmented_filter_matches_2d_grid():
    from dataclasses import replace
    from echodzpro import spatial
    from echodzpro.processing import Stack
    n=8;raw=np.tile(np.arange(n,dtype=float),(8,1))
    profile=Profile(source=SourceIdentity('a'*64,'air:reflex:00'),modality='Airborne radar',
        amplitudes=raw,record_ids=np.arange(n),amplitude_unit='raw',
        sample_axes=[Axis('two_way_time',np.arange(8.)*10,'ns')],
        coordinates=NativeCoordinates(np.arange(n,dtype=float),np.zeros(n),x_unit='m',y_unit='m',crs='EPSG:32718'),
        trace_headers=bytes(154*n),companion_sha256='b'*64)
    stack=Stack().add(spatial.SEG_MEAN,(3,50,32718))
    entry=replace(Entry.create('air','air.00T',profile),processing=stack)
    scene=_payload([entry],{profile.source:'EPSG:32718'},entry.id,radar_options={entry.id:(.168,None,0.)})
    assert validate_payload(scene) is scene
    expected=spatial.grid(stack,profile,np.arange(8),np.arange(n))
    np.testing.assert_allclose(scene['curtains'][1]['amplitudes'],expected.ravel())


def test_airborne_timing_is_selected_per_source():
    from echodzpro.domain.profile import Modality
    from echodzpro.scene3d.airborne_delay_ui import AirborneDelaySelection
    from echodzpro.scene3d.launch import _airborne_timing
    one=SimpleNamespace(id='one',profile=SimpleNamespace(source='a',modality=Modality.AIRBORNE))
    two=SimpleNamespace(id='two',profile=SimpleNamespace(source='b',modality=Modality.AIRBORNE))
    window=SimpleNamespace(_airborne_3d_timing={'b':AirborneDelaySelection('add_header_delay','survey notes')})
    options=_airborne_timing(window,[one,two])
    assert options['one']==('stored_axis',None)
    assert options['two']==('add_header_delay','survey notes')


def test_airborne_timing_action_stores_documented_choice(qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog
    from echodzpro.projects import Project
    from echodzpro.scene3d.airborne_delay_ui import AirborneDelaySelection
    from echodzpro.scene3d.launch import _airborne_timing
    from echodzpro.ui.main import MainWindow
    import echodzpro.scene3d.airborne_delay_ui as dialogs
    class FakeDialog:
        def __init__(self,parent,has_reflex_headers=False):
            assert has_reflex_headers
            self.selection=AirborneDelaySelection('add_header_delay','survey notes')
        def exec(self):return QDialog.DialogCode.Accepted
    monkeypatch.setattr(dialogs,'AirborneDelayDialog',FakeDialog)
    w=MainWindow();qtbot.addWidget(w,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    entry=airborne_entry();w.attach_project(Project([entry]))
    assert w.actions['airborne_3d_timing'].isEnabled()
    w.configure_airborne_3d_timing()
    assert _airborne_timing(w,w.session.entries)[entry.id]==('add_header_delay','survey notes')


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_airborne_instrument_view_is_isolated(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(payload()))
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav,air=window._scene_layers
    assert not nav[1].GetVisibility() and air[1].GetVisibility()
    assert air[0].text(0)=='air.99T' and 'not physical depth' in air[0].toolTip(0)
    assert any('not physical depth' in label.text() for label in window.findChildren(QLabel))
    nav[0].setCheckState(0,Qt.CheckState.Checked)
    assert nav[1].GetVisibility() and not air[1].GetVisibility()
    window._vtk_widget.close();window.close()
