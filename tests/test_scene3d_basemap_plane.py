from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.scene3d.basemap_plane import prepare_basemap_plane
from echodzpro.scene3d.geometry import SceneError


def scene():
    return SimpleNamespace(origin_lon=-73.,origin_lat=-50.,
        local_crs='+proj=aeqd +lat_0=-50 +lon_0=-73 +datum=WGS84 +units=m +type=crs',
        tracks=(SimpleNamespace(points=np.array([[0.,0.,0.],[100.,50.,0.]])),))


def test_flat_plane_is_bounded_relative_and_keeps_colors():
    def fetch(plan,**kwargs):
        rgba=np.full((256,256,4),255,dtype=np.uint8);rgba[:,:,:3]=[12,34,56]
        return SimpleNamespace(rgba=rgba,bounds=plan.bounds,missing=())
    terrain,colors=prepare_basemap_plane(scene(),fetch=fetch,grid_size=16)
    assert len(terrain.vertices)==256 and np.all(terrain.vertices[:,2]==-.01)
    assert len(terrain.faces)==2*15*15 and 'not elevation' in terrain.vertical_reference
    assert 'not terrain' in terrain.warnings[0] and np.all(colors[:,:3]==[12,34,56])


def test_missing_imagery_and_missing_crs_are_not_fabricated():
    def missing(plan,**kwargs):
        return SimpleNamespace(rgba=np.zeros((256,256,4),dtype=np.uint8),bounds=plan.bounds,missing=((1,1,1),))
    with pytest.raises(SceneError,match='missing or transparent'):
        prepare_basemap_plane(scene(),fetch=missing)
    _,_,coverage=prepare_basemap_plane(scene(),fetch=missing,grid_size=16,include_face_coverage=True)
    assert not coverage.any()
    s=scene();s.origin_lon=None
    with pytest.raises(SceneError,match='geographic'):
        prepare_basemap_plane(s,fetch=missing)


def test_partial_basemap_keeps_unavailable_area_neutral():
    from pyproj import Transformer
    s=scene();x,y=Transformer.from_crs(s.local_crs,'EPSG:3857',always_xy=True).transform(50,25)
    def fetch(plan,**kwargs):
        rgba=np.full((256,256,4),255,dtype=np.uint8);rgba[:,:,:3]=[12,34,56];rgba[:,128:,3]=0
        return SimpleNamespace(rgba=rgba,bounds=(x-300,y-300,x+300,y+300),missing=((1,1,1),))
    terrain,colors,coverage=prepare_basemap_plane(s,fetch=fetch,grid_size=32,include_face_coverage=True)
    assert len(coverage)==len(terrain.faces) and coverage.any() and (~coverage).any()
    assert np.any(colors[:,3]==0) and np.any(colors[:,3]==255)


