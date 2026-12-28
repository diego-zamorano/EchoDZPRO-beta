import json
import os
import numpy as np
import pytest


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_textured_vtp_export_requires_confirmation(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    row=window._scene_layers[1]
    assert row[1].GetTexture() is not None
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.No)
    target=tmp_path/'existing.vtp';target.write_bytes(b'original')
    window._start_layer_export(row[0],str(target))
    assert window._terrain_job is None and target.read_bytes()==b'original'
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_export_rejects_missing_local_origin_without_overwriting(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    scene=scene_payload();scene['local_origin_xy']=None
    window=create_window(scene);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:warnings.append(text))
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    path=tmp_path/'existing.vtp';path.write_bytes(b'original')
    window._start_layer_export(window._scene_layers[1][0],str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert warnings and 'origin' in warnings[-1].lower() and path.read_bytes()==b'original'
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_export_layer_uses_native_coordinates_and_preserves_scalars(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QDoubleSpinBox,QMessageBox
    from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    scene=scene_payload();scene['local_origin_xy']=[500000.,6000000.];window=create_window(scene)
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(3.)
    messages=[]
    monkeypatch.setattr(QMessageBox,'information',lambda parent,title,text:messages.append(text))
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:messages.append('ERROR: '+text))
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    path=tmp_path/'curtain.vtp'
    window._start_layer_export(window._scene_layers[1][0],str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert path.is_file() and messages and not messages[0].startswith('ERROR')
    reader=vtkXMLPolyDataReader();reader.SetFileName(str(path));reader.Update();result=reader.GetOutput()
    coords=vtk_to_numpy(result.GetPoints().GetData())
    assert coords[:,2].min()==pytest.approx(-5.25)
    assert result.GetNumberOfPolys()==len(scene['curtains'][0]['faces'])
    assert result.GetPointData().GetArray('Original amplitude') is not None
    assert result.GetPointData().GetArray('Source trace index') is not None
    source=window._scene_layers[1][1].GetMapper().GetInput()
    def samples(data):
        points=vtk_to_numpy(data.GetPoints().GetData())
        values=vtk_to_numpy(data.GetPointData().GetArray('Original amplitude'))
        traces=vtk_to_numpy(data.GetPointData().GetArray('Source trace index'))
        return sorted((tuple(point),float(value),int(trace)) for point,value,trace in zip(points,values,traces))
    assert samples(result)==samples(source)
    metadata=json.loads(result.GetFieldData().GetAbstractArray('EchoDZPRO_metadata_json').GetValue(0))
    assert not metadata['display_exaggeration_applied'] and 'not water level' in metadata['vertical_reference']
    assert 'source XY = local XY + (500000, 6000000) m; CRS unassigned' in metadata['horizontal_reference']
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_export_terrain_omits_unused_nodata_placeholders(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    terrain=Terrain(np.array([[1.,1.,10.],[2.,1.,10.],[1.,2.,10.],[np.nan,np.nan,np.nan]]),
                    np.array([[0,1,2]]),'DEM','EGM2008',(),(0,0))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    errors=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:errors.append(text))
    path=tmp_path/'dem.vtp';window._start_layer_export(window._scene_layers[-1][0],str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not errors
    reader=vtkXMLPolyDataReader();reader.SetFileName(str(path));reader.Update()
    assert reader.GetOutput().GetNumberOfPoints()==3
    assert all(reader.GetOutput().GetPoint(i)[2]==10 for i in range(3))
    window.close()
