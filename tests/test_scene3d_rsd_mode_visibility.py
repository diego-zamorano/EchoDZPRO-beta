"""Independent synthetic tests of RSD acquisition identity and visibility."""
from copy import deepcopy
import os
import pytest

from echodzpro.scene3d.worker import validate_payload


def example():
    tracks=[];curtains=[];sides=[];modes={}
    for index,recording in enumerate(('a'*64,'b'*64)):
        modes[recording]='Traditional'
        for modality in ('Traditional','ClearVu','SideVu'):
            key=f'{index}-{modality}'
            tracks.append(dict(name='same name.RSD',entry_id=key,recording_id=recording,modality=modality,
                points=[[0.,index,0.],[1.,index,0.]],positions=[0,1],segments=[[0,2]],
                active=index==0 and modality=='Traditional',color='#ffffff'))
            if modality=='SideVu':
                for side in ('Port','Starboard'):
                    sides.append(dict(name='same name.RSD',entry_id=key,recording_id=recording,side=side,
                        data_layer='ORIGINAL',depth_method='recorded bottom',
                        vertical_reference='Relative zero plane; not water level or a vertical datum',
                        interpretation='native intensity',resolution_m=2.,processing=None,
                        points=[[0.,index,0.],[1.,index,0.]],amplitudes=[2.,3.]))
            else:
                curtains.append(dict(name='same name.RSD',entry_id=key,recording_id=recording,
                    modality=modality,data_layer='ORIGINAL',active=index==0 and modality=='Traditional',
                    display_reversed=False,vertical_reference='Relative acoustic range; not physical depth or vertical datum',
                    vertical_quantity='Relative acoustic range, not verified physical depth or bathymetry',
                    amplitude_interpretation='native counts',palette_name='Thermal',colors=[[0,0,0]]*256,
                    display_levels=[0.,5.],vertices=[[0.,index,0.],[1.,index,0.],[0.,index,-1.]],
                    faces=[[0,1,2]],amplitudes=[1.,2.,3.],clip=3.,reference_z_m=0.,clip_percentile=99.))
    return dict(version=1,tracks=tracks,curtains=curtains,sidevu=sides,rsd_modes=modes)


