import copy,json
import pytest
from echodzpro.scene3d.project_scene import validate
from echodzpro.projects import Project,save_project
from echodzpro.readers.rsd_project import reopen_rsd
from test_merge_026 import file


def scene():
 return {'version':1,'frame':{'local_crs':'EPSG:32718','origin_lon':-73.,'origin_lat':-50.,'local_origin_xy':[1.,2.]},
  'camera':{'position':[10.,20.,30.],'focal_point':[0.,0.,0.],'view_up':[0.,0.,1.],'parallel':False,'parallel_scale':100.,'view_angle':30.,'exaggeration':2.},
  'layers':[{'key':['Seismic curtains','first','curtain','ORIGINAL',0],'visible':True,'opacity':70,'label':'original name'}],
  'tracks':[{'id':'first','requested':True}],'labels':[{'id':'first','name':'line','visible':False}],
  'measurements':[{'start':[0.,0.,0.],'end':[3.,4.,12.],'origin':0.,'vertical_reference':'relative plane','provenance':'measured endpoints'}],
  'dark':True,'unsupported':['DEM and satellite imagery are not saved in the project.']}


def test_scene_state_project_roundtrip_and_legacy(tmp_path):
 entry=file(tmp_path,'first.txt',1,30);project=Project([entry]);project._scene3d_state=scene()
 source=entry.path.read_bytes();path=save_project(project,tmp_path/'session.echo')
 payload=json.loads(path.read_text(encoding='utf-8'));assert payload['schema']==8 and payload['scene3d']==scene()
 reopened=reopen_rsd(path,mixed=True).project;assert reopened._scene3d_state==scene()
 assert entry.path.read_bytes()==source
 project._scene3d_state=None;legacy=save_project(project,tmp_path/'legacy.echo')
 assert reopen_rsd(legacy,mixed=True).project._scene3d_state is None


def test_scene_state_rejects_invalid_camera_and_duplicate_identity():
 s=scene();s['camera']['position']=[0.,0.,0.]
 with pytest.raises(ValueError):validate(s)
 s=scene();s['tracks'].append(copy.deepcopy(s['tracks'][0]))
 with pytest.raises(ValueError):validate(s)
 s=scene();s['measurements'][0]['end'][1]=float('nan')
 with pytest.raises(ValueError):validate(s)

def test_scene_capture_restore_state_and_measurements(qtbot):
 import os
 if not os.getenv('ECHODZPRO_TEST_3D'):pytest.skip('Native VTK required')
 from PySide6.QtCore import Qt
 from echodzpro.scene3d.worker import create_window,validate_payload
 from echodzpro.scene3d.project_scene import capture_scene,restore_scene
 from test_scene3d_rsd_mode_visibility import example
 data=example();data.update(local_crs='Unassigned local XY (m)',origin_lon=None,origin_lat=None,local_origin_xy=[0.,0.])
 payload=validate_payload(data)
 a=create_window(payload);qtbot.addWidget(a);a.show();a._vtk_widget.Initialize()
 meta=a._scene_layer_metadata
 row,actor,opacity=next((r,v,o) for r,v,o in a._scene_layers if meta[id(r)].get('entry_id')=='0-Traditional' and meta[id(r)].get('kind')=='curtain')
 opacity.setValue(63);a._request_navigation(('0-Traditional',),False)
 a._measurement_tool.restore_measurements([dict(start=[0.,0.,0.],end=[3.,4.,12.],origin=0.,vertical_reference='relative plane',provenance='test endpoints')],1.)
 state=capture_scene(a,payload)
 assert any(not x['requested'] for x in state['tracks']) and state['measurements']
 b=create_window(payload);qtbot.addWidget(b);b.show();b._vtk_widget.Initialize()
 warnings=restore_scene(b,payload,state)
 matched=next((r,v,o) for r,v,o in b._scene_layers if b._scene_layer_metadata[id(r)].get('entry_id')=='0-Traditional' and b._scene_layer_metadata[id(r)].get('kind')=='curtain')
 assert matched[2].value()==63 and not b._track_visibility.state('0-Traditional').requested
 assert b._measurement_tool.measurements()[0][0].distance_m==13
 assert not warnings
 a._force_close=True;a.close();b._force_close=True;b.close()

