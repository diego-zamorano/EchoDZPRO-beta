from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.terrain import load_terrain


@pytest.fixture
def scene():
    return SimpleNamespace(origin_lon=-75.0, origin_lat=-50.0, local_crs='EPSG:32718')


def make_dem(path, data, *, crs='EPSG:32718', unit='m', nodata=-9999):
    with rasterio.open(path, 'w', driver='GTiff', width=data.shape[1], height=data.shape[0],
                       count=1, dtype='float32', crs=crs, nodata=nodata,
                       transform=from_origin(500000, 4500000, 10, 20)) as ds:
        ds.write(data.astype('float32'), 1)
        if unit:
            ds.set_band_unit(1, unit)


def test_pixel_centres_height_and_source_immutable(tmp_path, scene):
    path = tmp_path / 'dem.tif'
    make_dem(path, np.array([[10, 11, 12], [13, 14, 15], [16, 17, 18]]))
    digest = sha256(path.read_bytes()).digest()
    mesh = load_terrain(path, scene)
    np.testing.assert_allclose(mesh.vertices[0], [500005, 4499990, 10], atol=1e-7)
    np.testing.assert_allclose(mesh.vertices[-1], [500025, 4499950, 18], atol=1e-7)
    assert mesh.faces.shape == (8, 3)
    assert 'Unknown' in mesh.vertical_reference
    assert not mesh.vertices.flags.writeable and not mesh.faces.flags.writeable
    assert sha256(path.read_bytes()).digest() == digest


def test_no_faces_cross_masked_hole(tmp_path, scene):
    path = tmp_path / 'hole.tif'
    data = np.ones((4, 4))
    data[1, 1] = -9999
    make_dem(path, data)
    mesh = load_terrain(path, scene)
    assert np.isnan(mesh.vertices[5]).all()
    assert mesh.faces.shape == (10, 3)
    assert 5 not in mesh.faces
    assert np.isfinite(mesh.vertices[mesh.faces]).all()


def test_units_crs_and_budgets_are_not_guessed(tmp_path, scene):
    path = tmp_path / 'unknown.tif'
    make_dem(path, np.ones((3, 3)), unit=None)
    with pytest.raises(SceneError, match='vertical units'):
        load_terrain(path, scene)
    mesh = load_terrain(path, scene, vertical_unit='ft')
    assert mesh.vertices[0, 2] == pytest.approx(.3048)
    with pytest.raises(SceneError, match='budget'):
        load_terrain(path, scene, vertical_unit='m', max_points=8)
    with pytest.raises(SceneError, match='budget'):
        load_terrain(path, scene, vertical_unit='m', max_work_bytes=4096, max_points=8)
    scene.origin_lon = None
    with pytest.raises(SceneError, match='geographic scene'):
        load_terrain(path, scene, vertical_unit='m')


def test_cancelled_before_read(tmp_path, scene):
    path = tmp_path / 'dem.tif'
    make_dem(path, np.ones((3, 3)))
    def cancel():
        raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError, match='cancelled'):
        load_terrain(path, scene, check=cancel)
