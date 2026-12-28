import copy
import os

import pytest
from PySide6.QtCore import Qt


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'), reason='Native VTK test not requested')
def test_search_filters_live_and_archived_tree_without_changing_scene(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from vtkmodules.vtkRenderingCore import vtkActor
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args[-1])))
    payload={'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],'tracks':[
        {'name':'Alpha survey','modality':'Seismics','points':[[0,0,0],[10,0,0]],
         'segments':[[0,2]],'active':True,'color':'#ffffff'},
        {'name':'Beta survey','modality':'RSD','points':[[0,1,0],[10,1,0]],
         'segments':[[0,2]],'active':False,'color':'#00ffff'}]}
    live=create_window(payload);qtbot.addWidget(live);live.show();live._vtk_widget.Initialize()
    path=tmp_path/'scene.zip';live._start_scene_export(str(path))
    qtbot.waitUntil(lambda:live._terrain_job is None,timeout=15000)
    saved=create_archive_window(*load_scene(path));qtbot.addWidget(saved);saved.show()
    for window,tree,rows in ((live,live._scene_layers_tree,live._scene_layers),
                             (saved,saved._archive_tree,saved._archive_rows)):
        alpha=next(r for r in rows if 'Alpha' in r[0].text(0))
        beta=next(r for r in rows if 'Beta' in r[0].text(0))
        group=alpha[0].parent();group.setExpanded(False)
        before=[(r[1].GetVisibility(),r[1].GetProperty().GetOpacity()) for r in rows]
        camera=tuple(window._vtk_renderer.GetActiveCamera().GetPosition())
        beta[0].setSelected(True)
        window._layer_search_3d.setText('aLpHa')
        qtbot.waitUntil(lambda:beta[0].isHidden(),timeout=3000)
        assert not alpha[0].isHidden() and group.isExpanded() and not beta[0].isSelected()
        assert before==[(r[1].GetVisibility(),r[1].GetProperty().GetOpacity()) for r in rows]
        assert camera==tuple(window._vtk_renderer.GetActiveCamera().GetPosition())
        window._layer_search_3d.setText('Navigation')
        qtbot.waitUntil(lambda:not beta[0].isHidden(),timeout=3000)
        window._layer_search_3d.clear()
        qtbot.waitUntil(lambda:not group.isExpanded(),timeout=3000)
        assert not alpha[0].isHidden() and not beta[0].isHidden()
    live._layer_search_3d.setText('new layer')
    qtbot.waitUntil(lambda:all(r[0].isHidden() for r in live._scene_layers),timeout=3000)
    row=live._scene_add_layer('Navigation','New layer',vtkActor(),{})
    qtbot.waitUntil(lambda:not row.isHidden() and not row.parent().isHidden(),timeout=3000)
    saved.close();live.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_context_opacity_controls_layers_and_groups_in_both_viewers(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox,QSlider
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    from echodzpro.processing import Stack
    from test_scene3d_curtain_integration import scene_payload
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args[-1])))
    live=create_window(scene_payload(processing=Stack().add('Gain',2)));qtbot.addWidget(live);live.show();live._vtk_widget.Initialize()
    path=tmp_path/'scene.zip';live._start_scene_export(str(path))
    qtbot.waitUntil(lambda:live._terrain_job is None,timeout=15000)
    saved=create_archive_window(*load_scene(path));qtbot.addWidget(saved);saved.show()
    for viewer,tree,rows in ((live,live._scene_layers_tree,live._scene_layers),
                             (saved,saved._archive_tree,saved._archive_rows)):
        assert tree.isColumnHidden(1)
        row=next(record for record in rows if record[0].parent().text(0)=='Seismic curtains')
        assert sum(r[0].parent() is row[0].parent() for r in rows)==2
        camera=tuple(viewer._vtk_renderer.GetActiveCamera().GetPosition());visibility=row[1].GetVisibility()
        menu=viewer._make_layer_menu(row[0]);slider=menu.findChild(QSlider,'opacitySlider3D')
        assert slider is not None
        slider.setValue(43)
        assert row[1].GetProperty().GetOpacity()==pytest.approx(.43)
        assert tree.itemWidget(row[0],1).value()==43
        menu=viewer._make_layer_menu(row[0].parent());slider=menu.findChild(QSlider,'opacitySlider3D')
        assert slider is not None
        slider.setValue(72)
        assert all(r[1].GetProperty().GetOpacity()==pytest.approx(.72)
                   for r in rows if r[0].parent() is row[0].parent())
        assert row[1].GetVisibility()==visibility
        assert tuple(viewer._vtk_renderer.GetActiveCamera().GetPosition())==camera
    saved.close();live.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_face_on_curtain_in_live_and_saved_scenes_preserves_data(qtbot,tmp_path,monkeypatch):
    import numpy as np
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    from test_scene3d_curtain_integration import scene_payload
    messages=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:messages.append(str(args[-1])))
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args[-1])))
    live=create_window(scene_payload());qtbot.addWidget(live);live.show();live._vtk_widget.Initialize()
    path=tmp_path/'face_on.zip';live._start_scene_export(str(path))
    qtbot.waitUntil(lambda:live._terrain_job is None,timeout=15000)
    saved=create_archive_window(*load_scene(path));qtbot.addWidget(saved);saved.show()
    messages.clear()
    for viewer,rows in ((live,live._scene_layers),(saved,saved._archive_rows)):
        row=next(r for r in rows if r[0].parent().text(0)=='Seismic curtains')
        actor=row[1];point=actor.GetMapper().GetInput().GetPoint(0)
        matrix=tuple(actor.GetMatrix().GetElement(i,j) for i in range(4) for j in range(4))
        menu=viewer._make_layer_menu(row[0]);action=menu.findChild(QAction,'faceOnCurtain3D')
        assert action is not None and action.isEnabled()
        action.trigger()
        camera=viewer._vtk_renderer.GetActiveCamera()
        # The fixture's track runs in X: its normal is along Y.
        direction=np.asarray(camera.GetDirectionOfProjection())
        assert abs(direction[1])>0.999 and abs(direction[0])<1e-7 and abs(direction[2])<1e-7
        np.testing.assert_allclose(camera.GetViewUp(),(0,0,1),atol=1e-7)
        assert actor.GetMapper().GetInput().GetPoint(0)==point
        assert tuple(actor.GetMatrix().GetElement(i,j) for i in range(4) for j in range(4))==matrix
        assert viewer._make_layer_menu(row[0].parent()).findChild(QAction,'faceOnCurtain3D') is None
    assert not messages
    saved.close();live.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_file_name_and_processing_details_with_reversible_original(qtbot,monkeypatch):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.processing import Stack
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    messages=[];monkeypatch.setattr(QMessageBox,'information',lambda parent,title,text:messages.append((title,text)))
    window=create_window(scene_payload(processing=Stack().add('Gain',2)))
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    rows=[row for row in window._scene_layers if row[0].parent().text(0)=='Seismic curtains']
    original=next(r for r in rows if window._scene_layer_metadata[id(r[0])]['data_layer']=='ORIGINAL')
    processed=next(r for r in rows if window._scene_layer_metadata[id(r[0])]['data_layer']=='PROCESSED')
    assert original[0].text(0)==processed[0].text(0)=='line.txt'
    assert original[0].isHidden() and not processed[0].isHidden()
    menu=window._make_layer_menu(processed[0])
    menu.findChild(QAction,'processingDetails3D').trigger()
    assert 'Gain' in messages[-1][1] and '2' in messages[-1][1]
    menu.findChild(QAction,'switchDataVariant3D').trigger()
    assert not original[0].isHidden() and processed[0].isHidden()
    assert original[1].GetVisibility() and not processed[1].GetVisibility()
    window._layer_search_3d.setText('line')
    qtbot.wait(150)
    assert not original[0].isHidden() and processed[0].isHidden()
    menu=window._make_layer_menu(original[0]);menu.findChild(QAction,'switchDataVariant3D').trigger()
    assert original[0].isHidden() and not processed[0].isHidden() and processed[1].GetVisibility()
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_archived_scene_process_survives_window_close(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.ui.main import MainWindow
    from test_scene3d_curtain_integration import scene_payload
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args[-1])))
    source=create_window(scene_payload());qtbot.addWidget(source);source.show();source._vtk_widget.Initialize()
    path=tmp_path/'archive.zip';source._start_scene_export(str(path))
    qtbot.waitUntil(lambda:source._terrain_job is None,timeout=15000);source.close()
    main=MainWindow();qtbot.addWidget(main,before_close_func=lambda obj:setattr(obj,'_dirty',False));main.show()
    controller=SceneProcess(main);main._scene3d_process=controller
    controller.open_archive(path)
    qtbot.waitUntil(lambda:controller.ready or controller.process is None,timeout=30000)
    assert controller.ready,main.statusBar().currentMessage()
    process=controller.process;pid=process.processId()
    controller.socket.write(b'HIDE\n');controller.socket.flush()
    qtbot.waitUntil(lambda:controller._visibility_ack=='HIDDEN',timeout=10000)
    controller.open_archive(path)
    qtbot.waitUntil(lambda:controller._visibility_ack=='SHOWN',timeout=10000)
    assert controller.process is process and process.processId()==pid
    controller.stop();assert controller.process is None
    main._dirty=False;main.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_archive_opened_inside_viewer_retains_appearance(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args[-1])))
    parent=create_window(scene_payload());qtbot.addWidget(parent);parent.show();parent._vtk_widget.Initialize()
    path=tmp_path/'snapshot.zip';parent._start_scene_export(str(path))
    qtbot.waitUntil(lambda:parent._terrain_job is None,timeout=15000)
    parent._start_scene_import(str(path))
    qtbot.waitUntil(lambda:parent._terrain_job is None and len(parent._archive_windows)==1,timeout=15000)
    viewer=parent._archive_windows[0];row=viewer._archive_rows[0]
    viewer._archive_tree.itemWidget(row[0],1).setValue(38)
    viewer.close();assert not viewer.isVisible() and not getattr(viewer,'_closed_vtk',False)
    parent._start_scene_import(str(path))
    assert viewer.isVisible() and len(parent._archive_windows)==1
    assert row[1].GetProperty().GetOpacity()==pytest.approx(.38)
    qtbot.keyClick(viewer,Qt.Key.Key_Escape)
    assert not viewer.isVisible() and not getattr(viewer,'_closed_vtk',False)
    parent._start_scene_import(str(path));assert viewer.isVisible()
    parent.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'), reason='Native VTK test not requested')
