"""Integration check: real recorded track with explicitly synthetic terrain."""
import hashlib
import os
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds

pytestmark = pytest.mark.skipif(
    not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_RSD')),
    reason='Native VTK and real RSD are required',
)


def test_real_recorded_bottom_with_synthetic_geotiff(qtbot, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QPushButton
    from echodzpro.domain.profile import Modality
    from echodzpro.readers.traditional import import_traditional
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.terrain import load_terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.worker import create_window
    import echodzpro.scene3d.recorded_bottom_placement_ui as ui

    source = Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest(path):
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').digest()
    source_hash = digest(source)
    project = import_traditional(source).project
    entry = next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    refs = {entry.profile.source: 'EPSG:4326'}
    scene = build_scene([entry], refs, entry.id, max_points=5000)
    track = scene.tracks[0].points
    lo, hi = np.nanmin(track[:, :2], axis=0) - 50, np.nanmax(track[:, :2], axis=0) + 50
    dem = tmp_path / 'SYNTHETIC_test_only.tif'
    values = np.full((96, 96), 100, dtype=np.float32)
    values[30:40, 42:52] = -9999
    with rasterio.open(dem, 'w', driver='GTiff', height=96, width=96, count=1,
                       dtype='float32', crs=scene.local_crs, nodata=-9999,
                       transform=from_bounds(*lo, *hi, 96, 96)) as dataset:
        dataset.write(values, 1)
        dataset.set_band_unit(1, 'metre')
    dem_hash = digest(dem)
    terrain = load_terrain(dem, scene)
    missing = np.flatnonzero(~np.isfinite(terrain.vertices).all(axis=1))
    assert len(missing) == 100 and not np.isin(terrain.faces, missing).any()
    actors = build_terrain_actors(terrain)
    assert actors.neutral.GetMapper().GetInput().GetNumberOfPolys() == len(terrain.faces)

    # Neither the DEM heights nor this datum/elevation describe a real survey.
    terrain = replace(terrain, vertical_reference='Synthetic test datum')
    class SyntheticPlacement(ui.RecordedBottomPlacementDialog):
        def exec(self):
            self.elevation.setText('100')
            self.transducer_datum.setText('Synthetic test datum')
            self.terrain_datum.setText('Synthetic test datum')
            self.source.setText('Synthetic test only; not surveyed')
            self.accept()
            return self.result()
    monkeypatch.setattr(ui, 'RecordedBottomPlacementDialog', SyntheticPlacement)
    payload = _payload([entry], refs, entry.id, recorded_ids=(entry.id,), basemap_enabled=False)
    window = create_window(payload)
    qtbot.addWidget(window)
    window.show()
    window._vtk_widget.Initialize()
    window._install_terrain(terrain, actors, False)
    relative = next(r for r in window._scene_layers if r[0].parent().text(0) == 'Recorded bottom (relative)')
    relative[0].setSelected(True)
    button = window.findChild(QPushButton, 'placeRecordedBottom3D')
    assert button.isEnabled()
    button.click()
    placed = next(r for r in window._scene_layers if r[0].parent().text(0) == 'Placed RSD bottom')
    assert placed[1].GetVisibility()
    assert any(r[1].GetVisibility() for r in window._scene_layers if r[0].parent().text(0) == 'Terrain')
    assert not relative[1].GetVisibility()
    assert 'Synthetic test' in placed[0].toolTip(0)
    window.close()
    assert digest(source) == source_hash and digest(dem) == dem_hash


def test_real_recorded_bottom_with_synthetic_satellite_plane(qtbot,monkeypatch):
    from PySide6.QtWidgets import QDoubleSpinBox,QMessageBox,QPushButton
    from echodzpro.domain.profile import Modality
    from echodzpro.readers.traditional import import_traditional
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.worker import create_window
    import echodzpro.scene3d.basemap_plane as module
    source=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with source.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest()
    project=import_traditional(source).project
    entry=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    payload=_payload([entry],{entry.profile.source:'EPSG:4326'},entry.id,
                     recorded_ids=(entry.id,),basemap_enabled=True)
    def synthetic(scene,**kwargs):
        xy=np.concatenate([track.points[:,:2] for track in scene.tracks])
        lo=xy.min(axis=0)-10;hi=xy.max(axis=0)+10
        vertices=np.array([[lo[0],lo[1],-.01],[hi[0],lo[1],-.01],[lo[0],hi[1],-.01]])
        return (Terrain(vertices,np.array([[0,1,2]]),'synthetic test only',
                        'relative; not elevation',(),(0,0)),
                np.full((3,4),255,dtype=np.uint8),np.ones(1,dtype=bool))
    monkeypatch.setattr(module,'prepare_basemap_plane',synthetic)
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(lambda:any(row.parent().text(0)=='Basemap' for row,_,_ in window._scene_layers),timeout=15000)
    button=window.findChild(QPushButton,'recordedBasemapOverlay3D');assert button.isEnabled();button.click()
    bottom=next((row,actor) for row,actor,_ in window._scene_layers if row.parent().text(0)=='Recorded bottom (relative)')
    base=next((row,actor) for row,actor,_ in window._scene_layers if row.parent().text(0)=='Basemap')
    assert button.isChecked() and bottom[1].GetVisibility() and base[1].GetVisibility()
    assert len(payload['recorded_bottom'][0]['segments'])>1
    assert 'relative, not an elevation' in payload['recorded_bottom'][0]['vertical_reference']
    spin=window.findChild(QDoubleSpinBox,'verticalExaggeration3D');spin.setValue(2.)
    camera=window._vtk_renderer.GetActiveCamera();store=window._camera_bookmarks
    store.save('Real RSD test');saved=np.array(camera.GetPosition())
    camera.Azimuth(20);spin.setValue(4.);store.recall('Real RSD test')
    np.testing.assert_allclose(camera.GetPosition(),saved);assert spin.value()==2.
    button.click()
    with pytest.raises(ValueError,match='Visible layers'):store.recall('Real RSD test')
    window.close();assert digest()==before
