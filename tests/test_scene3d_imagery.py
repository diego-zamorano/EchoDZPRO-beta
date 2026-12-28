from hashlib import sha256
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from pyproj import Transformer
from rasterio.transform import from_origin

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.imagery import sample_terrain_imagery


def write_image(path, *, crs='EPSG:4326', count=4):
    data = np.array([[[10, 20], [30, 40]], [[50, 60], [70, 80]],
                     [[90, 100], [110, 120]], [[255, 128], [0, 255]]], dtype=np.uint8)
    with rasterio.open(path, 'w', driver='GTiff', width=2, height=2, count=count,
                       dtype='uint8', crs=crs, transform=from_origin(-75, -50, .01, .01)) as ds:
        ds.write(data[:count])


def test_reprojection_alpha_and_outside_unchanged(tmp_path):
    path = tmp_path / 'image.tif'
    write_image(path)
    digest = sha256(path.read_bytes()).digest()
    lon = np.array([-74.995, -74.985, -74.995, -74.975])
    lat = np.array([-50.005, -50.005, -50.015, -50.005])
    x, y = Transformer.from_crs('EPSG:4326', 'EPSG:32718', always_xy=True).transform(lon, lat)
    vertices = np.column_stack((x, y, [1, 2, 3, 4]))
    original = vertices.copy()
    scene = SimpleNamespace(origin_lon=-75, origin_lat=-50, local_crs='EPSG:32718')
    rgba = sample_terrain_imagery(path, SimpleNamespace(vertices=vertices), scene)
    np.testing.assert_array_equal(rgba, [[10, 50, 90, 255], [20, 60, 100, 128],
                                         [0, 0, 0, 0], [0, 0, 0, 0]])
    np.testing.assert_array_equal(vertices, original)
    assert not rgba.flags.writeable
    assert sha256(path.read_bytes()).digest() == digest


def test_nodata_and_invalid_vertices(tmp_path):
    path = tmp_path / 'mask.tif'
    write_image(path, count=3)
    with rasterio.open(path, 'r+') as ds:
        ds.write_mask(np.array([[255, 0], [255, 255]], dtype=np.uint8))
    scene = SimpleNamespace(origin_lon=-75, origin_lat=-50, local_crs='EPSG:4326')
    terrain = SimpleNamespace(vertices=np.array([[-74.995, -50.005, 0], [-74.985, -50.005, 0],
                                                  [np.nan, np.nan, np.nan]]))
    rgba = sample_terrain_imagery(path, terrain, scene)
    np.testing.assert_array_equal(rgba, [[10, 50, 90, 255], [0, 0, 0, 0], [0, 0, 0, 0]])


def test_budget_crs_and_cancellation(tmp_path):
    path = tmp_path / 'image.tif'
    write_image(path)
    scene = SimpleNamespace(origin_lon=-75, origin_lat=-50, local_crs='EPSG:4326')
    terrain = SimpleNamespace(vertices=np.zeros((100, 3)))
    with pytest.raises(SceneError, match='budget'):
        sample_terrain_imagery(path, terrain, scene, max_work_bytes=4096)
    scene.origin_lon = None
    with pytest.raises(SceneError, match='geographic scene'):
        sample_terrain_imagery(path, terrain, scene)
    scene.origin_lon = -75
    def cancel():
        raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError, match='cancelled'):
        sample_terrain_imagery(path, terrain, scene, check=cancel)


def test_face_coverage_detects_interior_hole_and_preserves_other_faces(tmp_path):
    path=tmp_path/'partial.tif';data=np.full((4,100,100),255,dtype=np.uint8)
    data[:3]=np.array([25,80,140],dtype=np.uint8)[:,None,None]
    data[3,20,20]=0
    with rasterio.open(path,'w',driver='GTiff',width=100,height=100,count=4,dtype='uint8',
                       crs='EPSG:4326',transform=from_origin(0,100,1,1)) as ds:ds.write(data)
    before=sha256(path.read_bytes()).digest()
    vertices=np.array([[10.5,89.5,1],[40.5,89.5,1],[10.5,59.5,1],
                       [60.5,39.5,2],[80.5,39.5,2],[60.5,19.5,2]])
    terrain=SimpleNamespace(vertices=vertices,faces=np.array([[0,1,2],[3,4,5]]))
    scene=SimpleNamespace(origin_lon=0,origin_lat=0,local_crs='EPSG:4326')
    rgba,coverage=sample_terrain_imagery(path,terrain,scene,include_face_coverage=True)
    assert np.all(rgba[:,3]==255) and coverage.tolist()==[False,True]
    assert not coverage.flags.writeable and sha256(path.read_bytes()).digest()==before


def test_face_coverage_rejects_partial_or_semitransparent(tmp_path):
    path=tmp_path/'partial.tif';data=np.full((4,20,20),255,dtype=np.uint8);data[3,5,5]=128
    with rasterio.open(path,'w',driver='GTiff',width=20,height=20,count=4,dtype='uint8',
                       crs='EPSG:4326',transform=from_origin(0,20,1,1)) as ds:ds.write(data)
    vertices=np.array([[2.5,17.5,0],[8.5,17.5,0],[2.5,11.5,0],
                       [18.5,9.5,0],[22.5,9.5,0],[18.5,5.5,0]])
    terrain=SimpleNamespace(vertices=vertices,faces=np.array([[0,1,2],[3,4,5]]))
    scene=SimpleNamespace(origin_lon=0,origin_lat=0,local_crs='EPSG:4326')
    _,coverage=sample_terrain_imagery(path,terrain,scene,include_face_coverage=True)
    assert coverage.tolist()==[False,False]


def test_face_coverage_checks_interior_dataset_mask(tmp_path):
    path=tmp_path/'masked.tif';data=np.full((3,30,30),150,dtype=np.uint8)
    mask=np.full((30,30),255,dtype=np.uint8);mask[9,9]=0
    with rasterio.open(path,'w',driver='GTiff',width=30,height=30,count=3,dtype='uint8',
                       crs='EPSG:4326',transform=from_origin(0,30,1,1)) as ds:
        ds.write(data);ds.write_mask(mask)
    vertices=np.array([[3.5,26.5,0],[15.5,26.5,0],[3.5,14.5,0]])
    terrain=SimpleNamespace(vertices=vertices,faces=np.array([[0,1,2]]))
    scene=SimpleNamespace(origin_lon=0,origin_lat=0,local_crs='EPSG:4326')
    rgba,coverage=sample_terrain_imagery(path,terrain,scene,include_face_coverage=True)
    assert np.all(rgba[:,3]==255) and coverage.tolist()==[False]
