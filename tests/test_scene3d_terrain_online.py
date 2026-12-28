from types import SimpleNamespace
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.scene3d.copernicus import DEMTile, DEMAcquisition
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.terrain_online import prepare_online_terrain, scene_bounds


def scene():
    return SimpleNamespace(origin_lon=0., origin_lat=.5,
        local_crs='+proj=aeqd +lat_0=.5 +lon_0=0 +datum=WGS84 +units=m +type=crs',
        tracks=[SimpleNamespace(points=np.array([[-10000,-4000,0],[10000,4000,0]],float))])


def tile(tmp_path, west, missing=False, south=0):
    path=tmp_path / f'{south}_{west}.tif'
    data=np.full((100,100),100,dtype='float32')
    if missing: data[49:51,98:100]=-9999
    with rasterio.open(path,'w',driver='GTiff',height=100,width=100,count=1,
                       dtype='float32',crs='EPSG:4326',transform=from_origin(west,south+1,.01,.01),nodata=-9999) as out:
        out.write(data,1)
        out.set_band_unit(1,'m')
    return DEMTile(south,west,30,path,'https://example.invalid',True)


def test_two_tiles_join_aligned_valid_edges_without_crossing_nodata(tmp_path):
    from echodzpro.scene3d.terrain_online import _shape
    tiles=(tile(tmp_path,-1,True),tile(tmp_path,0))
    def fetch(*args,**kwargs): return DEMAcquisition(tiles,((1,1),))
    result=prepare_online_terrain(scene(),tmp_path,token=CancellationToken(),max_points=400,fetch=fetch)
    assert len(result.vertices)<=400 and len(result.faces)>0
    assert np.isnan(result.vertices).any()
    assert np.isfinite(result.vertices[result.faces]).all()
    first_count=np.prod(_shape(tiles[0],scene_bounds(scene()),200))
    crossing=(result.faces<first_count).any(axis=1)&(result.faces>=first_count).any(axis=1)
    assert crossing.any()
    assert any('pixel centres' in warning for warning in result.warnings)
    assert 'EGM2008' in result.vertical_reference and any('gaps' in x for x in result.warnings)
    assert not result.vertices.flags.writeable


def test_bounds_limits_and_cancellation(tmp_path):
    s=scene()
    with pytest.raises(SceneError): scene_bounds(s,minimum_span_m=0)
    s.tracks=[]
    with pytest.raises(SceneError,match='navigation'): scene_bounds(s)
    token=CancellationToken(); token.cancel()
    with pytest.raises(Cancelled): prepare_online_terrain(scene(),tmp_path,token=token)
    with pytest.raises(SceneError,match='budget'):
        prepare_online_terrain(scene(),tmp_path,token=CancellationToken(),max_points=10)


def test_empty_tile_does_not_discard_valid_neighbor(tmp_path):
    first=tile(tmp_path,-1)
    with rasterio.open(first.path,'r+') as out:
        out.write(np.full((100,100),-9999,dtype='float32'),1)
    second=tile(tmp_path,0)
    def fetch(*args,**kwargs): return DEMAcquisition((first,second),())
    result=prepare_online_terrain(scene(),tmp_path,token=CancellationToken(),max_points=400,fetch=fetch)
    assert len(result.faces)>0
    assert any('no complete cells' in message for message in result.warnings)


def test_joined_terrain_survives_vtk_scene_export(tmp_path):
    pytest.importorskip('vtkmodules')
    import hashlib
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.export_scene import export_scene
    from echodzpro.scene3d.import_scene import load_scene
    from test_scene3d_export_scene import layer
    tiles=(tile(tmp_path,-1,True),tile(tmp_path,0))
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(t.path) for t in tiles]
    terrain=prepare_online_terrain(scene(),tmp_path,token=CancellationToken(),max_points=400,
                                   fetch=lambda *a,**k:DEMAcquisition(tiles,()))
    actor=build_terrain_actors(terrain).neutral
    part=layer('Synthetic joined DEM',terrain.vertical_reference)
    part['data']=actor.GetMapper().GetInput();part['group']='Terrain'
    part['provenance']='; '.join(terrain.warnings)
    output=tmp_path/'joined.zip';export_scene([part],output,horizontal_reference='local test',camera={})
    _,parts=load_scene(output);meta,mesh=parts[0]
    cells=vtk_to_numpy(mesh.GetPolys().GetData()).reshape(-1,4)[:,1:]
    np.testing.assert_array_equal(cells,terrain.faces)
    assert 'pixel centres' in meta['provenance']
    assert [digest(t.path) for t in tiles]==before


def test_four_tile_junction_full_pipeline_preserves_missing_corner(tmp_path):
    from echodzpro.scene3d.terrain_online import _shape
    local=SimpleNamespace(origin_lon=0.,origin_lat=0.,
        local_crs='+proj=aeqd +lat_0=0 +lon_0=0 +datum=WGS84 +units=m +type=crs',
        tracks=[SimpleNamespace(points=np.array([[-10000.,-10000.,0.],[10000.,10000.,0.]]))])
    tiles=tuple(tile(tmp_path,west,south=south) for south,west in ((-1,-1),(-1,0),(0,-1),(0,0)))
    def fetch(*args,**kwargs):return DEMAcquisition(tiles,())
    bounds=scene_bounds(local)
    sizes=[np.prod(_shape(t,bounds,250)) for t in tiles]
    offsets=np.cumsum([0]+sizes)
    result=prepare_online_terrain(local,tmp_path,token=CancellationToken(),max_points=1000,fetch=fetch)
    groups=np.searchsorted(offsets[1:],result.faces,side='right')
    across=sum(len(set(face))>=3 for face in groups)
    assert across==2 and np.isfinite(result.vertices[result.faces]).all()
    pytest.importorskip('vtkmodules')
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.export_scene import export_scene
    from echodzpro.scene3d.import_scene import load_scene
    from test_scene3d_export_scene import layer
    part=layer('Synthetic four-tile terrain',result.vertical_reference)
    part['data']=build_terrain_actors(result).neutral.GetMapper().GetInput()
    part['group']='Terrain';part['provenance']='; '.join(result.warnings)
    output=tmp_path/'four-tile.zip';export_scene([part],output,horizontal_reference='local test',camera={})
    _,parts=load_scene(output)
    cells=vtk_to_numpy(parts[0][1].GetPolys().GetData()).reshape(-1,4)[:,1:]
    np.testing.assert_array_equal(cells,result.faces)
    # SW's north-east source pixel touches the four-tile junction.
    with rasterio.open(tiles[0].path,'r+') as dataset:
        data=dataset.read(1);data[0,-1]=-9999;dataset.write(data,1)
    missing=prepare_online_terrain(local,tmp_path,token=CancellationToken(),max_points=1000,fetch=fetch)
    groups=np.searchsorted(offsets[1:],missing.faces,side='right')
    assert not any(len(set(face))>=3 for face in groups)
    assert np.isnan(missing.vertices).any() and np.isfinite(missing.vertices[missing.faces]).all()