def test_basemap_flag_requires_geographic_reference():
    from echodzpro.scene3d.worker import validate_payload
    payload={'version':1,'tracks':[{'name':'A','modality':'Seismics','points':[[0,0,0],[1,1,0]],
        'segments':[[0,2]],'active':True,'color':'#ffffff'}],'basemap_enabled':True}
    with pytest.raises(ValueError,match='geographic reference'):validate_payload(payload)
    from test_scene3d_gpr_integration import payload as radar_payload
    assert radar_payload()['basemap_enabled'] is False


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_automatic_basemap_is_relative_and_never_overlays_dem(qtbot,monkeypatch):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_curtain_integration import scene_payload
    import echodzpro.scene3d.basemap_plane as module
    payload=scene_payload();payload.update(origin_lon=-73.,origin_lat=-50.,local_origin_xy=None,
        local_crs='+proj=aeqd +lat_0=-50 +lon_0=-73 +datum=WGS84 +units=m +type=crs',basemap_enabled=True)
    def fake(scene,**kwargs):
        vertices=np.array([[0.,0.,-.01],[1.,0.,-.01],[0.,1.,-.01]])
        return Terrain(vertices,np.array([[0,1,2]]),'Esri plane','relative; not elevation',(),(0,0)),np.full((3,4),255,dtype=np.uint8),np.ones(1,dtype=bool)
    monkeypatch.setattr(module,'prepare_basemap_plane',fake)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(lambda:any(r[0].parent().text(0)=='Basemap' for r in window._scene_layers),timeout=10000)
    base=next(r for r in window._scene_layers if r[0].parent().text(0)=='Basemap')
    assert base[1].GetVisibility() and 'not elevation' in base[0].toolTip(0)
    assert window._measurement_frame_for(base[1].parts[0]) is None
    terrain=Terrain(np.array([[0.,0.,100.],[1.,0.,100.],[0.,1.,100.]]),np.array([[0,1,2]]),
                    'DEM','EGM2008',(),(0,0))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    dem=next(r for r in window._scene_layers if r[0].parent().text(0)=='Terrain')
    assert dem[1].GetVisibility() and not base[1].GetVisibility()
    base[0].setCheckState(0,Qt.CheckState.Checked)
    assert base[1].GetVisibility() and not dem[1].GetVisibility()
    window.close()


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_partial_basemap_explains_neutral_faces(qtbot,monkeypatch):
    from PySide6.QtWidgets import QLabel
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_curtain_integration import scene_payload
    import echodzpro.scene3d.basemap_plane as module
    payload=scene_payload();payload.update(origin_lon=-73.,origin_lat=-50.,local_origin_xy=None,
        local_crs='+proj=aeqd +lat_0=-50 +lon_0=-73 +datum=WGS84 +units=m +type=crs',basemap_enabled=True)
    def fake(scene,**kwargs):
        vertices=np.array([[0.,0.,-.01],[1.,0.,-.01],[0.,1.,-.01],
                           [2.,0.,-.01],[3.,0.,-.01],[2.,1.,-.01]])
        return Terrain(vertices,np.array([[0,1,2],[3,4,5]]),'Esri plane','relative; not elevation',(),(0,0)),np.full((6,4),255,dtype=np.uint8),np.array([True,False])
    monkeypatch.setattr(module,'prepare_basemap_plane',fake)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(lambda:any(r[0].parent().text(0)=='Basemap' for r in window._scene_layers),timeout=10000)
    base=next(r for r in window._scene_layers if r[0].parent().text(0)=='Basemap')
    assert len(base[1].parts)==2 and '1 faces' in base[0].toolTip(0)
    assert any('Gray indicates unavailable' in label.text() and label.isVisible() for label in window.findChildren(QLabel))
    window.close()


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_sidevu_flat_plan_and_relative_imagery_share_only_visual_plane(qtbot,monkeypatch):
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_sidevu_integration import payload as side_payload
    import echodzpro.scene3d.basemap_plane as module
    p=side_payload();p.update(origin_lon=-73.,origin_lat=-50.,local_origin_xy=None,
        local_crs='+proj=aeqd +lat_0=-50 +lon_0=-73 +datum=WGS84 +units=m +type=crs',basemap_enabled=True)
    def fake(scene,**kwargs):
        vertices=np.array([[0.,0.,-.01],[1.,0.,-.01],[0.,1.,-.01]])
        return Terrain(vertices,np.array([[0,1,2]]),'Esri plane','relative; not elevation',(),(0,0)),np.full((3,4),255,dtype=np.uint8),np.ones(1,dtype=bool)
    monkeypatch.setattr(module,'prepare_basemap_plane',fake)
    window=create_window(validate_payload(p));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(lambda:any(r[0].parent().text(0)=='Basemap' for r in window._scene_layers),timeout=10000)
    base=next(r for r in window._scene_layers if r[0].parent().text(0)=='Basemap')
    sides=[r for r in window._scene_layers if r[0].parent().text(0)=='SideVu plan']
    assert base[1].GetVisibility() and all(r[1].GetVisibility() for r in sides)
    window.close()


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_recorded_bottom_and_satellite_plane_remain_isolated_after_async_load(qtbot,monkeypatch):
    from threading import Event
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.worker import create_window,validate_payload
    import echodzpro.scene3d.basemap_plane as module
    reference='User-confirmed depth below transducer; relative, not an elevation or vertical datum'
    provenance='Instrument-recorded bottom; depth convention confirmed by user; no draft, water level or datum correction'
    track={'name':'RSD','entry_id':'rsd','modality':'Traditional','points':[[0,0,0],[1,1,0]],
           'positions':[0,1],'segments':[[0,2]],'active':True,'color':'#ffffff'}
    bottom={'entry_id':'rsd','profile_name':'RSD','name':'Recorded bottom','color':'#00ffff',
            'vertices':[[0,0,-2],[1,1,-3]],'positions':[0,1],'segments':[[0,2]],
            'vertical_reference':reference,'provenance':provenance}
    payload={'version':1,'tracks':[track],'recorded_bottom':[bottom],
             'origin_lon':-73.,'origin_lat':-50.,'local_origin_xy':None,
             'local_crs':'+proj=aeqd +lat_0=-50 +lon_0=-73 +datum=WGS84 +units=m +type=crs',
             'basemap_enabled':True}
    release=Event()
    def fake(scene,**kwargs):
        if not release.wait(5):raise RuntimeError('Test timed out waiting for recorded-bottom selection')
        vertices=np.array([[0.,0.,-.01],[1.,0.,-.01],[0.,1.,-.01]])
        return Terrain(vertices,np.array([[0,1,2]]),'Esri plane','relative; not elevation',(),(0,0)),np.full((3,4),255,dtype=np.uint8),np.ones(1,dtype=bool)
    monkeypatch.setattr(module,'prepare_basemap_plane',fake)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    recorded=next(r for r in window._scene_layers if r[0].parent().text(0)=='Recorded bottom (relative)')
    recorded[0].setCheckState(0,Qt.CheckState.Unchecked)
    recorded[0].setCheckState(0,Qt.CheckState.Checked)
    assert recorded[1].GetVisibility()
    release.set()
    qtbot.waitUntil(lambda:any(r[0].parent().text(0)=='Basemap' for r in window._scene_layers),timeout=10000)
    base=next(r for r in window._scene_layers if r[0].parent().text(0)=='Basemap')
    assert recorded[1].GetVisibility() and not base[1].GetVisibility()
    base[0].setCheckState(0,Qt.CheckState.Checked)
    assert base[1].GetVisibility() and not recorded[1].GetVisibility()
    recorded[0].setCheckState(0,Qt.CheckState.Checked)
    assert recorded[1].GetVisibility() and not base[1].GetVisibility()
    window.close()


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_explicit_recorded_bottom_satellite_overlay_and_export(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QFileDialog,QLabel,QMessageBox,QPushButton
    from PySide6.QtGui import QImage
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.import_scene import load_scene
    import echodzpro.scene3d.basemap_plane as module
    reference='User-confirmed depth below transducer; relative, not an elevation or vertical datum'
    provenance='Instrument-recorded bottom; depth convention confirmed by user; no draft, water level or datum correction'
    track={'name':'RSD','entry_id':'rsd','modality':'Traditional','points':[[0,0,0],[1,1,0]],
           'positions':[0,1],'segments':[[0,2]],'active':True,'color':'#ffffff'}
    bottom={'entry_id':'rsd','profile_name':'RSD','name':'Recorded bottom','color':'#00ffff',
            'vertices':[[0,0,-2],[1,1,-3]],'positions':[0,1],'segments':[[0,2]],
            'vertical_reference':reference,'provenance':provenance}
    payload={'version':1,'tracks':[track],'recorded_bottom':[bottom],
             'origin_lon':-73.,'origin_lat':-50.,'local_origin_xy':None,
             'local_crs':'+proj=aeqd +lat_0=-50 +lon_0=-73 +datum=WGS84 +units=m +type=crs',
             'basemap_enabled':True}
    def fake(scene,**kwargs):
        vertices=np.array([[0.,0.,-.01],[1.,0.,-.01],[0.,1.,-.01]])
        return Terrain(vertices,np.array([[0,1,2]]),'Esri plane','relative; not elevation',(),(0,0)),np.full((3,4),255,dtype=np.uint8),np.ones(1,dtype=bool)
    monkeypatch.setattr(module,'prepare_basemap_plane',fake)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(lambda:any(r[0].parent().text(0)=='Basemap' for r in window._scene_layers),timeout=10000)
    base=next(r for r in window._scene_layers if r[0].parent().text(0)=='Basemap')
    recorded=next(r for r in window._scene_layers if r[0].parent().text(0)=='Recorded bottom (relative)')
    button=window.findChild(QPushButton,'recordedBasemapOverlay3D');assert button.isEnabled()
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.No)
    button.click();assert not button.isChecked() and recorded[1].GetVisibility() and not base[1].GetVisibility()
    prompts=[]
    def confirm(*args):
        prompts.append(args[2]);return QMessageBox.StandardButton.Yes
    monkeypatch.setattr(QMessageBox,'question',confirm)
    button.click();assert button.isChecked() and recorded[1].GetVisibility() and base[1].GetVisibility()
    assert '−0.01 m' in prompts[-1] and 'not terrain' in prompts[-1]
    assert any('arbitrary transducer-relative' in label.text() for label in window.findChildren(QLabel))
    assert window._measurement_frame_for(base[1].parts[0]) is None
    warnings=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    image=tmp_path/'relative-overlay.png'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(image),'PNG (*.png)'))
    menu=window.findChild(QPushButton,'exportScene3D').menu()
    next(action for action in menu.actions() if action.text()=='Image PNG…').trigger()
    caption=QImage(str(image)).text('Description')
    assert 'arbitrary transducer-relative' in caption and 'not terrain' in caption
    target=tmp_path/'relative-overlay.zip';window._start_scene_export(str(target))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings and target.is_file()
    manifest,_=load_scene(target)
    selected=[m for m in manifest['layers'] if m['visible'] and m['group'] in ('Basemap','Recorded bottom (relative)')]
    assert len(selected)==2 and all('user-confirmed arbitrary transducer-relative' in m['provenance'] for m in selected)
    button.click();assert not button.isChecked() and recorded[1].GetVisibility() and not base[1].GetVisibility()
    # Isolation remains the default again after the permission is turned off.
    base[0].setCheckState(0,Qt.CheckState.Checked)
    assert base[1].GetVisibility() and not recorded[1].GetVisibility()
    button.click();assert recorded[1].GetVisibility() and base[1].GetVisibility()
    navigation=next(r for r in window._scene_layers if r[0].parent().text(0)=='Navigation')
    navigation[0].setCheckState(0,Qt.CheckState.Checked)
    assert navigation[1].GetVisibility() and base[1].GetVisibility() and not recorded[1].GetVisibility()
    button.click()
    assert not button.isChecked() and navigation[1].GetVisibility() and base[1].GetVisibility()
    window.close()


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_closing_cancels_satellite_job(qtbot,monkeypatch):
    from threading import Event
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_curtain_integration import scene_payload
    import echodzpro.scene3d.basemap_plane as module
    p=scene_payload();p.update(origin_lon=-73.,origin_lat=-50.,local_origin_xy=None,
        local_crs='+proj=aeqd +lat_0=-50 +lon_0=-73 +datum=WGS84 +units=m +type=crs',basemap_enabled=True)
    entered=Event();release=Event()
    def slow(scene,check=None,**kwargs):
        entered.set();assert release.wait(5);check()
    monkeypatch.setattr(module,'prepare_basemap_plane',slow)
    window=create_window(validate_payload(p));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(entered.is_set,timeout=5000)
    window.close();assert window._close_when_ready
    release.set();qtbot.waitUntil(lambda:window._basemap_job is None,timeout=5000)
    assert not window.isVisible()


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_close_waits_for_finished_job_callback_before_closing_vtk(qtbot):
    from types import SimpleNamespace
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    cancelled=[]
    # The worker has stopped but the queued finished handler has not yet
    # cleared the slot. A direct VTK close here could race with that handler.
    job=SimpleNamespace(isRunning=lambda:False,token=SimpleNamespace(cancel=lambda:cancelled.append(True)))
    window._basemap_job=job;window.close()
    assert cancelled and window.isVisible() and window._close_when_ready and not window._vtk_closed
    window._basemap_job=None;window.close()
    assert not window.isVisible() and window._vtk_closed


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_deferred_satellite_start_does_not_run_after_close(qtbot,monkeypatch):
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_curtain_integration import scene_payload
    import echodzpro.scene3d.basemap_plane as module
    p=scene_payload();p.update(origin_lon=-73.,origin_lat=-50.,local_origin_xy=None,
        local_crs='+proj=aeqd +lat_0=-50 +lon_0=-73 +datum=WGS84 +units=m +type=crs',basemap_enabled=True)
    called=[];monkeypatch.setattr(module,'prepare_basemap_plane',lambda *a,**k:called.append(True))
    window=create_window(validate_payload(p));qtbot.addWidget(window);window.show();window.close()
    qtbot.wait(50)
    assert window._vtk_closed and window._basemap_job is None and not called


@pytest.mark.skipif(not (__import__('os').environ.get('ECHODZPRO_TEST_3D') and
                        __import__('os').environ.get('ECHODZPRO_TEST_RSD') and
                        __import__('os').environ.get('ECHODZPRO_TEST_ESRI_ONLINE')),
                    reason='Explicitly authorized real Esri and RSD test not configured')
def test_real_esri_plane_in_rsd_viewer(qtbot,tmp_path):
    import hashlib,os
    from pathlib import Path
    from echodzpro.domain.profile import Modality
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window,validate_payload
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    entry=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    payload=_payload([entry],{entry.profile.source:'EPSG:4326'},entry.id,basemap_enabled=True)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(lambda:window._basemap_job is None and any(r[0].parent().text(0)=='Basemap' for r in window._scene_layers),timeout=30000)
    base=next(r for r in window._scene_layers if r[0].parent().text(0)=='Basemap')
    assert base[1].GetVisibility() and window._terrain_data is None
    assert 'not elevation' in base[0].toolTip(0) and digest()==before
    window.close()
