import copy
import math
import os
import pytest

from echodzpro.scene3d.profile_labels import prepare_profile_labels,ProfileLabelSet


class Actor:
    def __init__(self):self.text=None;self.point=None;self.visible=None;self.pickable=True
    def PickableOff(self):self.pickable=False
    def SetInput(self,value):self.text=value
    def SetPosition(self,*value):self.point=value
    def SetVisibility(self,value):self.visible=bool(value)


def track(key='id',name='profile.txt'):
    return {'entry_id':key,'name':name,'points':[[1.,2.,0.],[2.,3.,0.],[3.,4.,0.],[9.,9.,0.]],
            'positions':[1,2,3,10],'segments':[[0,3],[3,4]]}


def test_anchor_is_original_trace_in_longest_valid_segment_and_input_unchanged():
    tracks=[track()];before=copy.deepcopy(tracks)
    result=prepare_profile_labels(tracks)
    assert len(result.anchors)==1 and not result.omitted
    anchor=result.anchors[0]
    assert (anchor.entry_id,anchor.position,anchor.source_position)==('id',(2.,3.,0.),2)
    assert tracks==before


def test_omits_missing_navigation_and_reports_budget_without_filling_gap():
    bad=track('missing');bad['points']=[[math.nan,2.,0.]]*4
    one=track('one');two=track('two')
    result=prepare_profile_labels([bad,one,two],max_labels=1)
    assert [a.entry_id for a in result.anchors]==['one']
    assert result.omitted==(('missing','No finite navigation point in a valid segment.'),
                            ('two','Profile label budget exceeded.'))
    bad['points'][1]=[5.,6.,0.]
    result=prepare_profile_labels([bad])
    assert result.anchors[0].position==(5.,6.,0.) and result.anchors[0].source_position==2


def test_rejects_ambiguous_identity_segments_and_work_budget():
    with pytest.raises(ValueError,match='Duplicate'):prepare_profile_labels([track(),track()])
    bad=track();bad['segments']=[[0,3],[2,4]]
    with pytest.raises(ValueError,match='segment'):prepare_profile_labels([bad])
    with pytest.raises(ValueError,match='budget'):prepare_profile_labels([track()],max_navigation_points=3)
    bad=track();bad['positions']=[1,2]
    with pytest.raises(ValueError,match='positions'):prepare_profile_labels([bad])


def test_session_labels_separate_identity_alias_visibility_and_reference_from_source():
    tracks=[track('one','original 1.txt'),track('two','original 2.txt')]
    before=copy.deepcopy(tracks);prep=prepare_profile_labels(tracks)
    labels=ProfileLabelSet(prep,actor_factory=Actor);actors=dict(labels.actors)
    assert all(a.visible and not a.pickable for a in actors.values())
    labels.set_name('one','Local alias')
    assert actors['one'].text=='Local alias' and labels.anchor('one').original_name=='original 1.txt'
    labels.set_visible('one',False);labels.set_all_visible(False);labels.set_all_visible(True)
    assert not actors['one'].visible and actors['two'].visible
    labels.set_layer_visible('two',False);labels.set_visible('two',True)
    assert not actors['two'].visible
    labels.set_layer_visible('two',True);assert actors['two'].visible
    labels.set_display_height('one',-4.);labels.set_vertical_transform(2.,origin=1.)
    assert actors['one'].point==(2.,3.,-9.) and actors['two'].point==(2.,3.,-1.)
    assert labels.anchor('one').position==(2.,3.,0.) and tracks==before