def test_layer_names_get_resizable_space_in_live_and_saved_scene(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    from test_scene3d_curtain_integration import scene_payload

    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args[-1])))
    live=create_window(scene_payload());qtbot.addWidget(live);live.show();live._vtk_widget.Initialize()
    path=tmp_path/'scene.zip';live._start_scene_export(str(path))
    qtbot.waitUntil(lambda:live._terrain_job is None,timeout=15000)
    saved=create_archive_window(*load_scene(path));qtbot.addWidget(saved);saved.show()
    for window,tree in ((live,live._scene_layers_tree),(saved,saved._archive_tree)):
        qtbot.waitUntil(lambda:tree.width()>=230,timeout=5000)
        header=tree.header()
        assert tree.isColumnHidden(1)
        assert header.sectionSize(0)>88
        from PySide6.QtWidgets import QSplitter
        splitter=tree.parentWidget()
        while splitter is not None and not isinstance(splitter,QSplitter):splitter=splitter.parentWidget()
        assert splitter is not None
        before=header.sectionSize(0)
        splitter.setSizes([450,550]);qtbot.waitUntil(lambda:header.sectionSize(0)>before,timeout=5000)
        assert tree.isColumnHidden(1)
    saved.close();live.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'), reason='Native VTK test not requested')
def test_context_menu_focus_visibility_and_curtain_commands(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox,QDialog
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    from test_scene3d_curtain_integration import scene_payload
    import echodzpro.scene3d.curtain_clip_ui as clip_ui
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args[-1])))
    live=create_window(scene_payload());qtbot.addWidget(live);live.show();live._vtk_widget.Initialize()
    source=next(record for record in live._scene_layers if record[0].parent().text(0)=='Seismic curtains')
    menu=live._make_layer_menu(source[0]);actions={a.objectName():a for a in menu.actions()}
    assert {'focusLayer3D','toggleLayer3D','clipLayer3D','exportLayer3D'} <= actions.keys()
    opened=[]
    class CancelClip:
        def __init__(self,*args):opened.append(args)
        def exec(self):return QDialog.DialogCode.Rejected
    monkeypatch.setattr(clip_ui,'CurtainClipDialog',CancelClip)
    actions['clipLayer3D'].trigger()
    assert opened and source[0].isSelected() and live._terrain_job is None
    actions['focusLayer3D'].trigger()
    assert source[0].isSelected()
    actions['toggleLayer3D'].trigger();assert not source[1].GetVisibility()
    menu=live._make_layer_menu(source[0]);actions={a.objectName():a for a in menu.actions()}
    assert not actions['focusLayer3D'].isEnabled() and actions['toggleLayer3D'].text()=='Show layer'
    actions['toggleLayer3D'].trigger();assert source[1].GetVisibility()
    target=tmp_path/'scene.zip';live._start_scene_export(str(target))
    qtbot.waitUntil(lambda:live._terrain_job is None,timeout=15000)
    saved=create_archive_window(*load_scene(target));qtbot.addWidget(saved);saved.show()
    source=next(record for record in saved._archive_rows if record[0].parent().text(0)=='Seismic curtains')
    menu=saved._make_layer_menu(source[0]);actions={a.objectName():a for a in menu.actions()}
    assert {'focusLayer3D','toggleLayer3D'} <= actions.keys()
    assert 'clipLayer3D' not in actions and 'exportLayer3D' not in actions
    actions['toggleLayer3D'].trigger();assert not source[1].GetVisibility()
    menu=saved._make_layer_menu(source[0]);next(a for a in menu.actions() if a.objectName()=='toggleLayer3D').trigger()
    assert source[1].GetVisibility()
    saved.close();live.close()


