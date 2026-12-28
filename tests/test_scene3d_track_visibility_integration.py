import os
import pytest
from test_scene3d_rsd_mode_visibility import example

pytestmark=pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')

def test_track_context_identity_retention_and_symbolic_frame(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window,validate_payload
    window=create_window(validate_payload(example()));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    meta=window._scene_layer_metadata
    nav={meta[id(row)]['entry_id']:(row,actor) for row,actor,_ in window._scene_layers
         if row.parent().text(0)=='Navigation'}
    assert all(actor.GetVisibility() for _,actor in nav.values())
    assert all(row.checkState(0)==Qt.CheckState.Checked for row,_ in nav.values())
    assert all(row.parent().isHidden() for row,_ in nav.values())
    curtains={meta[id(row)]['entry_id']:(row,actor) for row,actor,_ in window._scene_layers
              if meta[id(row)].get('kind')=='curtain'}
    row,curtain=curtains['0-Traditional'];before=bool(curtain.GetVisibility())
    menu=window._make_layer_menu(row)
    action=menu.findChild(__import__('PySide6.QtGui',fromlist=['QAction']).QAction,'toggleTrack3D')
    assert action is not None
    if action.text()=='Hide track':action.trigger();menu=window._make_layer_menu(row);action=menu.findChild(type(action),'toggleTrack3D')
    action.trigger()
    assert window._track_visibility.state('0-Traditional').requested
    assert nav['0-Traditional'][1].GetVisibility() and not nav['0-Traditional'][1].GetPickable()
    assert bool(curtain.GetVisibility())==before
    assert not nav['1-Traditional'][1].GetVisibility() or window._track_visibility.state('1-Traditional').requested
    window._retain_on_close=True;window.close();window.show()
    assert window._track_visibility.state('0-Traditional').requested and nav['0-Traditional'][1].GetVisibility()
    menu=window._make_layer_menu(row);action=menu.findChild(type(action),'toggleTrack3D');action.trigger()
    assert not nav['0-Traditional'][1].GetVisibility() and bool(curtain.GetVisibility())==before
    window._force_close=True;window.close()

def test_unknown_frame_restores_requested_track_without_erasing_measurements(qtbot):
    from PySide6.QtWidgets import QTreeWidgetItem
    from vtkmodules.vtkRenderingCore import vtkActor
    from echodzpro.scene3d.worker import create_window,validate_payload
    window=create_window(validate_payload(example()));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    key='0-Traditional';window._request_navigation([key],True)
    metadata=window._scene_layer_metadata
    row,actor=next((r,a) for r,a,_ in window._scene_layers if r.parent().text(0)=='Navigation' and metadata[id(r)].get('entry_id')==key)
    assert actor.GetVisibility()
    marker=object();window._measurement_tool.last_measurement=marker
    group=QTreeWidgetItem(window._scene_layers_tree,['Unknown frame']);fake=QTreeWidgetItem(group,['fake'])
    from PySide6.QtWidgets import QSlider
    other=vtkActor();other.SetVisibility(True);window._scene_layers.append((fake,other,QSlider()))
    window._reconcile_navigation()
    assert window._track_visibility.state(key).requested and not actor.GetVisibility()
    window._scene_layers.pop();window._scene_layers_tree.takeTopLevelItem(window._scene_layers_tree.indexOfTopLevelItem(group))
    window._reconcile_navigation()
    assert actor.GetVisibility() and not actor.GetPickable()
    window._request_navigation([key],False)
    assert window._measurement_tool.last_measurement is marker
    window._force_close=True;window.close()

def test_opacity_zero_hides_profile_name_and_restores_it(qtbot):
    from echodzpro.scene3d.worker import create_window,validate_payload
    window=create_window(validate_payload(example()));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    meta=window._scene_layer_metadata
    row,actor,slider=next((r,a,s) for r,a,s in window._scene_layers if meta[id(r)].get('entry_id')=='0-Traditional' and meta[id(r)].get('kind')=='curtain')
    window._request_navigation(['0-Traditional'],False)
    from PySide6.QtGui import QAction
    window._make_layer_menu(row).findChild(QAction,'toggleNames3D').trigger()
    label=window._profile_label_actors['0-Traditional'];assert label.GetVisibility()
    slider.setValue(0);assert not label.GetVisibility()
    slider.setValue(100);assert label.GetVisibility()
    window._force_close=True;window.close()
