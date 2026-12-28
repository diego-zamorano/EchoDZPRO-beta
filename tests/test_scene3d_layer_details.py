from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

from echodzpro.scene3d.layer_tree_ui import layer_context_menu
import pytest


class _Actor:
    def __init__(self):
        self.visible=True
        self.amplitudes=(1.,-2.,3.)

    def GetVisibility(self):
        return self.visible


@pytest.mark.parametrize('track_visible,names_visible', [(True, True), (False, False), (True, False)])
def test_optional_profile_actions_pass_selected_target_and_requested_state(qtbot,track_visible,names_visible):
    tree=QTreeWidget();qtbot.addWidget(tree)
    group=QTreeWidgetItem(tree,['Profiles']);item=QTreeWidgetItem(group,['Profile'])
    other=QTreeWidgetItem(group,['Other']);other.setSelected(True)
    actor=_Actor();rows=[(item,actor,None)];events=[]
    for target in (item,group):
        menu=layer_context_menu(tree,target,rows,lambda:events.append(('focus',)),
            profile_information=lambda selected:events.append(('info',selected)),
            change_local_name=lambda selected:events.append(('rename',selected)),
            toggle_track=lambda selected,value:events.append(('track',selected,value)),track_visible=track_visible,
            toggle_names=lambda selected,value:events.append(('names',selected,value)),names_visible=names_visible,
            fit_scene=lambda:events.append(('fit',)))
        info=menu.findChild(QAction,'profileInformation3D')
        rename=menu.findChild(QAction,'changeLocalName3D')
        track=menu.findChild(QAction,'toggleTrack3D')
        names=menu.findChild(QAction,'toggleNames3D')
        fit=menu.findChild(QAction,'fitScene3D')
        assert track.text()==('Hide track' if track_visible else 'Show track')
        assert names.text()==('Hide names' if names_visible else 'Show names')
        for action in (info,rename,track,names,fit):action.trigger()
        assert events==[('info',target),('rename',target),('track',target,not track_visible),
                        ('names',target,not names_visible),('fit',)]
        assert other.isSelected() and not item.isSelected() and actor.visible
        events.clear()


def test_optional_profile_actions_require_explicit_state_and_are_absent_by_default(qtbot):
    tree=QTreeWidget();qtbot.addWidget(tree)
    group=QTreeWidgetItem(tree,['Profiles']);item=QTreeWidgetItem(group,['Profile'])
    rows=[(item,_Actor(),None)]
    for kwargs in ({'toggle_track':lambda *args:None},
                   {'toggle_track':lambda *args:None,'track_visible':1},
                   {'toggle_names':lambda *args:None},
                   {'toggle_names':lambda *args:None,'names_visible':'yes'}):
        with pytest.raises(ValueError,match='explicit'):
            layer_context_menu(tree,item,rows,lambda:None,**kwargs)
    menu=layer_context_menu(tree,item,rows,lambda:None)
    for name in ('profileInformation3D','changeLocalName3D','toggleTrack3D','toggleNames3D','fitScene3D'):
        assert menu.findChild(QAction,name) is None


def test_optional_processing_details_calls_only_for_the_selected_layer(qtbot):
    tree=QTreeWidget();qtbot.addWidget(tree)
    group=QTreeWidgetItem(tree,['Seismics'])
    item=QTreeWidgetItem(group,['Profile'])
    item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
    item.setCheckState(0,Qt.CheckState.Checked)
    other=QTreeWidgetItem(group,['Other'])
    other.setSelected(True)
    actor=_Actor();rows=[(item,actor,None)]
    seen=[]
    menu=layer_context_menu(tree,item,rows,lambda:None,processing_details=lambda selected:seen.append(selected))
    action=menu.findChild(QAction,'processingDetails3D')
    assert action is not None and action.text()=='Processing details…'
    action.trigger()
    assert seen==[item] and item.checkState(0)==Qt.CheckState.Checked
    assert other.isSelected() and not item.isSelected()
    assert actor.visible and actor.amplitudes==(1.,-2.,3.)

    group_menu=layer_context_menu(tree,group,rows,lambda:None,processing_details=lambda selected:seen.append(selected))
    assert group_menu.findChild(QAction,'processingDetails3D') is None
    plain=layer_context_menu(tree,item,rows,lambda:None)
    assert plain.findChild(QAction,'processingDetails3D') is None


def test_optional_hide_above_action_targets_layer_or_category_without_mutation(qtbot):
    tree=QTreeWidget();qtbot.addWidget(tree)
    group=QTreeWidgetItem(tree,['Seismics'])
    first=QTreeWidgetItem(group,['First']);second=QTreeWidgetItem(group,['Second'])
    for item in (first,second):
        item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(0,Qt.CheckState.Checked)
    other=QTreeWidgetItem(tree,['Other']);other.setSelected(True)
    actors=(_Actor(),_Actor());rows=[(first,actors[0],None),(second,actors[1],None)]
    seen=[]
    for target in (first,group):
        menu=layer_context_menu(tree,target,rows,lambda:None,hide_above_picking=seen.append)
        action=menu.findChild(QAction,'hideAbovePicking3D')
        assert action is not None and action.text()=='Hide above by picking…'
        action.trigger()
    assert seen==[first,group]
    assert other.isSelected() and not first.isSelected() and not group.isSelected()
    assert all(item.checkState(0)==Qt.CheckState.Checked for item in (first,second))
    assert all(actor.visible and actor.amplitudes==(1.,-2.,3.) for actor in actors)
    for target in (first,group):
        menu=layer_context_menu(tree,target,rows,lambda:None)
        assert menu.findChild(QAction,'hideAbovePicking3D') is None
    assert layer_context_menu(tree,other,rows,lambda:None,hide_above_picking=seen.append) is None


def test_restore_full_curtain_action_targets_only_individual_layer(qtbot):
    tree=QTreeWidget();qtbot.addWidget(tree)
    group=QTreeWidgetItem(tree,['Seismics']);item=QTreeWidgetItem(group,['Clipped snapshot'])
    actor=_Actor();rows=[(item,actor,None)];seen=[]
    menu=layer_context_menu(tree,item,rows,lambda:None,restore_full_curtain=seen.append)
    action=menu.findChild(QAction,'restoreFullCurtain3D')
    assert action is not None and action.text()=='Restore full curtain'
    action.trigger();assert seen==[item]
    category=layer_context_menu(tree,group,rows,lambda:None,restore_full_curtain=seen.append)
    assert category.findChild(QAction,'restoreFullCurtain3D') is None
    assert layer_context_menu(tree,item,rows,lambda:None).findChild(QAction,'restoreFullCurtain3D') is None
