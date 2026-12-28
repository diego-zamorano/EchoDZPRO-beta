"""Real RSD navigation against explicitly synthetic terrain and imagery."""
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest
import rasterio
from pyproj import Transformer
from rasterio.transform import from_bounds

pytestmark=pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_RSD')),
                             reason='Native VTK and real RSD are required')


def test_real_navigation_registered_with_synthetic_dem_and_rgb(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.domain.profile import Modality
    from echodzpro.readers.traditional import import_traditional
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.terrain import load_terrain
    from echodzpro.scene3d.imagery import sample_terrain_imagery
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene
    from vtkmodules.util.numpy_support import vtk_to_numpy

    source=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    source_hash=digest(source)
    entry=next(e for e in import_traditional(source).project.entries if e.profile.modality is Modality.TRADITIONAL)
    refs={entry.profile.source:'EPSG:4326'}
    scene=build_scene([entry],refs,entry.id,max_points=1000)
    track=scene.tracks[0]
    transformer=Transformer.from_crs(scene.local_crs,'EPSG:4326',always_xy=True)
    lon,lat=transformer.transform(track.points[:,0],track.points[:,1])
    valid=np.isfinite(lon)&np.isfinite(lat)
    assert valid.sum()>10
    source_positions=np.asarray(track.positions)[valid]
    np.testing.assert_allclose(np.asarray(lon)[valid],entry.profile.coordinates.x[source_positions],atol=1e-8,rtol=0)
    np.testing.assert_allclose(np.asarray(lat)[valid],entry.profile.coordinates.y[source_positions],atol=1e-8,rtol=0)
    west,east=float(np.min(np.asarray(lon)[valid]))-.002,float(np.max(np.asarray(lon)[valid]))+.002
    south,north=float(np.min(np.asarray(lat)[valid]))-.002,float(np.max(np.asarray(lat)[valid]))+.002
    bounds=(west,south,east,north)

    dem=tmp_path/'SYNTHETIC_DEM_not_real.tif'
    elevations=np.full((32,32),100.,dtype='float32');elevations[12:15,12:15]=-9999
    with rasterio.open(dem,'w',driver='GTiff',width=32,height=32,count=1,dtype='float32',
                       crs='EPSG:4326',transform=from_bounds(*bounds,32,32),nodata=-9999) as dataset:
        dataset.write(elevations,1);dataset.set_band_unit(1,'m')
    rgb=tmp_path/'SYNTHETIC_RGB_not_satellite.tif'
    # A coprime image size keeps DEM pixel centres away from image pixel
    # boundaries, where sub-nanometre reprojection rounding changes the cell.
    row,col=np.indices((127,127),dtype='uint8')
    pixels=np.stack((col,row,(col//2+row//2).astype('uint8')))
    with rasterio.open(rgb,'w',driver='GTiff',width=127,height=127,count=3,dtype='uint8',
                       crs='EPSG:4326',transform=from_bounds(*bounds,127,127)) as dataset:
        dataset.write(pixels)
    hashes=(digest(dem),digest(rgb))
    terrain=load_terrain(dem,scene)
    missing=np.flatnonzero(~np.isfinite(terrain.vertices).all(axis=1))
    assert len(missing)==9 and not np.isin(terrain.faces,missing).any()
    colors,coverage=sample_terrain_imagery(rgb,terrain,scene,include_face_coverage=True)
    assert not colors.flags.writeable and coverage.any()
    indices=np.unique(terrain.faces)[:80]
    x,y=transformer.transform(terrain.vertices[indices,0],terrain.vertices[indices,1])
    with rasterio.open(rgb) as dataset:
        expected=np.array([sample[:3] for sample in dataset.sample(zip(x,y))],dtype='uint8')
        assert all(dataset.bounds.left<=v<=dataset.bounds.right for v in np.asarray(lon)[valid])
        assert all(dataset.bounds.bottom<=v<=dataset.bounds.top for v in np.asarray(lat)[valid])
    np.testing.assert_array_equal(colors[indices,:3],expected)
    assert np.all(colors[indices,3]==255)
    actors=build_terrain_actors(terrain,colors,texture_faces=coverage)
    assert actors.textured_faces>0
    window=create_window(_payload([entry],refs,entry.id,basemap_enabled=False))
    qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._install_terrain(terrain,actors,True,imagery_source='Synthetic RGB test only')
    warnings=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    output=tmp_path/'synthetic_basemap_scene.zip';window._start_scene_export(str(output))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=30000)
    assert not warnings and output.is_file()
    _,parts=load_scene(output)
    meta,data=next((m,d) for m,d in parts if m['group']=='Terrain' and d.GetPointData().GetArray('ImageryRGBA'))
    assert 'Synthetic RGB test only' in meta['provenance']
    assert 'Unknown' in meta['vertical_reference']
    actual=vtk_to_numpy(data.GetPointData().GetArray('ImageryRGBA'))
    assert len(np.unique(actual[:,:3],axis=0))>10
    window.close()
    assert digest(source)==source_hash and (digest(dem),digest(rgb))==hashes
