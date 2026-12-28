import os
import numpy as np
import pytest

pytestmark=pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')

def test_scene_initial_profile_tracks_and_navigation_hidden(qtbot):
 from dataclasses import replace
 from echodzpro.scene3d.launch import _payload
 from echodzpro.scene3d.worker import create_window,validate_payload
 from test_scene3d_detail_tiles import source
 first,_,_=source();second=replace(first,id='second-profile')
 scene=_payload([first,second],{first.profile.source:'EPSG:32718'},first.id,
                curtain_options={e.id:(1500.,None,99.,False) for e in (first,second)})
 w=create_window(validate_payload(scene));qtbot.addWidget(w);w.show();w._vtk_widget.Initialize()
 rows=[(row,actor,w._scene_layer_metadata[id(row)]) for row,actor,_ in w._scene_layers]
 curtains=[(r,a,m) for r,a,m in rows if m.get('kind')=='curtain']
 assert [m['entry_id'] for r,a,m in curtains if a.GetVisibility()]==[first.id]
 nav=[(r,a) for r,a,m in rows if r.parent().text(0)=='Navigation']
 assert len(nav)==2 and all(a.GetVisibility() and r.parent().isHidden() for r,a in nav)
 search=w._layer_search_3d;search.setText('second');qtbot.wait(200);search.clear();qtbot.wait(200)
 assert all(r.parent().isHidden() for r,a in nav)
 w._force_close=True;w.close()


def test_dem_visual_overlay_keeps_curtain_and_disables_measurement(qtbot):
 from echodzpro.scene3d.worker import create_window,validate_payload
 from echodzpro.scene3d.terrain import Terrain
 from echodzpro.scene3d.terrain_render import build_terrain_actors
 from test_scene3d_curtain_integration import scene_payload
 w=create_window(validate_payload(scene_payload()));qtbot.addWidget(w);w.show();w._vtk_widget.Initialize()
 verts=np.array([[0.,0.,100.],[20.,0.,100.],[0.,20.,100.],[20.,20.,100.]])
 faces=np.array([[0,1,2],[1,3,2]],dtype='i8')
 terrain=Terrain(verts,faces,'Copernicus DEM GLO-30','EGM2008',(),(2,2))
 w._install_terrain(terrain,build_terrain_actors(terrain),False,visual_overlay=True)
 rows=[(r,a,w._scene_layer_metadata[id(r)]) for r,a,_ in w._scene_layers]
 curtain=next(a for r,a,m in rows if m.get('kind')=='curtain')
 terrain_row,terrain_actor=next((r,a) for r,a,m in rows if r.parent().text(0)=='Terrain')
 assert curtain.GetVisibility() and terrain_actor.GetVisibility()
 assert curtain.GetPosition()[2]==pytest.approx(100.)
 assert w._measurement_frame_for(curtain) is None
 from PySide6.QtCore import Qt
 terrain_row.setCheckState(0,Qt.CheckState.Unchecked)
 assert curtain.GetPosition()[2]==pytest.approx(0.) and curtain.GetVisibility()
 terrain_row.setCheckState(0,Qt.CheckState.Checked)
 assert curtain.GetVisibility() and terrain_actor.GetVisibility() and curtain.GetPosition()[2]==pytest.approx(100.)
 w._force_close=True;w.close()


def test_dark_toolbar_icons_are_contrasting(qtbot):
 from PySide6.QtWidgets import QPushButton
 from echodzpro.scene3d.worker import create_window
 from test_scene3d_curtain_integration import scene_payload
 w=create_window(scene_payload());qtbot.addWidget(w);w.show();w._vtk_widget.Initialize()
 theme=w.findChild(QPushButton,'sceneTheme3D');theme.click()
 image=theme.icon().pixmap(24,24).toImage()
 rgb=[image.pixelColor(x,y) for x in range(image.width()) for y in range(image.height()) if image.pixelColor(x,y).alpha()>150]
 assert rgb and max(min(p.red(),p.green(),p.blue()) for p in rgb)>180
 w._force_close=True;w.close()

def test_online_dem_options_progress_and_coexistence(qtbot,monkeypatch):
 from echodzpro.scene3d.launch import _payload
 from echodzpro.scene3d.worker import create_window,validate_payload
 from echodzpro.scene3d.terrain import Terrain
 from test_scene3d_detail_tiles import source
 from PySide6.QtWidgets import QMessageBox
 from echodzpro.scene3d import terrain_online
 entry,_,_=source();scene=_payload([entry],{entry.profile.source:'EPSG:32718'},entry.id,
                                  curtain_options={entry.id:(1500.,None,99.,False)})
 w=create_window(validate_payload(scene));qtbot.addWidget(w);w.show();w._vtk_widget.Initialize()
 verts=np.array([[0.,0.,100.],[20.,0.,100.],[0.,20.,100.],[20.,20.,100.]])
 terrain=Terrain(verts,np.array([[0,1,2],[1,3,2]],dtype='i8'),'Copernicus DEM GLO-30','EGM2008',(),(2,2))
 called=[]
 def fake(scene,cache_dir,**kwargs):
  called.append(kwargs);kwargs['progress'](1,2,'Downloading test');kwargs['token'].check();return terrain
 monkeypatch.setattr(terrain_online,'prepare_online_terrain',fake)
 errors=[];monkeypatch.setattr(QMessageBox,'warning',lambda *args:errors.append(args[2]))
 options={'radius_km':2.,'resolution_m':90,'fallback':False,'water_mask_path':'copernicus','style':'elevation','visual_overlay':True}
 w._start_terrain(None,online=True,options=options)
 assert w._terrain_job is not None and w._terrain_progress_dialog is not None
 qtbot.waitUntil(lambda:w._terrain_job is None,timeout=15000)
 assert not errors and called[0]['radius_km']==2 and called[0]['resolution_m']==90
 assert called[0]['water_mask_path']=='copernicus'
 assert w._terrain_data is terrain and w._terrain_style=='elevation' and w._visual_overlay_height==100
 rows=[(r,a,w._scene_layer_metadata[id(r)]) for r,a,_ in w._scene_layers]
 assert any(a.GetVisibility() for r,a,m in rows if r.parent().text(0)=='Terrain')
 assert any(a.GetVisibility() for r,a,m in rows if m.get('kind')=='curtain')
 w._force_close=True;w.close()

def test_hover_information_contains_display_coordinates_and_trace(qtbot):
 from echodzpro.scene3d.worker import create_window
 from test_scene3d_curtain_integration import scene_payload
 from PySide6.QtWidgets import QLabel
 w=create_window(scene_payload());qtbot.addWidget(w);w.show();w._vtk_widget.Initialize()
 actor=next(a for row,a,_ in w._scene_layers if w._scene_layer_metadata[id(row)].get('kind')=='curtain')
 class Picker:
  def InitializePickList(self):pass
  def PickFromListOn(self):pass
  def AddPickList(self,actor):pass
  def Pick(self,*args):return True
  def GetActor(self):return actor
  def GetPointId(self):return 0
  def GetPickPosition(self):return (12.5,21.,-3.)
 w._hover_info.picker=Picker();w._hover_info.update()
 label=w.findChild(QLabel,'sceneCursorInfo3D')
 assert 'line.txt' in label.text() and 'X local 12.50 m' in label.text() and 'Y local 21.00 m' in label.text()
 assert 'Z visual -3.00 m' in label.text() and 'Trace ≈1' in label.text()
 w._force_close=True;w.close()
