import json
import os
from zipfile import ZipFile
import pytest

pytest.importorskip('vtkmodules')
from echodzpro.scene3d.export_scene import export_scene
from test_scene3d_export_vtp import mesh


def layer(name='track',reference='relative zero'):
    return {'data':mesh(),'name':name,'group':'Navigation',
            'vertical_reference':reference,'provenance':'synthetic',
            'visual_matrix':[[1,0,0,0],[0,1,0,0],[0,0,2,0],[0,0,0,1]],'visible':True}


def test_archive_preserves_native_geometry_and_distinct_references(tmp_path):
    from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
    path=tmp_path/'scene.zip'
    export_scene([layer(),layer('sonar','acoustic range')],path,
                 horizontal_reference='local CRS',camera={'vertical_exaggeration':2})
    with ZipFile(path) as archive:
        manifest=json.loads(archive.read('manifest.json'))
        assert len(manifest['layers'])==2
        assert manifest['layers'][1]['vertical_reference']=='acoustic range'
        assert manifest['camera']['vertical_exaggeration']==2
        assert manifest['layers'][0]['visual_matrix'][2][2]==2
        data=archive.read(manifest['layers'][0]['file'])
    vtp=tmp_path/'layer.vtp';vtp.write_bytes(data)
    reader=vtkXMLPolyDataReader();reader.SetFileName(str(vtp));reader.Update()
    assert reader.GetOutput().GetPoint(1)==pytest.approx((3,4,-5))


def test_cancel_keeps_existing_archive_and_cleans_temporary_files(tmp_path):
    path=tmp_path/'scene.zip';path.write_bytes(b'original');calls=[]
    def cancel():
        calls.append(1)
        if len(calls)==15:raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        export_scene([layer()],path,horizontal_reference='local',camera={},check=cancel)
    assert path.read_bytes()==b'original' and list(tmp_path.iterdir())==[path]


@pytest.mark.parametrize('limit_name', ['MAX_LAYER_BYTES','MAX_EXPANDED_BYTES','MAX_MANIFEST_BYTES'])
def test_unreopenable_scene_is_rejected_without_replacing_destination(tmp_path,monkeypatch,limit_name):
    import echodzpro.scene3d.export_scene as module
    path=tmp_path/'scene.zip';path.write_bytes(b'previous scene')
    monkeypatch.setattr(module,limit_name,1)
    with pytest.raises(ValueError,match='budget'):
        module.export_scene([layer()],path,horizontal_reference='local',camera={})
    assert path.read_bytes()==b'previous scene'
    assert list(tmp_path.iterdir())==[path]


