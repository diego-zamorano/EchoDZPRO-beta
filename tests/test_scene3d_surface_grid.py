import numpy as np
import pytest
import rasterio

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.surface_grid import sample_grid, export_grid


def mesh():
    # Plane z=x+2y, with a one-metre hole between the two strips.
    v=np.array([[0,0,0],[1,0,1],[0,2,4],[1,2,5],
                [2,0,2],[3,0,3],[2,2,6],[3,2,7]],float)
    return v,np.array([[0,1,2],[1,3,2],[4,5,6],[5,7,6]])


def test_plane_and_gap():
    z,qc,transform=sample_grid(*mesh(),1)
    assert transform==(0,2,1)
    np.testing.assert_allclose(z[:,[0,2]],[[3.5,5.5],[1.5,3.5]])
    assert np.isnan(z[:,1]).all()
    assert (qc[:,1]==0).all()


def test_overlapping_conflicting_mesh_is_nodata():
    v,f=mesh();v=np.concatenate([v,v+np.array([0,0,10])]);f=np.concatenate([f,f+8])
    z,qc,_=sample_grid(v,f,1)
    assert (qc[:,[0,2]]==2).all()
    assert np.isnan(z).all()


def test_round_trip_and_transaction(tmp_path):
    path=tmp_path/'surface.tif'
    result=export_grid(*mesh(),path,resolution=1,crs='EPSG:32718',vertical_reference='relative zero',provenance='test mesh')
    assert result=={'valid_pixels':4,'conflicting_pixels':0}
    with rasterio.open(path) as src:
        assert src.crs.to_epsg()==32718
        assert src.tags()['vertical_reference']=='relative zero'
        assert np.isnan(src.read(1)[:,1]).all()
        assert (src.read(2)[:,1]==0).all()
    original=path.read_bytes()
    with pytest.raises(RuntimeError):
        export_grid(*mesh(),path,resolution=1,crs='EPSG:32718',vertical_reference='relative zero',provenance='test',check=lambda: (_ for _ in ()).throw(RuntimeError('cancel')))
    assert path.read_bytes()==original


def test_refuses_unknown_crs_and_large_grid(tmp_path):
    with pytest.raises(SceneError):
        export_grid(*mesh(),tmp_path/'s.tif',resolution=1,crs=None,vertical_reference='relative',provenance='test')
    with pytest.raises(SceneError):sample_grid(*mesh(),0.001,max_pixels=10)


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_live_surface_menu_exports_unexaggerated_grid(qtbot,tmp_path,monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QMessageBox,QInputDialog,QFileDialog
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.surface_ui import SurfaceOptions
    payload={'version':1,'local_crs':'EPSG:32718','origin_lon':-73.,'origin_lat':-50.,
             'tracks':[{'name':'line','modality':'Seismics','points':[[0,0,0],[1,1,0]],
                        'segments':[[0,2]],'active':True,'color':'#ffffff'}]}
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    lines=[SimpleNamespace(vertices=[[0,0,-2],[2,0,-2]],segments=((0,2),),vertical_reference='relative zero'),
           SimpleNamespace(vertices=[[0,2,-2],[2,2,-2]],segments=((0,2),),vertical_reference='relative zero')]
    window._start_surface(lines,SurfaceOptions(3.,'operator confirmation'))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    row,actor,_=window._scene_layers[-1]
    window._vertical_exaggeration=2.;actor.SetScale(1,1,2)
    target=tmp_path/'surface.tif';warnings=[]
    monkeypatch.setattr(QInputDialog,'getDouble',lambda *args:(1.,True))
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(target),''))
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:warnings.append(args[-1]))
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    menu=window._make_layer_menu(row)
    next(a for a in menu.actions() if a.objectName()=='exportSurfaceGrid3D').trigger()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings
    with rasterio.open(target) as src:
        assert src.crs.to_epsg()==32718
        np.testing.assert_allclose(src.read(1),-2.)
        assert 'relative' in src.tags()['vertical_reference'].lower()
        assert src.tags()['vertical_exaggeration_applied']=='false'
    window.close()


@pytest.mark.skipif(not (__import__('os').environ.get('ECHODZPRO_TEST_RSD') and __import__('os').environ.get('ECHODZPRO_TEST_RSD_SECOND')),reason='Two real RSD recordings required')
def test_real_recorded_bottom_surface_export_keeps_sources(tmp_path):
    import os,hashlib
    from dataclasses import replace
    from pathlib import Path
    from types import SimpleNamespace
    from echodzpro.domain import Modality
    from echodzpro.readers.traditional import import_traditional
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.scene3d.horizon_surface import interpolate_horizon_surface
    from echodzpro.scene3d.recorded_bottom import recorded_bottom_line,place_recorded_bottom_line
    paths=[Path(os.environ['ECHODZPRO_TEST_RSD']),Path(os.environ['ECHODZPRO_TEST_RSD_SECOND'])]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(p) for p in paths];entries=[]
    for path in paths:
        entry=next(e for e in import_traditional(path).project.entries if e.profile.modality is Modality.TRADITIONAL)
        entries.append(replace(entry,id=f'rsd-{entry.profile.source.sha256}:{entry.profile.source.stream}'))
    scene=build_scene(entries,{e.profile.source:'EPSG:4326' for e in entries},entries[0].id,max_points=4000)
    lines=[]
    for i,entry in enumerate(entries):
        track=next(t for t in scene.tracks if t.entry_id==entry.id)
        line=recorded_bottom_line(entry.profile,track,interpretation='depth_below_transducer')
        line=place_recorded_bottom_line(line,transducer_elevation_m=100+i,transducer_datum='EGM2008',
            terrain_datum='EGM2008',provenance='synthetic test height only')
        start,end=max(line.segments,key=lambda segment:segment[1]-segment[0]);vertices=line.vertices[start:end]
        lines.append(SimpleNamespace(vertices=vertices,segments=((0,len(vertices)),),
                     vertical_reference='Synthetic test datum',source_id=entry.id))
    surface=interpolate_horizon_surface(lines,max_edge_m=100000,horizontal_reference=scene.local_crs)
    step=max(float(np.ptp(surface.vertices[:,0])),float(np.ptp(surface.vertices[:,1])))/100
    path=tmp_path/'real_sample.tif'
    result=export_grid(surface.vertices,surface.faces,path,resolution=step,crs=scene.local_crs,
                       vertical_reference='Synthetic test datum',provenance='Real RSD; synthetic placement heights')
    assert result['valid_pixels']>0
    with rasterio.open(path) as data:assert data.crs and 'Synthetic' in data.tags()['vertical_reference']
    assert [digest(p) for p in paths]==before
