from dataclasses import replace
from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.airborne_surface import SurfaceReference
from echodzpro.scene3d.airborne_surface import aligned_surface_times
from echodzpro.scene3d.geometry import SceneError,build_scene
from echodzpro.scene3d.radar_curtain import airborne_curtain
from echodzpro.scene3d.launch import _payload
from echodzpro.scene3d.worker import validate_payload
from test_scene3d_airborne_integration import airborne_entry


def surface(entry,values):
    p=entry.profile
    # Deliberately reverse keys to test identity-based alignment.
    return SurfaceReference(tuple(p.key_at(i) for i in reversed(range(p.shape[1]))),list(reversed(values)))


def test_surface_geometry_uses_explicit_trace_identity_and_signed_time():
    entry=airborne_entry();p=entry.profile;ref=surface(entry,[0,10,np.nan,20])
    times=aligned_surface_times(p,ref);np.testing.assert_allclose(times,[0,10,np.nan,20],equal_nan=True)
    track=build_scene([entry],{},entry.id,max_points=64).tracks[0]
    common=dict(velocity_m_s=1e8,reference_z_m=0,vertical_reference='relative',
                delay_provenance='explicit test',surface_ns=times)
    stored=airborne_curtain(p,track,delay_mode='stored_axis',**common)
    delayed=airborne_curtain(p,track,delay_mode='add_header_delay',**common)
    z=stored.vertices.reshape(8,4,3)[:,:,2]
    expected=-(np.arange(-2,6)[:,None]*10-np.array([0,10,np.nan,20])[None,:])*.05
    np.testing.assert_allclose(z,expected,equal_nan=True)
    np.testing.assert_allclose(stored.vertices,delayed.vertices,equal_nan=True)
    np.testing.assert_array_equal(stored.faces,delayed.faces)
    assert len(stored.faces)>0 and np.all((stored.faces%4)<2)


def test_surface_gaps_in_decimated_track_are_not_bridged():
    entry=airborne_entry();p=entry.profile;times=aligned_surface_times(p,surface(entry,[0,np.nan,20,30]))
    track=build_scene([entry],{},entry.id,max_points=2).tracks[0]
    result=airborne_curtain(p,track,velocity_m_s=1e8,reference_z_m=0,vertical_reference='relative',
        delay_mode='stored_axis',delay_provenance='test',surface_ns=times)
    assert len(result.faces)==0
    with pytest.raises(SceneError,match='identities|match'):
        aligned_surface_times(p,SurfaceReference([p.key_at(0),p.key_at(1)],[0,1]))
    from echodzpro.domain import TraceKey
    wrong=SurfaceReference([p.key_at(0),p.key_at(1),p.key_at(2),TraceKey(p.source,99999)],[0,1,2,3])
    with pytest.raises(SceneError,match='identities'):
        aligned_surface_times(p,wrong)


def test_scene_surface_mode_preserves_gaps_and_processed_geometry():
    from echodzpro import radar_filters
    from echodzpro.processing import Stack
    entry=airborne_entry();ref=surface(entry,[0,10,np.nan,20])
    entry=replace(entry,surface_reference=ref,surface_csv_sha256='a'*64,processing=Stack().add(radar_filters.DC,()))
    timing={entry.id:('add_header_delay','documented hypothesis','surface_relative',ref,'a'*64)}
    scene=_payload([entry],{},entry.id,radar_options={entry.id:(.168,None,0.)},airborne_timing=timing)
    assert validate_payload(scene) is scene and len(scene['curtains'])==2
    a,b=scene['curtains'];assert a['airborne_reference']=='surface_relative'
    assert 'not elevation' in a['vertical_reference'] and 'a'*64 in a['surface_provenance']
    np.testing.assert_allclose(a['vertices'],b['vertices']);assert a['faces']==b['faces']
    assert all(v[0]<2 for v in a['vertices'])
    import copy
    invalid=copy.deepcopy(scene);del invalid['curtains'][0]['surface_provenance']
    with pytest.raises(ValueError,match='curtain provenance'):validate_payload(invalid)


def test_invalid_surface_does_not_fall_back_to_instrument_view():
    entry=airborne_entry();timing={entry.id:('stored_axis',None,'surface_relative',None,None)}
    result=_payload([entry],{},entry.id,radar_options={entry.id:(.168,None,0.)},airborne_timing=timing)
    assert not result['curtains'] and 'surface-relative radar omitted' in result['description']


def test_active_2d_surface_selection_is_used_by_scene(qtbot):
    from echodzpro.projects import Project
    from echodzpro.scene3d.launch import snapshot
    from echodzpro.ui.main import MainWindow
    entry=airborne_entry();reference=surface(entry,[0,10,np.nan,20])
    project=Project([entry]);project.set_surface_reference(entry.id,reference,csv_sha256='b'*64)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False));window.attach_project(project)
    before=snapshot(window);assert before['curtains'][0].get('airborne_reference') is None
    window.actions['show_surface_relative'].trigger();assert window.plot.airborne_surface_active
    after=snapshot(window);assert after['curtains'][0]['airborne_reference']=='surface_relative'
    assert 'b'*64 in after['curtains'][0]['surface_provenance']


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_surface_view_is_isolated_and_labelled(qtbot):
    from PySide6.QtWidgets import QLabel
    from echodzpro.scene3d.worker import create_window
    entry=airborne_entry();ref=surface(entry,[0,10,np.nan,20]);entry=replace(entry,surface_reference=ref)
    scene=_payload([entry],{},entry.id,radar_options={entry.id:(.168,None,0.)},
        airborne_timing={entry.id:('stored_axis',None,'surface_relative',ref,None)})
    window=create_window(scene);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav,air=window._scene_layers
    assert not nav[1].GetVisibility() and air[1].GetVisibility()
    assert air[0].text(0)=='air.99T' and 'surface-relative' in air[0].toolTip(0) and 'Project surface reference' in air[0].toolTip(0)
    assert any('not elevation, topographic correction' in label.text() for label in window.findChildren(QLabel))
    assert window._measurement_frame_for(air[1])['frame_id'].startswith('isolated-')
    window.close()
