from types import SimpleNamespace
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from echodzpro.readers.io import CancellationToken
from echodzpro.scene3d.terrain_online import scene_bounds,prepare_online_terrain
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.terrain import Terrain
from echodzpro.scene3d.terrain_water_mask import remove_water_from_terrain
from echodzpro.scene3d.terrain_display import elevation_rgba
from echodzpro.scene3d.copernicus_ui import CopernicusOptionsDialog
from test_scene3d_terrain_online import scene,tile
from echodzpro.scene3d.copernicus import DEMAcquisition


def test_radius_is_margin_around_all_tracks_and_resolution_propagates(tmp_path):
    small=scene_bounds(scene(),radius_km=1);large=scene_bounds(scene(),radius_km=3)
    assert large[0]<small[0] and large[1]<small[1] and large[2]>small[2] and large[3]>small[3]
    with pytest.raises(SceneError):scene_bounds(scene(),radius_km=101)
    calls=[];progress=[];tiles=(tile(tmp_path,-1),tile(tmp_path,0))
    def fetch(bounds,cache_dir,**kwargs):
        calls.append(kwargs);kwargs['progress'](1,2,'fixture');return DEMAcquisition(tiles,())
    result=prepare_online_terrain(scene(),tmp_path,token=CancellationToken(),max_points=400,
                                 fetch=fetch,radius_km=1,resolution_m=90,fallback=False,
                                 progress=lambda *a:progress.append(a))
    assert len(result.faces)>0 and calls[0]['resolution_m']==90 and calls[0]['fallback'] is False
    assert progress[0][0]==0 and progress[-1][:2]==(100,100)


def test_dialog_options_and_no_implicit_water_mask(qtbot,tmp_path):
    d=CopernicusOptionsDialog();qtbot.addWidget(d)
    d.radius.setValue(12);d.resolution.setCurrentIndex(1);d.style.setCurrentIndex(1)
    d.water.setChecked(True);d.mask_source.setCurrentIndex(1);d._accept();assert d.settings is None
    mask=tmp_path/'mask.tif';mask.write_bytes(b'test')
    d.mask.setText(str(mask));d._accept()
    assert d.settings=={'radius_km':12.,'resolution_m':30,'fallback':False,'style':'elevation','water_mask_path':str(mask),'visual_overlay':True}

    auto=CopernicusOptionsDialog();qtbot.addWidget(auto);auto.water.setChecked(True);auto._accept()
    assert auto.settings['water_mask_path']=='copernicus'


def test_user_water_mask_omits_intersecting_triangles(tmp_path):
    m=tmp_path/'water.tif'
    # 4x4 raster over 0..4 metres; right half water, left half land.
    with rasterio.open(m,'w',driver='GTiff',width=4,height=4,count=1,dtype='uint8',crs='EPSG:3857',transform=from_origin(0,4,1,1)) as out:
        a=np.zeros((4,4),dtype='u1');a[:,2:]=1;out.write(a,1)
    vertices=np.array([[.2,3.8,1],[1.2,3.8,2],[.2,2.8,3],[2.2,3.8,4],[3.2,3.8,5],[2.2,2.8,6]])
    terrain=Terrain(vertices,np.array([[0,1,2],[3,4,5]],dtype='i8'),'test','datum',(),(0,0))
    local=SimpleNamespace(local_crs='EPSG:3857')
    out=remove_water_from_terrain(terrain,local,m)
    np.testing.assert_array_equal(out.faces,[[0,1,2]])
    assert len(terrain.faces)==2 and 'user-supplied' in out.warnings[-1]
    colors=elevation_rgba(out);assert colors.shape==(6,4) and (colors[:,3]==255).all()
    uncovered=Terrain(vertices+np.array([100,0,0]),terrain.faces,'test','datum',(),(0,0))
    with pytest.raises(SceneError,match='cover'):remove_water_from_terrain(uncovered,local,m)