def test_unrestorable_terrain_is_explicit_and_measurements_not_misplaced(qtbot):
 import os
 if not os.getenv('ECHODZPRO_TEST_3D'):pytest.skip('Native VTK required')
 from echodzpro.scene3d.worker import create_window,validate_payload
 from echodzpro.scene3d.project_scene import capture_scene,restore_scene
 from test_scene3d_rsd_mode_visibility import example
 data=example();data.update(local_crs='Unassigned local XY (m)',origin_lon=None,origin_lat=None,local_origin_xy=[0.,0.]);payload=validate_payload(data)
 a=create_window(payload);qtbot.addWidget(a);a.show();a._vtk_widget.Initialize()
 a._terrain_data=object()
 a._measurement_tool.restore_measurements([dict(start=[0.,0.,0.],end=[3.,4.,12.],origin=0.,vertical_reference='relative plane',provenance='test endpoints')],1.)
 state=capture_scene(a,payload);assert any('DEM' in w for w in state['unsupported'])
 a._terrain_data=None
 b=create_window(payload);qtbot.addWidget(b);b.show();b._vtk_widget.Initialize()
 warnings=restore_scene(b,payload,state)
 assert any('measurements were not restored' in w for w in warnings)
 assert not b._measurement_tool.measurements()
 a._force_close=True;a.close();b._force_close=True;b.close()

def test_invalid_scene_never_replaces_existing_project(tmp_path):
 entry=file(tmp_path,'first.txt',1,30);project=Project([entry]);path=tmp_path/'session.echo'
 path.write_bytes(b'previous project')
 invalid=scene();invalid['camera']['position']=[0.,0.,0.];project._scene3d_state=invalid
 with pytest.raises(ValueError):save_project(project,path)
 assert path.read_bytes()==b'previous project'

from test_airborne_surface_storage import entries, _reference, _load

def test_schema8_preserves_airborne_surface_reference(tmp_path,entries):
 from echodzpro.projects import load_project
 import numpy as np
 project=Project(entries);reference=_reference(entries[0].profile)
 project.set_surface_reference('air',reference,csv_sha256='b'*64);project._scene3d_state=scene()
 path=save_project(project,tmp_path/'air.echo');loaded=load_project(path,_load)
 assert loaded._scene3d_state==scene()
 np.testing.assert_array_equal(loaded.surface_reference('air').surface_ns,reference.surface_ns)

def test_scene_process_capture_is_correlated_and_fails_if_stale(qtbot):
 from PySide6.QtCore import QObject,Signal,QTimer
 from PySide6.QtWidgets import QWidget
 from echodzpro.scene3d.launch import SceneProcess
 class Plot(QObject):trace_hovered=Signal(object)
 class Window(QWidget):
  def __init__(self):super().__init__();self.plot=Plot(self)
 class Socket:
  def write(self,raw):
   message=json.loads(raw)
   assert message['type']=='capture_project_scene'
   QTimer.singleShot(0,lambda:process.project_scene_reply.emit({'id':message['value'],'state':scene()}))
   return len(raw)
  def flush(self):pass
 window=Window();qtbot.addWidget(window);process=SceneProcess(window);process.ready=True;process.socket=Socket()
 process._cut_snapshot_current=lambda:True
 assert process.capture_project_scene()==scene()
 process._cut_snapshot_current=lambda:False
 with pytest.raises(ValueError,match='no longer matches'):process.capture_project_scene()

def test_scene_state_ipc_capture_and_restore(qtbot):
 import os
 if not os.getenv('ECHODZPRO_TEST_3D'):pytest.skip('Native VTK required')
 from PySide6.QtWidgets import QMessageBox
 from echodzpro.ui.main import MainWindow
 window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
 window.show();window.open_demo();window.actions['scene3d'].trigger();controller=window._scene3d_process
 qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=60000)
 assert controller.ready,window.statusBar().currentMessage()
 state=controller.capture_project_scene()
 assert state['version']==1 and isinstance(state['layers'],list) and state['tracks']
 assert state['frame']['local_crs']
 window.session.project._scene3d_state=state
 controller._restore_project_scene()
 qtbot.waitUntil(lambda:controller._project_scene_restore_result is not None or not controller.ready,timeout=15000)
 assert controller._project_scene_restore_result==[]
 controller.stop();window._dirty=False;window.close()