def test_long_layer_metadata_is_rejected_before_writing(tmp_path):
    path=tmp_path/'scene.zip';original=layer();original['name']='x'*4097
    with pytest.raises(ValueError,match='metadata'):
        export_scene([original],path,horizontal_reference='local',camera={})
    assert not path.exists()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_scene_export_from_viewer_includes_hidden_layers(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox,QDoubleSpinBox
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    scene=scene_payload();scene['local_origin_xy']=[500000.,6000000.]
    window=create_window(scene);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._scene_layers[0][0].setCheckState(0,Qt.CheckState.Unchecked)
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(3.)
    notices=[]
    monkeypatch.setattr(QMessageBox,'information',lambda p,t,v:notices.append(v))
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:notices.append('ERROR '+v))
    path=tmp_path/'scene.zip';window._start_scene_export(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert path.is_file() and notices and not notices[0].startswith('ERROR')
    with ZipFile(path) as archive:manifest=json.loads(archive.read('manifest.json'))
    assert 'source XY = local XY + (500000, 6000000) m; CRS unassigned' in manifest['horizontal_reference']
    assert len(manifest['layers'])==len(window._scene_layers)
    assert any(not item['visible'] for item in manifest['layers'])
    assert manifest['camera']['vertical_exaggeration']==3.
    assert all(item['visual_matrix'][2][2]==3. for item in manifest['layers'])
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_scene_export_keeps_terrain_vertex_imagery(qtbot,tmp_path,monkeypatch):
    import numpy as np
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFileDialog,QLabel,QMessageBox,QPushButton
    from PySide6.QtGui import QImage
    from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    terrain=Terrain(np.array([[1.,1.,10.],[2.,1.,10.],[1.,2.,10.]]),
                    np.array([[0,1,2]]),'Copernicus DEM GLO-30','EGM2008',(),(0,0))
    rgba=np.array([[255,0,0,255],[0,255,0,255],[0,0,255,255]],dtype=np.uint8)
    window._install_terrain(terrain,build_terrain_actors(terrain,rgba),True,satellite=True)
    errors=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:errors.append(v))
    image_path=tmp_path/'terrain.png'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(image_path),'PNG (*.png)'))
    menu=window.findChild(QPushButton,'exportScene3D').menu()
    next(action for action in menu.actions() if action.text()=='Image PNG…').trigger()
    caption=QImage(str(image_path)).text('Description')
    assert 'Copernicus' in caption and 'Esri' in caption
    path=tmp_path/'scene.zip';window._start_scene_export(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not errors
    with ZipFile(path) as archive:
        manifest=json.loads(archive.read('manifest.json'))
        terrain_part=next(x for x in manifest['layers'] if x['group']=='Terrain')
        assert 'Copernicus' in terrain_part['attribution'] and 'Esri' in terrain_part['attribution']
        data=archive.read(terrain_part['file'])
    output=tmp_path/'terrain.vtp';output.write_bytes(data)
    reader=vtkXMLPolyDataReader();reader.SetFileName(str(output));reader.Update()
    assert reader.GetOutput().GetPointData().GetArray('ImageryRGBA') is not None
    assert terrain_part['parent_visual_matrix'] is not None
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    reopened=create_archive_window(*load_scene(path));qtbot.addWidget(reopened)
    terrain_actor=next(actor for item,actor,_ in reopened._archive_rows if item.parent().text(0)=='Terrain')
    assert terrain_actor.GetMapper().GetInput().GetPointData().GetArray('ImageryRGBA') is not None
    assert terrain_actor.GetMapper().GetScalarVisibility()
    label=reopened.findChild(QLabel,'archiveAttribution3D')
    assert 'Copernicus' in label.text() and 'Esri' in label.text()
    for item,_,_ in reopened._archive_rows:
        if item.parent().text(0)=='Terrain':item.setCheckState(0,Qt.CheckState.Unchecked)
    assert not label.text()
    next(item for item,_,_ in reopened._archive_rows if item.parent().text(0)=='Terrain').setCheckState(0,Qt.CheckState.Checked)
    assert 'Copernicus' in label.text() and 'Esri' in label.text()
    reopened.close()
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_scene_export_roundtrips_measurement_without_baking_exaggeration(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox,QDoubleSpinBox
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.measurement import measure_points
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(2.)
    tool=window._measurement_tool
    tool.last_measurement=measure_points((0,0,0),(3,4,24),vertical_reference='relative plane',
        provenance='synthetic reference',vertical_exaggeration=2.,display_coordinates=True)
    tool.actor.SetVisibility(True)
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(4.)
    assert tool.last_measurement.distance_m==13. and tool.line.GetPoint2()==pytest.approx((3.,4.,48.))
    errors=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:errors.append(v))
    path=tmp_path/'measurement.zip';window._start_scene_export(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not errors and path.is_file()
    manifest,parts=load_scene(path)
    assert 'Measurements' in manifest['coordinates'] and 'scene-frame' in manifest['coordinates']
    items=[(meta,data) for meta,data in parts if meta['group']=='Measurements']
    assert len(items)==2
    line=next((meta,data) for meta,data in items if data.GetNumberOfPoints()==2)
    marker=next((meta,data) for meta,data in items if data.GetNumberOfPoints()==1)
    assert line[1].GetPoint(1)==pytest.approx((3.,4.,12.))
    assert line[0]['visual_matrix'][2][2]==4 and line[0]['vertical_reference']=='relative plane'
    assert 'synthetic reference' in line[0]['provenance'] and '13.00 m' in marker[0]['annotation_label']
    reopened=create_archive_window(manifest,parts);qtbot.addWidget(reopened)
    row,actor,_=next(x for x in reopened._archive_rows if x[0].parent().text(0)=='Measurements' and x[1].GetMapper().GetInput().GetNumberOfPoints()==2)
    assert actor.GetMatrix().GetElement(2,2)==pytest.approx(4.)
    reopened._archive_ve.setValue(8.)
    assert actor.GetMatrix().GetElement(2,2)==pytest.approx(8.)
    assert actor.GetMapper().GetInput().GetPoint(1)==pytest.approx((3.,4.,12.))
    reopened.close();window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_scene_exports_multiple_measurements_and_clear_button(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox,QPushButton
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.measurement import measure_points
    from echodzpro.scene3d.import_scene import load_scene
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    tool=window._measurement_tool
    tool.last_measurement=measure_points((0,0,0),(3,4,0),vertical_reference='relative plane',provenance='first')
    tool.line.SetPoint1(0,0,0);tool.line.SetPoint2(3,4,0);tool.actor.SetVisibility(True);tool._save_previous()
    tool.last_measurement=measure_points((0,0,0),(0,0,-12),vertical_reference='relative plane',provenance='second')
    tool.line.SetPoint1(0,0,0);tool.line.SetPoint2(0,0,-12)
    errors=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:errors.append(v))
    path=tmp_path/'measurements.zip';window._start_scene_export(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not errors
    _,parts=load_scene(path);records=[(meta,data) for meta,data in parts if meta['group']=='Measurements']
    assert len(records)==4
    lines=[(meta,data) for meta,data in records if data.GetNumberOfPoints()==2]
    assert len(lines)==2 and {m['provenance'].split('; ')[-1] for m,_ in lines}=={'first','second'}
    assert any('Measurement 1' in m['name'] for m,_ in lines) and any('Measurement 2' in m['name'] for m,_ in lines)
    window.findChild(QPushButton,'clearMeasurements3D').click()
    assert not tool.measurements() and not tool.actor.GetVisibility()
    assert path.is_file()
    window.close()
