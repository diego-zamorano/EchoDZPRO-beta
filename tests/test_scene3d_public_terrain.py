"""Opt-in network regression with public, non-project coordinates."""
import hashlib
import os
from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from pyproj import CRS, Transformer


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_PUBLIC_DEM'),reason='Public online DEM test not requested')
def test_public_copernicus_mesh_matches_source_samples(tmp_path):
    from echodzpro.readers.io import CancellationToken
    from echodzpro.scene3d.terrain_online import prepare_online_terrain

    # Synthetic 2D profile near Zurich; not derived from user acquisitions.
    lon,lat=8.54,47.37
    local=CRS.from_proj4(f'+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +type=crs')
    track=SimpleNamespace(points=np.array([[-150.,-200.,0.],[150.,200.,0.]]))
    scene=SimpleNamespace(origin_lon=lon,origin_lat=lat,local_crs=local.to_string(),tracks=[track])
    cache=tmp_path/'cache';token=CancellationToken()
    terrain=prepare_online_terrain(scene,cache,token=token,max_points=10000)
    tiles=list(cache.glob('*.tif'));assert len(tiles)==1
    with tiles[0].open('rb') as source:before=hashlib.file_digest(source,'sha256').digest()
    assert 'EGM2008' in terrain.vertical_reference and 'not bathymetry' in terrain.warnings[0]
    assert len(terrain.faces)>0 and np.isfinite(terrain.vertices[terrain.faces]).all()
    vertices=terrain.vertices[np.unique(terrain.faces)]
    indices=np.linspace(0,len(vertices)-1,min(50,len(vertices)),dtype=int)
    sampled=vertices[indices]
    x,y=Transformer.from_crs(local,4326,always_xy=True).transform(sampled[:,0],sampled[:,1])
    with rasterio.open(tiles[0]) as raster:
        values=np.array([v[0] for v in raster.sample(zip(x,y),masked=True)])
        expected=values*float(raster.scales[0])+float(raster.offsets[0])
    np.testing.assert_allclose(sampled[:,2],expected,rtol=0,atol=1e-3)
    with tiles[0].open('rb') as source:assert hashlib.file_digest(source,'sha256').digest()==before


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_PUBLIC_DEM'),reason='Public online DEM test not requested')
def test_adjacent_public_copernicus_tiles_join_without_changing_source_heights(tmp_path):
    from echodzpro.readers.io import CancellationToken
    from echodzpro.scene3d.terrain_online import prepare_online_terrain
    # Fixed public location crossing 8°E; unrelated to project acquisitions.
    lon,lat=8.,47.37
    local=CRS.from_proj4(f'+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +type=crs')
    scene=SimpleNamespace(origin_lon=lon,origin_lat=lat,local_crs=local.to_string(),
        tracks=[SimpleNamespace(points=np.array([[-200.,-100.,0.],[200.,100.,0.]]))])
    cache=tmp_path/'public-cache'
    terrain=prepare_online_terrain(scene,cache,token=CancellationToken(),max_points=10000)
    tiles=sorted(cache.glob('*.tif'));assert len(tiles)==2
    before=[]
    for path in tiles:
        with path.open('rb') as source:before.append(hashlib.file_digest(source,'sha256').digest())
    assert any('pixel centres' in warning for warning in terrain.warnings)
    triangles=terrain.vertices[terrain.faces]
    assert np.any((triangles[:,:,0].min(axis=1)<0)&(triangles[:,:,0].max(axis=1)>0))
    vertices=terrain.vertices[np.unique(terrain.faces)]
    indices=np.linspace(0,len(vertices)-1,min(60,len(vertices)),dtype=int)
    samples=vertices[indices]
    xs,ys=Transformer.from_crs(local,4326,always_xy=True).transform(samples[:,0],samples[:,1])
    for path in tiles:
        with rasterio.open(path) as raster:
            chosen=[i for i,x in enumerate(xs) if raster.bounds.left<=x<raster.bounds.right]
            assert chosen
            expected=np.array([v[0] for v in raster.sample(((xs[i],ys[i]) for i in chosen),masked=True)])
            expected=expected*float(raster.scales[0])+float(raster.offsets[0])
            np.testing.assert_allclose(samples[chosen,2],expected,atol=1e-3,rtol=0)
    after=[]
    for path in tiles:
        with path.open('rb') as source:after.append(hashlib.file_digest(source,'sha256').digest())
    assert before==after


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_PUBLIC_DEM'),reason='Public online DEM test not requested')
def test_four_public_tiles_at_degree_junction(tmp_path):
    import shutil
    from echodzpro.readers.io import CancellationToken
    from echodzpro.scene3d.terrain_online import prepare_online_terrain,scene_bounds,_shape
    from echodzpro.scene3d.copernicus import DEMTile
    # Fixed public degree junction in Switzerland, unrelated to project data.
    lon,lat=8.,47.
    local=CRS.from_proj4(f'+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +type=crs')
    scene=SimpleNamespace(origin_lon=lon,origin_lat=lat,local_crs=local.to_string(),
        tracks=[SimpleNamespace(points=np.array([[-200.,-200.,0.],[200.,200.,0.]]))])
    cache=tmp_path/'public-four';cache.mkdir()
    seed=os.environ.get('ECHODZPRO_PUBLIC_TILE_CACHE')
    if seed:
        from pathlib import Path
        for path in Path(seed).glob('Copernicus_DSM_COG_10_N4[67]_00_E00[78]_00_DEM.tif'):
            shutil.copy2(path,cache/path.name)
    terrain=prepare_online_terrain(scene,cache,token=CancellationToken(),max_points=10000)
    tiles=sorted(cache.glob('*.tif'));assert len(tiles)==4
    assert any('pixel centres' in warning for warning in terrain.warnings)
    assert not any('could not be aligned' in warning for warning in terrain.warnings)
    # Source rasters have half-pixel georeferencing offsets: the shared
    # corner is not necessarily at precisely (0,0) in the local projection.
    # Identify junction faces by the source tile of each vertex instead.
    ordered=[]
    for south in (46,47):
        for west in (7,8):
            path=next(p for p in tiles if f'N{south}_00_E00{west}_' in p.name)
            ordered.append(DEMTile(south,west,30,path,'public cached test',True))
    bounds=scene_bounds(scene)
    offsets=np.cumsum([0]+[int(np.prod(_shape(t,bounds,2500))) for t in ordered])
    groups=np.searchsorted(offsets[1:],terrain.faces,side='right')
    junction=np.array([face for face,owners in zip(terrain.faces,groups) if len(set(owners))>=3])
    assert len(junction)==2
    xyz=terrain.vertices[junction]
    assert np.all(np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])[:,2]>1e-6)
    points=terrain.vertices[np.unique(terrain.faces)]
    xs,ys=Transformer.from_crs(local,4326,always_xy=True).transform(points[:,0],points[:,1])
    for path in tiles:
        with rasterio.open(path) as raster:
            inside=np.flatnonzero((xs>=raster.bounds.left)&(xs<raster.bounds.right)&
                                  (ys>=raster.bounds.bottom)&(ys<raster.bounds.top))
            assert len(inside)>0
            chosen=inside[np.linspace(0,len(inside)-1,min(15,len(inside)),dtype=int)]
            expected=np.array([v[0] for v in raster.sample(((xs[i],ys[i]) for i in chosen),masked=True)])
            expected=expected*float(raster.scales[0])+float(raster.offsets[0])
            np.testing.assert_allclose(points[chosen,2],expected,atol=1e-3,rtol=0)
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(path) for path in tiles]
    again=prepare_online_terrain(scene,cache,token=CancellationToken(),max_points=10000)
    assert len(again.faces)==len(terrain.faces)
    assert [digest(path) for path in tiles]==before


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_PUBLIC_DEM_TILE') and os.getenv('ECHODZPRO_TEST_3D')),
                    reason='Public cached DEM and native VTK not configured')