def test_save_reopen_project_3d_child_roundtrip(tmp_path,qtbot,monkeypatch):
 import os
 if not os.getenv('ECHODZPRO_TEST_3D'):pytest.skip('Native VTK required')
 from PySide6.QtWidgets import QFileDialog,QMessageBox
 from echodzpro.ui.main import MainWindow
 from echodzpro.ui.qt_tiles import TileLayer
 entry=file(tmp_path,'line.txt',1,30)
 monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
 path=tmp_path/'project.echo'
 monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:(str(path),''))
 errors=[];monkeypatch.setattr(QMessageBox,'warning',lambda *args:errors.append(args[2]))
 window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False));window.attach_project(Project([entry]));window.show()
 monkeypatch.setattr(window.track_plot,'source_reference',lambda profile:'EPSG:4326')
 window.actions['scene3d'].trigger();controller=window._scene3d_process
 qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=60000)
 assert controller.ready,window.statusBar().currentMessage()
 window.save_rsd_project()
 assert not errors and path.exists()
 reopened=reopen_rsd(path,mixed=True).project
 assert reopened._scene3d_state is not None and reopened._scene3d_state['tracks']
 controller.stop();window._dirty=False;window.close()
 second=MainWindow();qtbot.addWidget(second,before_close_func=lambda obj:setattr(obj,'_dirty',False));second.attach_project(reopened);second.show()
 monkeypatch.setattr(second.track_plot,'source_reference',lambda profile:'EPSG:4326')
 second.actions['scene3d'].trigger();child=second._scene3d_process
 qtbot.waitUntil(lambda:child._project_scene_restore_result is not None or (child.job is None and child.process is None),timeout=60000)
 assert child._project_scene_restore_result==[] and not errors
 child.stop();second._dirty=False;second.close()

def test_scene_restores_processed_variant_and_camera(qtbot):
 import os
 if not os.getenv('ECHODZPRO_TEST_3D'):pytest.skip('Native VTK required')
 from PySide6.QtCore import Qt
 from echodzpro.processing import Stack
 from echodzpro.scene3d.worker import create_window
 from echodzpro.scene3d.project_scene import capture_scene,restore_scene
 from test_scene3d_curtain_integration import scene_payload
 payload=scene_payload(processing=Stack().add('Gain',2))
 a=create_window(payload);qtbot.addWidget(a);a.show();a._vtk_widget.Initialize()
 meta=a._scene_layer_metadata
 rows={meta[id(r)].get('data_layer'):(r,v,o) for r,v,o in a._scene_layers if meta[id(r)].get('kind')=='curtain'}
 rows['ORIGINAL'][0].setCheckState(0,Qt.CheckState.Checked)
 rows['PROCESSED'][0].setCheckState(0,Qt.CheckState.Unchecked)
 rows['ORIGINAL'][2].setValue(34)
 a._scene_theme_button.setChecked(True)
 a._profile_labels.set_name('line','Alias');a._profile_labels.set_visible('line',True)
 a._profile_name_enabled['line']=True
 state=capture_scene(a,payload)
 b=create_window(payload);qtbot.addWidget(b);b.show();b._vtk_widget.Initialize()
 assert restore_scene(b,payload,state)==[]
 meta=b._scene_layer_metadata
 rows={meta[id(r)].get('data_layer'):(r,v,o) for r,v,o in b._scene_layers if meta[id(r)].get('kind')=='curtain'}
 assert bool(rows['ORIGINAL'][1].GetVisibility()) and not rows['PROCESSED'][1].GetVisibility()
 assert rows['ORIGINAL'][2].value()==34 and b._scene_theme_button.isChecked()
 assert b._profile_labels.name('line')=='Alias' and b._profile_name_enabled['line']
 assert b._capture_camera()==state['camera']
 a._force_close=True;a.close();b._force_close=True;b.close()