def test_acquire_official_water_mask_and_reuse_cache(tmp_path):
    import io
    from echodzpro.scene3d.copernicus_water import acquire_water_masks
    from echodzpro.scene3d.copernicus import DEMTile
    fixture=tmp_path/'fixture.tif'
    with rasterio.open(fixture,'w',driver='GTiff',width=50,height=50,count=1,dtype='uint8',crs='EPSG:4326',transform=from_origin(0,1,.02,.02)) as out:
        out.write(np.zeros((50,50),dtype='uint8'),1)
    data=fixture.read_bytes();calls=[]
    class Response(io.BytesIO):
        def __init__(self):super().__init__(data);self.headers={'Content-Length':str(len(data))}
    class Opener:
        def open(self,req,timeout):calls.append(req.full_url);return Response()
    t=DEMTile(0,0,30,tmp_path/'dem.tif','https://example.invalid',False)
    cache=tmp_path/'cache';masks=acquire_water_masks([t],cache,token=CancellationToken(),opener=Opener())
    assert masks[(0,0,30)].exists() and len(calls)==1
    assert calls[0].endswith('_DEM/AUXFILES/Copernicus_DSM_COG_10_N00_00_E000_00_WBM.tif')
    acquire_water_masks([t],cache,token=CancellationToken(),opener=Opener());assert len(calls)==1


def test_official_water_mask_keeps_rivers_and_rejects_unknown(tmp_path):
    path=tmp_path/'official.tif';a=np.zeros((4,4),dtype='u1');a[:,2:]=3
    with rasterio.open(path,'w',driver='GTiff',width=4,height=4,count=1,dtype='uint8',crs='EPSG:3857',transform=from_origin(0,4,1,1)) as out:out.write(a,1)
    vertices=np.array([[.2,3.8,1],[1.2,3.8,2],[.2,2.8,3],[2.2,3.8,4],[3.2,3.8,5],[2.2,2.8,6]])
    terrain=Terrain(vertices,np.array([[0,1,2],[3,4,5]],dtype='i8'),'test','datum',(),(0,0))
    local=SimpleNamespace(local_crs='EPSG:3857')
    out=remove_water_from_terrain(terrain,local,path,official=True);assert len(out.faces)==2
    with rasterio.open(path,'r+') as dst:a[:,2:]=2;dst.write(a,1)
    out=remove_water_from_terrain(terrain,local,path,official=True);assert len(out.faces)==1
    with rasterio.open(path,'r+') as dst:a[:,2:]=4;dst.write(a,1)
    with pytest.raises(SceneError,match='unknown category'):remove_water_from_terrain(terrain,local,path,official=True)

def test_terrain_styles_color_and_wireframe():
    pytest.importorskip('vtkmodules')
    from echodzpro.scene3d.terrain_display import apply_wireframe
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    v=np.array([[0.,0.,2.],[1.,0.,5.],[0.,1.,10.],[1.,1.,15.]])
    t=Terrain(v,np.array([[0,1,2],[1,2,3]],dtype='i8'),'test','datum',(),(2,2))
    actors=build_terrain_actors(t,elevation_rgba(t));assert actors.textured is not None
    apply_wireframe(actors,True);assert actors.textured.GetProperty().GetRepresentation()==1
    apply_wireframe(actors,False);assert actors.textured.GetProperty().GetRepresentation()==2

def test_missing_official_mask_does_not_fabricate_water(tmp_path):
    from urllib.error import HTTPError
    from echodzpro.scene3d.copernicus_water import acquire_water_masks
    from echodzpro.scene3d.copernicus import DEMTile,DEMError
    class Missing:
        def open(self,req,timeout):raise HTTPError(req.full_url,404,'missing',{},None)
    tile=DEMTile(0,0,30,tmp_path/'dem.tif','https://example.invalid',False)
    with pytest.raises(DEMError,match='unavailable'):
        acquire_water_masks([tile],tmp_path/'cache',token=CancellationToken(),opener=Missing())
    assert not list((tmp_path/'cache').glob('*.tif'))