def test_public_dem_scene_export_preserves_real_elevations(qtbot,tmp_path,monkeypatch):
    from pathlib import Path
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.readers.io import CancellationToken
    from echodzpro.scene3d.copernicus import DEMTile,DEMAcquisition
    from echodzpro.scene3d.terrain_online import prepare_online_terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.import_scene import load_scene
    from test_scene3d_curtain_integration import scene_payload

    path=Path(os.environ['ECHODZPRO_PUBLIC_DEM_TILE'])
    with path.open('rb') as source:before=hashlib.file_digest(source,'sha256').digest()
    lon,lat=8.54,47.37
    crs=CRS.from_proj4(f'+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +type=crs')
    track=SimpleNamespace(points=np.array([[-150.,-200.,0.],[150.,200.,0.]]))
    scene=SimpleNamespace(origin_lon=lon,origin_lat=lat,local_crs=crs.to_string(),tracks=[track])
    tile=DEMTile(47,8,30,path,'public cached test tile',True)
    terrain=prepare_online_terrain(scene,tmp_path/'unused',token=CancellationToken(),max_points=10000,
        fetch=lambda *a,**k:DEMAcquisition((tile,),()))
    payload=scene_payload();payload.update(origin_lon=lon,origin_lat=lat,local_crs=crs.to_string(),local_origin_xy=None)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    errors=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:errors.append(text))
    output=tmp_path/'public_terrain_scene.zip';window._start_scene_export(str(output))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=30000)
    assert not errors and output.is_file()
    _,parts=load_scene(output)
    meta,data=next((m,d) for m,d in parts if m['group']=='Terrain')
    assert 'EGM2008' in meta['vertical_reference'] and data.GetNumberOfPolys()==len(terrain.faces)
    original=terrain.vertices[np.unique(terrain.faces),2]
    saved=np.array([data.GetPoint(i)[2] for i in range(data.GetNumberOfPoints())])
    np.testing.assert_allclose([saved.min(),saved.max()],[original.min(),original.max()],atol=1e-5)
    with path.open('rb') as source:assert hashlib.file_digest(source,'sha256').digest()==before
    window.close()


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_PUBLIC_DEM_TILE') and os.getenv('ECHODZPRO_TEST_PUBLIC_ESRI')),
                    reason='Public cached DEM and public Esri request not configured')