def test_rejects_invalid_changes_without_changing_existing_label():
    labels=ProfileLabelSet(prepare_profile_labels([track()]),actor_factory=Actor)
    actor=dict(labels.actors)['id'];original=(actor.text,actor.point,actor.visible)
    for invalid in ('','hello\nworld','a'*257):
        with pytest.raises(ValueError):labels.set_name('id',invalid)
    with pytest.raises(ValueError):labels.set_visible('id',1)
    with pytest.raises(ValueError):labels.set_vertical_transform(0)
    with pytest.raises(ValueError):labels.set_display_height('id',float('nan'))
    with pytest.raises(ValueError):labels.set_vertical_transform(1e308,origin=1e308)
    assert (actor.text,actor.point,actor.visible)==original


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_profile_labels_follow_selected_sources_and_are_session_only(qtbot,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QInputDialog
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_rsd_mode_visibility import example

    data=example();before=copy.deepcopy(data)
    window=create_window(validate_payload(data));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    actors=window._profile_label_actors;meta=window._scene_layer_metadata
    rows={meta[id(row)].get('entry_id'):(row,actor) for row,actor,_ in window._scene_layers
          if meta[id(row)].get('kind')=='curtain'}
    assert not any(actor.GetVisibility() for actor in actors.values())
    for key in actors:
        window._profile_name_enabled[key]=True
        window._profile_labels.set_visible(key,True)
    window._sync_profile_labels()
    assert actors['0-Traditional'].GetVisibility() and not actors['0-ClearVu'].GetVisibility()
    assert actors['1-Traditional'].GetVisibility() and not actors['1-ClearVu'].GetVisibility()
    assert actors['0-Traditional'].GetPickable()==0
    rows['0-ClearVu'][0].setCheckState(0,Qt.CheckState.Checked)
    assert actors['0-ClearVu'].GetVisibility() and not actors['0-Traditional'].GetVisibility()
    assert actors['1-Traditional'].GetVisibility()
    assert window._measurement_frame_for(rows['0-ClearVu'][1])['frame_id']!=window._measurement_frame_for(rows['1-Traditional'][1])['frame_id']
    menu=window._make_layer_menu(rows['0-ClearVu'][0]);hide=menu.findChild(QAction,'toggleNames3D')
    assert hide is not None and hide.text()=='Hide names';hide.trigger()
    assert not actors['0-ClearVu'].GetVisibility() and actors['1-Traditional'].GetVisibility()
    menu=window._make_layer_menu(rows['0-ClearVu'][0]);show=menu.findChild(QAction,'toggleNames3D')
    assert show.text()=='Show names';show.trigger();assert actors['0-ClearVu'].GetVisibility()
    monkeypatch.setattr(QInputDialog,'getText',lambda *args,**kwargs:('Alias',True))
    menu=window._make_layer_menu(rows['0-ClearVu'][0]);menu.findChild(QAction,'changeLocalName3D').trigger()
    assert actors['0-ClearVu'].GetInput()=='Alias' and data['tracks'][1]['name']==before['tracks'][1]['name']
    assert actors['1-Traditional'].GetInput()==before['tracks'][3]['name']
    category=rows['0-ClearVu'][0].parent();menu=window._make_layer_menu(category)
    menu.findChild(QAction,'toggleNames3D').trigger()
    assert not actors['0-ClearVu'].GetVisibility() and not actors['1-Traditional'].GetVisibility()
    menu=window._make_layer_menu(category);menu.findChild(QAction,'toggleNames3D').trigger()
    assert actors['0-ClearVu'].GetVisibility() and actors['1-Traditional'].GetVisibility()
    side=next((row,actor) for row,actor,_ in window._scene_layers
              if row.parent().text(0)=='SideVu plan' and meta[id(row)].get('entry_id')=='0-SideVu')
    side[0].setCheckState(0,Qt.CheckState.Checked)
    assert actors['0-SideVu'].GetVisibility() and actors['0-ClearVu'].GetVisibility()
    assert window._measurement_frame_for(side[1])['frame_id']!=window._measurement_frame_for(rows['0-ClearVu'][1])['frame_id']
    light=actors['0-ClearVu'].GetTextProperty().GetColor()
    window._scene_theme_button.setChecked(True);dark=actors['0-ClearVu'].GetTextProperty().GetColor()
    assert max(light)<.3 and min(dark)>.9
    window._retain_on_close=True;window.close();window.show()
    assert actors['0-ClearVu'].GetVisibility() and actors['0-ClearVu'].GetInput()=='Alias'
    renderer=window._vtk_renderer
    window._force_close=True;window.close()
    assert not renderer.HasViewProp(actors['0-ClearVu'])
    assert data['tracks']==before['tracks']


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_duplicate_mode_labels_are_consolidated_only_for_same_recording(qtbot,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QInputDialog
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_rsd_mode_visibility import example

    data=example();before=copy.deepcopy(data)
    window=create_window(validate_payload(data));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    metadata=window._scene_layer_metadata;actors=window._profile_label_actors
    rows={metadata[id(row)].get('entry_id'):row for row,_,_ in window._scene_layers
          if row.parent() and row.parent().text(0) in ('Sonar acoustic range','SideVu plan')}
    assert not any(actor.GetVisibility() for actor in actors.values())
    for key in actors:
        window._profile_name_enabled[key]=True
        window._profile_labels.set_visible(key,True)
    window._sync_profile_labels()
    # Different recordings with equal filenames remain independently labelled.
    assert actors['0-Traditional'].GetVisibility() and actors['1-Traditional'].GetVisibility()
    rows['0-SideVu'].setCheckState(0,Qt.CheckState.Checked)
    group=[actors[key] for key in ('0-Traditional','0-SideVu')]
    assert sum(bool(actor.GetVisibility()) for actor in group)==1
    assert actors['1-Traditional'].GetVisibility()
    # Hiding the currently displayed name reveals the other enabled name.
    shown='0-SideVu' if actors['0-SideVu'].GetVisibility() else '0-Traditional'
    other='0-Traditional' if shown=='0-SideVu' else '0-SideVu'
    window._make_layer_menu(rows[shown]).findChild(QAction,'toggleNames3D').trigger()
    assert not actors[shown].GetVisibility() and actors[other].GetVisibility()
    window._make_layer_menu(rows[shown]).findChild(QAction,'toggleNames3D').trigger()
    assert sum(bool(actor.GetVisibility()) for actor in group)==1
    # A user-given distinct alias is a separate annotation and is not hidden.
    monkeypatch.setattr(QInputDialog,'getText',lambda *args,**kwargs:('Side alias',True))
    window._make_layer_menu(rows['0-SideVu']).findChild(QAction,'changeLocalName3D').trigger()
    assert actors['0-SideVu'].GetVisibility() and actors['0-Traditional'].GetVisibility()
    assert data['tracks']==before['tracks']
    window._force_close=True;window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_profile_labels_follow_display_height_and_exaggeration(qtbot):
    from types import SimpleNamespace
    import numpy as np
    from PySide6.QtWidgets import QDoubleSpinBox
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload

    data=scene_payload();entry=data['tracks'][0]['entry_id']
    window=create_window(data);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    actor=window._profile_label_actors[entry];anchor=window._profile_labels.anchor(entry)
    assert not actor.GetVisibility()
    window._profile_name_enabled[entry]=True
    window._profile_labels.set_visible(entry,True)
    window._sync_profile_labels()
    assert actor.GetVisibility() and actor.GetPosition()==anchor.position
    # Explicit position is only a display plane; no absolute datum is inferred.
    window._vertical_placement=SimpleNamespace(points=np.array([[0.,0.,5.]]))
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(2.)
    assert actor.GetPosition()==(anchor.position[0],anchor.position[1],10.)
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
@pytest.mark.parametrize('identity,positions',[(None,None),('old',None),(None,[0,1]),('bad\nidentity',[0,1])])
def test_legacy_tracks_without_identity_or_positions_open_without_fabricated_label(qtbot,identity,positions):
    from PySide6.QtWidgets import QLabel
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_sidevu_integration import payload

    scene=payload()
    if identity is not None:scene['tracks'][0]['entry_id']=identity
    if positions is not None:scene['tracks'][0]['positions']=positions
    before=copy.deepcopy(scene)
    window=create_window(validate_payload(scene));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    assert window._profile_label_actors=={}
    assert any('profile name(s) unavailable' in text.text() for text in window.findChildren(QLabel))
    assert scene==before
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_duplicate_traditional_channels_are_numbered_only_with_proven_identity(qtbot):
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_rsd_mode_visibility import example

    scene=example();track=next(t for t in scene['tracks'] if t['entry_id']=='1-Traditional')
    scene['tracks'].append(dict(track,entry_id='1-Traditional-2'))
    curtain=next(c for c in scene['curtains'] if c['entry_id']=='1-Traditional')
    scene['curtains'].append(dict(curtain,entry_id='1-Traditional-2'))
    window=create_window(validate_payload(scene));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    meta=window._scene_layer_metadata
    names={meta[id(row)]['entry_id']:row.text(0) for row,_,_ in window._scene_layers
           if meta[id(row)].get('kind')=='curtain'}
    assert names['1-Traditional'].startswith('Traditional — Ch. 1 — ')
    assert names['1-Traditional-2'].startswith('Traditional — Ch. 2 — ')
    assert names['0-Traditional'].startswith('Traditional — ') and 'Ch.' not in names['0-Traditional']
    window.close()