@pytest.mark.skipif(not os.environ.get("ECHODZPRO_TEST_3D"), reason="Native VTK test not requested")
def test_scene_layers_control_real_actors_without_changing_source(qtbot):
    from echodzpro.scene3d.worker import create_window, validate_payload

    payload={"version":1,"description":"Synthetic tracks", "tracks":[
        {"name":"first", "modality":"Seismics", "points":[[0,0,0],[10,0,0]],
         "segments":[[0,2]], "active":True, "color":"#ffba08"},
        {"name":"second", "modality":"RSD", "points":[[0,1,0],[10,1,0]],
         "segments":[[0,2]], "active":False, "color":"#00bbff"}]}
    original=copy.deepcopy(payload)
    window=create_window(validate_payload(payload))
    qtbot.addWidget(window)
    window.show()
    window._vtk_widget.Initialize()
    window._vtk_widget.GetRenderWindow().Render()
    tree=window._scene_layers_tree
    group=tree.topLevelItem(0)
    first,second=window._scene_layers
    assert group.text(0)=="Navigation" and group.childCount()==2
    first[0].setCheckState(0,Qt.CheckState.Unchecked)
    assert not first[1].GetVisibility() and second[1].GetVisibility()
    assert group.checkState(0)==Qt.CheckState.PartiallyChecked
    second[2].setValue(35)
    assert second[1].GetProperty().GetOpacity()==pytest.approx(.35)
    group.setCheckState(0,Qt.CheckState.Unchecked)
    assert not any(record[1].GetVisibility() for record in (first,second))
    group.setCheckState(0,Qt.CheckState.Checked)
    assert all(record[1].GetVisibility() for record in (first,second))
    assert payload==original
    window._vtk_widget.close()


