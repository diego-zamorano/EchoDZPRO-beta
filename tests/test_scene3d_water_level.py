import os
import numpy as np
import pytest
from PySide6.QtWidgets import QDialog
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.water_level import water_level,water_plane
from echodzpro.scene3d.water_level_ui import WaterLevelDialog


def test_explicit_water_level_and_bounded_reference_plane():
    source=np.array([[10.,20.,0.],[30.,25.,0.]])
    level=water_level(125.5,'EGM2008','Gauge, 2024-03-12',terrain_datum='egm2008')
    vertices,faces=water_plane([source],level)
    np.testing.assert_array_equal(vertices[:,2],[125.5]*4)
    assert faces.shape==(2,3) and vertices[:,0].min()<10 and vertices[:,0].max()>30
    assert not vertices.flags.writeable and not faces.flags.writeable
    np.testing.assert_array_equal(source,[[10,20,0],[30,25,0]])
    assert level.provenance=='Gauge, 2024-03-12'


@pytest.mark.parametrize('height,datum,source,terrain',[(float('nan'),'EGM2008','Gauge',None),
    (1e30,'EGM2008','Gauge',None),(1,'unknown','Gauge',None),(1,'EGM2008','',None),(1,'EGM2008','Gauge','ellipsoid')])
def test_invalid_or_mismatched_water_reference_is_rejected(height,datum,source,terrain):
    with pytest.raises(SceneError):water_level(height,datum,source,terrain_datum=terrain)


def test_dialog_requires_values_and_explicit_dem_match(qtbot):
    dialog=WaterLevelDialog(has_terrain=True,terrain_datum='EGM2008');qtbot.addWidget(dialog)
    dialog.accept();assert dialog.result()!=QDialog.DialogCode.Accepted
    dialog.elevation.setText('125.5');dialog.datum.setText('ellipsoid');dialog.provenance.setText('Gauge on 2024-03-12')
    dialog.with_terrain.setChecked(True);dialog.accept();assert dialog.result()!=QDialog.DialogCode.Accepted
    dialog.datum.setText('EGM2008');dialog.accept();assert dialog.result()==QDialog.DialogCode.Accepted
    assert dialog.level.terrain_datum=='EGM2008'


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_RSD'),reason='Real RSD not configured')
def test_synthetic_water_reference_bounds_real_rsd_without_changes(tmp_path):
    import hashlib
    from pathlib import Path
    from echodzpro.domain.profile import Modality
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.geometry import build_scene
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    entry=next(item for item in project.entries if item.profile.modality is Modality.TRADITIONAL)
    scene=build_scene([entry],{entry.profile.source:'EPSG:4326'},entry.id,max_points=512)
    level=water_level(100.,'EGM2008','Synthetic test; not an observed lake level')
    vertices,faces=water_plane([track.points for track in scene.tracks],level)
    points=scene.tracks[0].points
    assert vertices[:,0].min()<=points[:,0].min() and vertices[:,0].max()>=points[:,0].max()
    assert vertices[:,1].min()<=points[:,1].min() and vertices[:,1].max()>=points[:,1].max()
    assert np.all(vertices[:,2]==100) and len(faces)==2 and digest()==before


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_water_without_shared_reference_is_isolated(qtbot,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QPushButton
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    payload=scene_payload();window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    nav=next(row for row in window._scene_layers if row[0].parent().text(0)=='Navigation')
    window._terrain_job=object()
    with pytest.raises(ValueError,match='current 3D operation'):
        window._apply_water_level(water_level(12,'EGM2008','Gauge 2024-03-12'))
    window._terrain_job=None
    def confirmed(dialog):
        dialog.level=water_level(12,'EGM2008','Gauge 2024-03-12')
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(WaterLevelDialog,'exec',confirmed)
    window.findChild(QPushButton,'waterLevel3D').click()
    row,actor,_=next(r for r in window._scene_layers if r[0].parent().text(0)=='Water level')
    assert actor.GetVisibility() and not nav[1].GetVisibility() and not actor.GetPickable()
    nav[0].setCheckState(0,Qt.CheckState.Checked)
    # A track request must not silently hide the water plane or place the
    # navigation into its undocumented vertical frame. Keep the request and
    # restore the track once that incompatible plane is hidden.
    assert not nav[1].GetVisibility() and actor.GetVisibility()
    entry=window._scene_layer_metadata[id(nav[0])]['entry_id']
    assert window._track_visibility.state(entry).requested
    row.setCheckState(0,Qt.CheckState.Unchecked)
    assert nav[1].GetVisibility() and not actor.GetVisibility()
    row.setCheckState(0,Qt.CheckState.Checked)
    assert actor.GetVisibility() and not nav[1].GetVisibility()
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_water_dem_reference_export_and_dem_change(qtbot,tmp_path,monkeypatch):
    import json
    from zipfile import ZipFile
    from PySide6.QtWidgets import QMessageBox,QDoubleSpinBox
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    vertices=np.array([[0.,0.,100.],[10.,0.,101.],[0.,10.,102.]])
    dem=Terrain(vertices,np.array([[0,1,2]]),'synthetic DEM','EGM2008 geoid',(),(0,0))
    window._install_terrain(dem,build_terrain_actors(dem),False)
    level=water_level(125,'EGM2008','Gauge, 2024',terrain_datum='EGM2008')
    window._apply_water_level(level)
    water=next(row for row in window._scene_layers if row[0].parent().text(0)=='Water level')
    terrain=next(row for row in window._scene_layers if row[0].parent().text(0)=='Terrain')
    assert water[1].GetVisibility() and terrain[1].GetVisibility()
    wrong=place_navigation([[0,0,0]],elevation_m=126,navigation_datum='ellipsoid',terrain_datum='ellipsoid',provenance='survey')
    with pytest.raises(ValueError,match='conflicts'):
        window._apply_vertical_placement(wrong)
    assert water[1].GetVisibility() and terrain[1].GetVisibility()
    placement=place_navigation([[0,0,0]],elevation_m=126,navigation_datum='EGM2008',terrain_datum='EGM2008',provenance='survey')
    window._apply_vertical_placement(placement)
    assert water[1].GetVisibility() and terrain[1].GetVisibility()
    with pytest.raises(ValueError,match='conflict'):
        window._apply_water_level(water_level(125,'ellipsoid','Gauge',terrain_datum='ellipsoid'))
    assert window._water_level is level or window._water_level==level
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(3.)
    assert water[1].GetScale()==(1.,1.,3.) and water[1].GetMapper().GetInput().GetPoint(0)[2]==125
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(str(args)))
    path=tmp_path/'water_scene.zip';window._start_scene_export(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    with ZipFile(path) as archive:manifest=json.loads(archive.read('manifest.json'))
    metadata=next(layer for layer in manifest['layers'] if layer['group']=='Water level')
    assert 'EGM2008' in metadata['vertical_reference'] and 'Gauge, 2024' in metadata['provenance']
    from echodzpro.scene3d.import_scene import load_scene
    _,parts=load_scene(path);mesh=next(data for meta,data in parts if meta['group']=='Water level')
    assert all(mesh.GetPoint(i)[2]==125 for i in range(mesh.GetNumberOfPoints()))
    other=Terrain(vertices.copy(),np.array([[0,1,2]]),'other DEM','EGM2008 geoid',(),(0,0))
    window._install_terrain(other,build_terrain_actors(other),False)
    assert not water[1].GetVisibility() and window._water_level is not None
    window.close()
