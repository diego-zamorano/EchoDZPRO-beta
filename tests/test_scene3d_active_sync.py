import os
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_many_profiles_keep_scene_area_and_active_legend_compact(qtbot):
    from PySide6.QtWidgets import QLabel
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window
    tracks=[{'name':f'Profile {i}','modality':'Seismics','entry_id':str(i),
             'points':[[0,i,0],[10,i,0]],'segments':[[0,2]],
             'active':i==0,'color':'#ffffff'} for i in range(250)]
    payload={'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],
             'tracks':tracks,'basemap_enabled':False}
    window=create_window(payload);qtbot.addWidget(window);window.resize(1280,800)
    window.show();window._vtk_widget.Initialize();qtbot.wait(100)
    legend=window.findChild(QLabel,'sceneActiveLegend3D')
    assert 'Profile 0 (Seismics) — active' in legend.text()
    assert '249 other profiles' in legend.text() and len(legend.text())<200
    assert window._vtk_widget.height()>400
    assert len(window._scene_layers)==250
    height=window._vtk_widget.height()
    window._scene_layers[0][0].setCheckState(0,Qt.CheckState.Unchecked)
    qtbot.wait(100)
    assert window._vtk_widget.height()==height
    assert not window._scene_layers[0][1].GetVisibility()
    window._set_active_profile('249')
    assert 'Profile 249 (Seismics) — active' in legend.text()
    assert '249 other profiles' in legend.text() and window._vtk_widget.height()>400
    window._set_active_profile(None)
    assert '250 other profiles' in legend.text() and 'not in this scene' in legend.text()
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_active_change_updates_legend_and_navigation_without_moving_camera(qtbot):
    from PySide6.QtWidgets import QLabel
    from echodzpro.scene3d.worker import create_window
    payload={'version':1,'tracks':[
        {'name':'One','modality':'Seismics','entry_id':'one','points':[[0,0,0],[10,0,0]],
         'segments':[[0,2]],'active':True,'color':'#ffffff'},
        {'name':'Two','modality':'GPR','entry_id':'two','points':[[0,2,0],[10,2,0]],
         'segments':[[0,2]],'active':False,'color':'#00aaff'}]}
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    legend=window.findChild(QLabel,'sceneActiveLegend3D')
    rows=[row for row in window._scene_layers if row[0].parent().text(0)=='Navigation']
    camera=window._vtk_renderer.GetActiveCamera();before=(camera.GetPosition(),camera.GetFocalPoint(),camera.GetViewUp())
    visible=[actor.GetVisibility() for _,actor,_ in rows]
    window._set_active_profile('two')
    assert rows[0][1].GetProperty().GetLineWidth()==pytest.approx(2.5)
    assert rows[1][1].GetProperty().GetLineWidth()==pytest.approx(4.)
    assert 'Two (GPR) — active' in legend.text() and 'One (Seismics) — active' not in legend.text()
    assert (camera.GetPosition(),camera.GetFocalPoint(),camera.GetViewUp())==before
    assert [actor.GetVisibility() for _,actor,_ in rows]==visible
    window._set_active_profile(None)
    assert 'not in this scene' in legend.text() and all(actor.GetProperty().GetLineWidth()==pytest.approx(2.5) for _,actor,_ in rows)
    with pytest.raises(ValueError):window._set_active_profile('missing')
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_active_profile_change_reaches_3d_child(qtbot):
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.open_demo();first=window.session.active
    window.actions['scene3d'].trigger();controller=window._scene3d_process
    qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=30000)
    assert controller.ready,window.statusBar().currentMessage()
    second=next(entry for entry in window.session.entries if entry.id in controller._scene_entries and entry.id!=first.id)
    window.session.select(second.id);window.refresh()
    qtbot.waitUntil(lambda:controller._active_ack==second.id,timeout=10000)
    assert controller.process is not None and window.session.active.id==second.id
    missing=next(entry for entry in window.session.entries if entry.id not in controller._scene_entries)
    window.session.select(missing.id);window.refresh()
    qtbot.waitUntil(lambda:controller._active_ack is None,timeout=10000)
    assert controller.process is not None and window.session.active.id==missing.id
    controller.stop();window._dirty=False;window.close()
