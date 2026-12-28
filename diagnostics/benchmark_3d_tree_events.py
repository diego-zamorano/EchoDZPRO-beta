import sys,time,json
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from echodzpro.scene3d.worker import create_window
class App(QApplication):
 def notify(self, receiver, event):
  t=time.perf_counter()
  try:return super().notify(receiver,event)
  finally:
   elapsed=(time.perf_counter()-t)*1000
   if elapsed>20:print(json.dumps({'slow_ms':round(elapsed,2),'receiver':receiver.metaObject().className(),'event':event.type().name}),flush=True)
app=App([]);n=250
tracks=[{'name':f'test-{i}','entry_id':f's{i}','modality':'Seismics','points':[[0.,float(i),0.],[100.,float(i),0.]],'segments':[[0,2]],'active':i==0,'color':'#ffffff'} for i in range(n)]
w=create_window({'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],'tracks':tracks,'basemap_enabled':False});w.resize(1280,800);w.show();w._vtk_widget.Initialize();app.processEvents();w._vtk_widget.GetRenderWindow().Render();app.processEvents()
mode=sys.argv[1]
if mode=='settled':
 from PySide6.QtTest import QTest
 QTest.qWait(500)
tree=w._scene_layers_tree;group=tree.topLevelItem(0);seq=[]
if mode=='updates_off':tree.setUpdatesEnabled(False)
if mode=='vtk_updates_off':w._vtk_widget.setUpdatesEnabled(False)
if mode=='fixed_actor':
 from vtkmodules.vtkFiltersSources import vtkSphereSource
 from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper
 sphere=vtkSphereSource();mapper=vtkPolyDataMapper();mapper.SetInputConnection(sphere.GetOutputPort());fixed=vtkActor();fixed.SetMapper(mapper);w._vtk_renderer.AddActor(fixed);w._vtk_widget.GetRenderWindow().Render();app.processEvents()
for i in range(4):
 print(json.dumps({'phase':'toggle_start','i':i,'size':[w._vtk_widget.width(),w._vtk_widget.height()]}),flush=True)
 t=time.perf_counter()
 if mode=='single':group.child(0).setCheckState(0,Qt.CheckState.Unchecked if i%2==0 else Qt.CheckState.Checked)
 elif mode=='paint':w._vtk_widget.update()
 elif mode!='idle':group.setCheckState(0,Qt.CheckState.Unchecked if i%2==0 else Qt.CheckState.Checked)
 a=time.perf_counter();app.processEvents();b=time.perf_counter();seq.append([round((a-t)*1000,2),round((b-a)*1000,2)]);print(json.dumps({'phase':'end','i':i,'size':[w._vtk_widget.width(),w._vtk_widget.height()]}),flush=True)
print(json.dumps({'mode':mode,'pairs_ms':seq}),flush=True);w.close();app.processEvents()