def test_rsd_identity_must_match_its_track_and_mode():
    data=example();assert validate_payload(data) is data
    for collection in ('curtains','sidevu'):
        bad=deepcopy(data);bad[collection][0]['recording_id']='b'*64
        with pytest.raises(ValueError,match='identity'):validate_payload(bad)
        bad=deepcopy(data);del bad[collection][0]['recording_id']
        with pytest.raises(ValueError,match='identity'):validate_payload(bad)
    bad=deepcopy(data);bad['rsd_modes']['c'*64]='Traditional'
    with pytest.raises(ValueError,match='mode'):validate_payload(bad)
    bad=deepcopy(data);bad['tracks'][0]['recording_id']='not a digest'
    with pytest.raises(ValueError,match='identity'):validate_payload(bad)


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_two_recordings_modes_are_independent_and_side_overlay_is_explicit(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLabel
    from echodzpro.scene3d.worker import create_window
    window=create_window(validate_payload(example()));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    metadata=window._scene_layer_metadata
    records={metadata[id(row)].get('entry_id'):(row,actor) for row,actor,_ in window._scene_layers
             if metadata[id(row)].get('kind')=='curtain'}
    assert records['0-Traditional'][0].text(0).startswith('Traditional — ')
    assert records['0-ClearVu'][0].text(0).startswith('ClearVu — ')
    sides=[(row,actor) for row,actor,_ in window._scene_layers if row.parent().text(0)=='SideVu plan']
    assert records['0-Traditional'][1].GetVisibility() and not records['1-Traditional'][1].GetVisibility()
    records['1-Traditional'][0].setCheckState(0,Qt.CheckState.Checked)
    assert records['1-Traditional'][1].GetVisibility()
    assert not records['0-ClearVu'][1].GetVisibility() and not any(actor.GetVisibility() for _,actor in sides)
    records['0-ClearVu'][0].setCheckState(0,Qt.CheckState.Checked)
    assert records['0-ClearVu'][1].GetVisibility() and not records['0-Traditional'][1].GetVisibility()
    assert records['1-Traditional'][1].GetVisibility()
    group=records['0-ClearVu'][0].parent()
    group.setCheckState(0,Qt.CheckState.Unchecked);group.setCheckState(0,Qt.CheckState.Checked)
    assert records['0-ClearVu'][1].GetVisibility() and not records['0-Traditional'][1].GetVisibility()
    assert window._rsd_modes_current['a'*64]=='ClearVu'
    # The actual viewer retains the dialog on close and reopens it unchanged.
    window._retain_on_close=True;window.close();window.show()
    assert records['0-ClearVu'][1].GetVisibility() and not records['0-Traditional'][1].GetVisibility()
    port=next((row,actor) for row,actor in sides if metadata[id(row)].get('entry_id')=='0-SideVu')
    port[0].setCheckState(0,Qt.CheckState.Checked)
    assert port[1].GetVisibility() and records['0-ClearVu'][1].GetVisibility()
    assert records['1-Traditional'][1].GetVisibility()
    assert window._measurement_frame_for(port[1])['frame_id']!=window._measurement_frame_for(records['0-ClearVu'][1])['frame_id']
    assert any('no established vertical relation' in label.text() for label in window.findChildren(QLabel))
    records['1-ClearVu'][0].setCheckState(0,Qt.CheckState.Checked)
    assert records['1-ClearVu'][1].GetVisibility() and not records['1-Traditional'][1].GetVisibility()
    assert records['0-ClearVu'][1].GetVisibility() and port[1].GetVisibility()
    window._force_close=True;window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_legacy_equal_names_are_not_associated_without_recording_id(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window
    data=example();data.pop('rsd_modes')
    for key in ('tracks','curtains','sidevu'):
        for item in data[key]:item.pop('recording_id')
    window=create_window(validate_payload(data));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    meta=window._scene_layer_metadata
    records={meta[id(row)].get('entry_id'):(row,actor) for row,actor,_ in window._scene_layers
             if meta[id(row)].get('kind')=='curtain'}
    records['0-Traditional'][0].setCheckState(0,Qt.CheckState.Checked)
    records['1-ClearVu'][0].setCheckState(0,Qt.CheckState.Checked)
    assert records['0-Traditional'][1].GetVisibility() and records['1-ClearVu'][1].GetVisibility()
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_initial_and_category_enforce_one_channel_and_processing_variant_per_recording(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window
    data=example()
    old_track=next(t for t in data['tracks'] if t['entry_id']=='1-Traditional')
    data['tracks'].append(dict(old_track,entry_id='1-Traditional-2'))
    old=next(c for c in data['curtains'] if c['entry_id']=='1-Traditional')
    data['curtains'].append(dict(old,entry_id='1-Traditional-2'))
    data['curtains'].append(dict(old,data_layer='PROCESSED',processing_operations=['Gain']))
    window=create_window(validate_payload(data));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    meta=window._scene_layer_metadata
    rows=[(row,actor,meta[id(row)]) for row,actor,_ in window._scene_layers
          if meta[id(row)].get('kind')=='curtain']
    b=[(row,actor,m) for row,actor,m in rows if m['recording_id']=='b'*64]
    assert not any(actor.GetVisibility() for _,actor,_ in b)
    next(row for row,_,m in b if m['data_layer']=='PROCESSED').setCheckState(0,Qt.CheckState.Checked)
    assert sum(bool(actor.GetVisibility()) for _,actor,_ in b)==1
    assert next(m for _,actor,m in b if actor.GetVisibility())['data_layer']=='PROCESSED'
    group=b[0][0].parent();group.setCheckState(0,Qt.CheckState.Unchecked)
    group.setCheckState(0,Qt.CheckState.Checked)
    for recording in ('a'*64,'b'*64):
        selected=[m for _,actor,m in rows if m['recording_id']==recording and actor.GetVisibility()]
        assert len(selected)==1 and selected[0]['modality']=='Traditional'
    assert next(m for _,actor,m in b if actor.GetVisibility())['data_layer']=='PROCESSED'
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_active_sidevu_starts_paired_while_other_recording_keeps_traditional(qtbot):
    from echodzpro.scene3d.worker import create_window
    data=example();data['rsd_modes']['a'*64]='SideVu'
    for track in data['tracks']:track['active']=track['entry_id']=='0-SideVu'
    for curtain in data['curtains']:curtain['active']=False
    window=create_window(validate_payload(data));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    meta=window._scene_layer_metadata
    visible=[meta[id(row)] for row,actor,_ in window._scene_layers if actor.GetVisibility() and row.parent().text(0)!='Navigation']
    assert sum(m.get('entry_id')=='0-SideVu' for m in visible)==2
    assert not any(m.get('entry_id')=='1-Traditional' for m in visible)
    assert not any(m.get('entry_id') in ('0-Traditional','0-ClearVu','1-ClearVu') for m in visible)
    window.close()


@pytest.mark.skipif(not all(os.getenv(k) for k in ('ECHODZPRO_TEST_3D','ECHODZPRO_TEST_RSD','ECHODZPRO_TEST_RSD_SECOND')),
                    reason='Native VTK and two real RSD recordings required')
def test_two_real_rsd_channels_switch_independently_and_keep_sources(qtbot,tmp_path):
    import hashlib
    from pathlib import Path
    from types import SimpleNamespace
    import numpy as np
    from PySide6.QtCore import Qt
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _all_side_inputs,_inputs,_payload
    from echodzpro.scene3d.worker import create_window
    from echodzpro.ui.palettes import RSD_DEFAULT,palette
    paths=[Path(os.environ[k]) for k in ('ECHODZPRO_TEST_RSD','ECHODZPRO_TEST_RSD_SECOND')]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(path) for path in paths];entries=[]
    for i,path in enumerate(paths):
        for entry in import_rsd(path,cache_directory=tmp_path).project.entries:
            if entry.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU,Modality.SIDEVU):
                profile=entry.profile.take_traces(np.arange(min(256,entry.profile.shape[1])))
                entries.append(Entry.create(f'{i}-{profile.source.stream}',path,profile))
    active=next(e for e in entries if e.path==paths[0] and e.profile.modality is Modality.TRADITIONAL)
    context=SimpleNamespace(session=SimpleNamespace(active=active,entries=entries),
        track_plot=SimpleNamespace(source_reference=lambda p:'EPSG:4326'))
    inputs=_inputs(context)
    options={e.id:(RSD_DEFAULT,palette(RSD_DEFAULT).tolist(),None,0.,1.) for e in entries
             if e.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU)}
    payload=_payload(*inputs,side_inputs=_all_side_inputs(context),sonar_options=options)
    window=create_window(validate_payload(payload));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    meta=window._scene_layer_metadata;groups={}
    for row,actor,_ in window._scene_layers:
        data=meta[id(row)];recording=data.get('recording_id')
        if recording is not None:groups.setdefault(recording,[]).append((row,actor,data))
    assert len(groups)==2
    for values in groups.values():
        assert any(data.get('modality')=='Traditional' and actor.GetVisibility() for _,actor,data in values)
        assert not any(data.get('modality') in ('ClearVu','SideVu') and actor.GetVisibility() for _,actor,data in values)
    first=active.profile.source.sha256;second=next(key for key in groups if key!=first)
    clear=next((row,actor) for row,actor,data in groups[first] if data.get('modality')=='ClearVu' and data.get('kind')=='curtain')
    clear[0].setCheckState(0,Qt.CheckState.Checked)
    side=next((row,actor) for row,actor,data in groups[first] if data.get('modality')=='SideVu')
    side[0].setCheckState(0,Qt.CheckState.Checked)
    assert clear[1].GetVisibility() and side[1].GetVisibility()
    assert any(data.get('modality')=='Traditional' and actor.GetVisibility() for _,actor,data in groups[second])
    assert not any(data.get('modality')=='Traditional' and actor.GetVisibility() for _,actor,data in groups[first])
    labels=window._profile_label_actors
    clear_id=meta[id(clear[0])]['entry_id'];side_id=meta[id(side[0])]['entry_id']
    other_id=next(data['entry_id'] for _,actor,data in groups[second]
                  if data.get('modality')=='Traditional' and data.get('kind')=='curtain' and actor.GetVisibility())
    if window._profile_labels.name(clear_id)==window._profile_labels.name(side_id):
        assert sum(bool(labels[key].GetVisibility()) for key in (clear_id,side_id))==1
    else:
        assert labels[clear_id].GetVisibility() and labels[side_id].GetVisibility()
    assert labels[other_id].GetVisibility()
    assert all(labels[key].GetPickable()==0 for key in (clear_id,side_id,other_id))
    from PySide6.QtGui import QAction
    tracks=window._track_visibility
    nav={meta[id(row)]['entry_id']:actor for row,actor,_ in window._scene_layers
         if row.parent().text(0)=='Navigation' and meta[id(row)].get('entry_id') in (clear_id,other_id)}
    assert set(nav)=={clear_id,other_id}
    other_before=(tracks.state(other_id),bool(nav[other_id].GetVisibility()))
    curtain_before=tuple(bool(actor.GetVisibility()) for _,actor,data in groups[second] if data.get('kind')=='curtain')
    def toggle_track():
        action=window._make_layer_menu(clear[0]).findChild(QAction,'toggleTrack3D')
        assert action is not None
        action.trigger()
    if not tracks.state(clear_id).requested:toggle_track()
    assert tracks.state(clear_id).requested
    toggle_track();assert not tracks.state(clear_id).requested and not nav[clear_id].GetVisibility()
    toggle_track();assert tracks.state(clear_id).requested
    assert bool(nav[clear_id].GetVisibility())==tracks.state(clear_id).visible
    assert (tracks.state(other_id),bool(nav[other_id].GetVisibility()))==other_before
    assert tuple(bool(actor.GetVisibility()) for _,actor,data in groups[second] if data.get('kind')=='curtain')==curtain_before
    assert clear[1].GetVisibility() and side[1].GetVisibility()
    assert window._measurement_frame_for(clear[1])['frame_id']!=window._measurement_frame_for(side[1])['frame_id']
    window.close();assert [digest(path) for path in paths]==before
