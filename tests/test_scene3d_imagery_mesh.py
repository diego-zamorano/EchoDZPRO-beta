from types import SimpleNamespace
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.imagery import sample_terrain_imagery
from echodzpro.scene3d.imagery_mesh import refine_imagery_mesh


def test_refinement_preserves_plane_holes_and_inputs():
    vertices=np.array([[0.,0.,2.],[2.,0.,4.],[0.,2.,6.],[2.,2.,8.],
                       [np.nan,np.nan,np.nan]])
    # The upper-right triangle is absent, as for a DEM hole.
    faces=np.array([[0,1,2]],dtype=np.int64)
    before=vertices.copy(); original_faces=faces.copy()
    refined=refine_imagery_mesh(SimpleNamespace(vertices=vertices,faces=faces),levels=2)
    assert refined.refinement_levels==2 and len(refined.faces)==16
    used=refined.vertices[np.unique(refined.faces)]
    assert np.all(used[:,0]+used[:,1]<=2.)
    np.testing.assert_allclose(used[:,2],2+used[:,0]+2*used[:,1])
    np.testing.assert_array_equal(vertices,before)
    np.testing.assert_array_equal(faces,original_faces)
    assert not refined.vertices.flags.writeable and not refined.faces.flags.writeable


def test_refinement_adds_real_imagery_samples(tmp_path):
    path=tmp_path/'imagery.tif'
    image=np.zeros((3,32,32),dtype=np.uint8);image[0]=200;image[:,4,16]=[0,0,255]
    with rasterio.open(path,'w',driver='GTiff',width=32,height=32,count=3,dtype='uint8',
                       crs='EPSG:4326',transform=from_origin(0,32,1,1)) as ds:
        ds.write(image)
    terrain=SimpleNamespace(vertices=np.array([[4.5,27.5,0.],[28.5,27.5,0.],[4.5,3.5,0.]]),
                            faces=np.array([[0,1,2]],dtype=np.int64))
    scene=SimpleNamespace(origin_lon=0,origin_lat=0,local_crs='EPSG:4326')
    coarse=sample_terrain_imagery(path,terrain,scene)
    refined=refine_imagery_mesh(terrain,levels=1)
    colors=sample_terrain_imagery(path,refined,scene)
    assert not np.any(coarse[:,2]==255)
    assert np.any(np.all(colors==[0,0,255,255],axis=1))


def test_budget_cancellation_and_invalid_mesh():
    terrain=SimpleNamespace(vertices=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]),
                            faces=np.array([[0,1,2]],dtype=np.int64))
    result=refine_imagery_mesh(terrain,max_vertices=4)
    assert result.refinement_levels==0 and len(result.faces)==1
    with pytest.raises(RuntimeError,match='cancelled'):
        refine_imagery_mesh(terrain,check=lambda: (_ for _ in ()).throw(RuntimeError('cancelled')))
    terrain.faces=np.array([[0,1,4]])
    with pytest.raises(SceneError,match='Invalid terrain'):
        refine_imagery_mesh(terrain)