@pytest.mark.skipif(not os.environ.get("ECHODZPRO_TEST_3D"), reason="Native VTK test not requested")
def test_local_dem_load_separates_vertical_references(qtbot,tmp_path,monkeypatch):
    import hashlib
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from echodzpro.scene3d.worker import create_window, validate_payload
    import echodzpro.scene3d.esri_tiles as esri
    from echodzpro.scene3d.geometry import SceneError
    def offline(*args,**kwargs):
        raise SceneError('offline test')
    monkeypatch.setattr(esri,'fetch_mosaic',offline)

    dem=tmp_path / "terrain.tif"
    values=np.arange(16,dtype="float32").reshape(4,4)
    values[1,1]=-9999
    with rasterio.open(dem,"w",driver="GTiff",width=4,height=4,count=1,dtype="float32",
                       crs="EPSG:4326",nodata=-9999,transform=from_origin(-75,-50,.001,.001)) as ds:
        ds.write(values,1)
        ds.set_band_unit(1,"m")
    before=hashlib.sha256(dem.read_bytes()).digest()
    payload={"version":1,"origin_lon":-75.,"origin_lat":-50.,"local_origin_xy":None,
             "local_crs":"+proj=aeqd +lat_0=-50 +lon_0=-75 +datum=WGS84 +units=m +type=crs",
             "tracks":[{"name":"line","modality":"RSD","points":[[0,0,0],[10,0,0]],
                        "segments":[[0,2]],"active":True,"color":"#ffba08"}]}
    window=create_window(validate_payload(payload))
    qtbot.addWidget(window)
    window.show()
    window._vtk_widget.Initialize()
    window._start_terrain(str(dem))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    nav,terrain=window._scene_layers
    assert not nav[1].GetVisibility() and terrain[1].GetVisibility()
    assert sum(part.GetMapper().GetInput().GetNumberOfPolys() for part in terrain[1].parts)==10
    nav[0].setCheckState(0,Qt.CheckState.Checked)
    assert nav[1].GetVisibility() and not terrain[1].GetVisibility()
    terrain[0].setCheckState(0,Qt.CheckState.Checked)
    assert terrain[1].GetVisibility() and not nav[1].GetVisibility()
    image=tmp_path / "rgb.tif"
    rgb=np.full((4,8,8),255,dtype="uint8")
    rgb[0]=200
    with rasterio.open(image,"w",driver="GTiff",width=8,height=8,count=4,dtype="uint8",
                       crs="EPSG:4326",transform=from_origin(-75.001,-49.999,.001,.001)) as ds:
        ds.write(rgb)
    image_hash=hashlib.sha256(image.read_bytes()).digest()
    window._start_imagery(str(image))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    nav,terrain=window._scene_layers
    assert not nav[1].GetVisibility() and terrain[1].GetVisibility()
    assert terrain[1].parts[0].GetMapper().GetInput().GetPointData().GetScalars() is not None
    assert hashlib.sha256(image.read_bytes()).digest()==image_hash
    nav[0].setCheckState(0,Qt.CheckState.Checked)
    terrain[0].setCheckState(0,Qt.CheckState.Checked)
    from PySide6.QtWidgets import QLabel
    assert any('sampled on a display mesh' in label.text() for label in window.findChildren(QLabel))
    # With this very coarse mesh the hole makes every candidate face unsafe.
    rgb[3,2,2]=0
    with rasterio.open(image,"w",driver="GTiff",width=8,height=8,count=4,dtype="uint8",
                       crs="EPSG:4326",transform=from_origin(-75.001,-49.999,.001,.001)) as ds:
        ds.write(rgb)
    from PySide6.QtWidgets import QMessageBox
    warnings=[]
    monkeypatch.setattr(QMessageBox,"warning",lambda parent,title,text:warnings.append(text))
    previous=terrain[1]
    window._start_imagery(str(image))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert warnings and "reliable image coverage" in warnings[0]
    assert window._scene_layers[1][1] is previous
    # A finer image can preserve unaffected terrain faces as textured.
    fine=np.full((4,40,40),255,dtype='uint8');fine[0]=200;fine[3,8,18]=0
    with rasterio.open(image,'w',driver='GTiff',width=40,height=40,count=4,dtype='uint8',
                       crs='EPSG:4326',transform=from_origin(-75.001,-49.999,.0002,.0002)) as ds:
        ds.write(fine)
    warnings.clear();window._start_imagery(str(image))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings
    row,visual,_=window._scene_layers[1]
    assert len(visual.parts)==2 and 'neutral faces' in row.toolTip(0)
    assert any('faces have no reliable imagery' in label.text() for label in window.findChildren(QLabel))
    assert sum(part.GetMapper().GetInput().GetNumberOfPolys() for part in visual.parts)==160
    assert len(window._terrain_data.faces)==10 and '2 display refinements' in row.toolTip(0)
    import json
    from zipfile import ZipFile
    fine_hash=hashlib.sha256(image.read_bytes()).digest()
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    target=tmp_path/'partial_scene.zip';window._start_scene_export(str(target))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    with ZipFile(target) as archive:manifest=json.loads(archive.read('manifest.json'))
    terrain_parts=[part for part in manifest['layers'] if part['group']=='Terrain']
    assert len(terrain_parts)==2 and all('rgb.tif' in part['provenance'] and 'neutral faces' in part['provenance'] for part in terrain_parts)
    assert hashlib.sha256(image.read_bytes()).digest()==fine_hash
    assert hashlib.sha256(dem.read_bytes()).digest()==before
    window._vtk_widget.close()


