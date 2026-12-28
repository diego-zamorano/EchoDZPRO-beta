import json,time,statistics
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from echodzpro.scene3d.worker import create_window
app=QApplication([])
for n in (1,50,250):
 tracks=[{'name':f'test-{i}','entry_id':f's{i}','modality':'Seismics','points':[[0.,float(i),0.],[100.,float(i),0.]],'segments':[[0,2]],'active':i==0,'color':'#ffffff'} for i in range(n)]
 payload={'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],'tracks':tracks,'basemap_enabled':False}
 t=time.perf_counter();w=create_window(payload);created=time.perf_counter();w.resize(1280,800);w.show();w._vtk_widget.Initialize();app.processEvents();w._vtk_widget.GetRenderWindow().Render();ready=time.perf_counter()
 g=w._scene_layers_tree.topLevelItem(0);samples=[]
 for i in range(10):
  st=time.perf_counter();g.setCheckState(0,Qt.CheckState.Unchecked if i%2==0 else Qt.CheckState.Checked);app.processEvents();samples.append((time.perf_counter()-st)*1000)
 print(json.dumps({'tracks':n,'scene_create_ms':round((created-t)*1000,1),'display_ready_ms':round((ready-created)*1000,1),'toggle_group_ms_median':round(statistics.median(samples),2),'toggle_group_ms_max':round(max(samples),2)}),flush=True)
 w.close();app.processEvents()