def test_public_esri_imagery_over_real_dem(tmp_path):
    from pathlib import Path
    from echodzpro.readers.io import CancellationToken
    from echodzpro.scene3d.copernicus import DEMTile,DEMAcquisition
    from echodzpro.scene3d.terrain_online import prepare_online_terrain
    from echodzpro.scene3d.tilemap import plan_tiles
    from echodzpro.scene3d.esri_tiles import fetch_mosaic
    from echodzpro.scene3d.esri_terrain import sample_mosaic_on_terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from vtkmodules.util.numpy_support import vtk_to_numpy

    path=Path(os.environ['ECHODZPRO_PUBLIC_DEM_TILE'])
    with path.open('rb') as source:before=hashlib.file_digest(source,'sha256').digest()
    lon,lat=8.54,47.37
    local=CRS.from_proj4(f'+proj=aeqd +lat_0={lat} +lon_0={lon} +datum=WGS84 +units=m +type=crs')
    scene=SimpleNamespace(origin_lon=lon,origin_lat=lat,local_crs=local.to_string(),
        tracks=[SimpleNamespace(points=np.array([[-150.,-200.,0.],[150.,200.,0.]]))])
    tile=DEMTile(47,8,30,path,'public cached test tile',True)
    terrain=prepare_online_terrain(scene,tmp_path/'unused',token=CancellationToken(),max_points=10000,
        fetch=lambda *a,**k:DEMAcquisition((tile,),()))
    original=terrain.vertices.copy()
    image_scene=SimpleNamespace(origin_lon=lon,origin_lat=lat,local_crs=local.to_string(),
        tracks=[SimpleNamespace(points=terrain.vertices[np.unique(terrain.faces)])])
    plan=plan_tiles(image_scene,cap=4)
    mosaic=fetch_mosaic(plan);assert not mosaic.missing and 'Esri' in mosaic.attribution
    colors,coverage=sample_mosaic_on_terrain(mosaic,terrain,scene,include_face_coverage=True)
    actors=build_terrain_actors(terrain,colors,texture_faces=coverage)
    assert actors.textured_faces>0 and actors.textured_faces+actors.neutral_faces==len(terrain.faces)
    data=actors.textured.GetMapper().GetInput();vtk_colors=vtk_to_numpy(data.GetPointData().GetArray('ImageryRGBA'))
    assert len(np.unique(vtk_colors[:,:3],axis=0))>10
    np.testing.assert_array_equal(terrain.vertices,original)
    with path.open('rb') as source:assert hashlib.file_digest(source,'sha256').digest()==before