@pytest.mark.skipif(not os.environ.get("ECHODZPRO_TEST_3D"), reason="Native VTK test not requested")
def test_closing_viewer_cancels_terrain_worker(qtbot,monkeypatch):
    from threading import Event
    import echodzpro.scene3d.terrain as terrain
    from echodzpro.scene3d.worker import create_window
    entered,release,finished=Event(),Event(),Event()
    def slow(path,scene,**kwargs):
        entered.set()
        assert release.wait(5)
        kwargs["check"]()
    monkeypatch.setattr(terrain,"load_terrain",slow)
    payload={"version":1,"origin_lon":-75.,"origin_lat":-50.,
             "local_crs":"+proj=aeqd +lat_0=-50 +lon_0=-75 +datum=WGS84 +units=m +type=crs",
             "tracks":[{"name":"line","modality":"RSD","points":[[0,0,0],[10,0,0]],
                        "segments":[[0,2]],"active":True,"color":"#ffba08"}]}
    window=create_window(payload)
    qtbot.addWidget(window)
    window.show()
    window._vtk_widget.Initialize()
    window._start_terrain("example.tif")
    assert entered.wait(5)
    job=window._terrain_job
    job.finished.connect(finished.set)
    window.close()
    assert window.isVisible() and job.isRunning()
    release.set()
    qtbot.waitUntil(lambda:not window.isVisible() and finished.is_set(),timeout=5000)
    # finished is emitted after run() returns; Qt may already have deleted
    # the QThread wrapper via deleteLater when this assertion runs.
    assert window._terrain_job is None
    window._vtk_widget.close()
