from types import SimpleNamespace
import numpy as np
import pytest
from pyproj import Transformer
from echodzpro.scene3d.esri_terrain import sample_mosaic_on_terrain
from echodzpro.scene3d.geometry import SceneError

def fixtures():
    crs='+proj=aeqd +lat_0=-50 +lon_0=-73 +datum=WGS84 +units=m +type=crs'
    x,y=Transformer.from_crs(4326,3857,always_xy=True).transform(-73,-50)
    mosaic=SimpleNamespace(rgba=np.full((8,8,4),255,dtype=np.uint8),missing=(),bounds=(x-1000,y-1000,x+1000,y+1000))
    terrain=SimpleNamespace(vertices=np.array([[0.,0.,2.],[10.,0.,3.],[0.,10.,4.]]),faces=np.array([[0,1,2]]))
    scene=SimpleNamespace(local_crs=crs,origin_lon=-73,origin_lat=-50)
    return mosaic,terrain,scene

def test_project_complete_mosaic_to_terrain():
    mosaic,terrain,scene=fixtures()
    mosaic.rgba[:,:,:3]=[12,34,56]
    original=terrain.vertices.copy()
    result=sample_mosaic_on_terrain(mosaic,terrain,scene)
    np.testing.assert_array_equal(result,np.tile([12,34,56,255],(3,1)))
    np.testing.assert_array_equal(terrain.vertices,original)
    assert not result.flags.writeable

def test_missing_and_uncovered_imagery_are_rejected():
    mosaic,terrain,scene=fixtures()
    mosaic.rgba[0,0,3]=0
    with pytest.raises(SceneError,match='missing or transparent'):
        sample_mosaic_on_terrain(mosaic,terrain,scene)
    mosaic.rgba[0,0,3]=255; terrain.vertices[0,0]=1e6
    with pytest.raises(SceneError,match='cover'):
        sample_mosaic_on_terrain(mosaic,terrain,scene)


def test_partial_mosaic_keeps_missing_pixels_neutral_by_face():
    rgba=np.full((100,100,4),255,dtype=np.uint8);rgba[:,:,:3]=[12,34,56];rgba[20,20,3]=0
    mosaic=SimpleNamespace(rgba=rgba,missing=((1,1,1),),bounds=(0,0,100,100))
    terrain=SimpleNamespace(vertices=np.array([[10.5,89.5,0],[40.5,89.5,0],[10.5,59.5,0],
                                               [60.5,39.5,0],[80.5,39.5,0],[60.5,19.5,0]]),
                            faces=np.array([[0,1,2],[3,4,5]]))
    scene=SimpleNamespace(local_crs='EPSG:3857',origin_lon=0,origin_lat=0)
    colors,coverage=sample_mosaic_on_terrain(mosaic,terrain,scene,include_face_coverage=True)
    assert np.all(colors[:,3]==255) and coverage.tolist()==[False,True]
    assert not coverage.flags.writeable
