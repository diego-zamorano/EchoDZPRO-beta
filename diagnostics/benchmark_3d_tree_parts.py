import time,json
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from echodzpro.scene3d.worker import create_window
app=QApplication([])
tracks=[{'name':f'test-{i}','entry_id':f's{i}','modality':'Seismics','points':[[0.,float(i),0.],[100.,float(i),0.]],'segments':[[0,2]],'active':i==0,'color':'#ffffff'} for i in range(250)]
w=create_window({'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],'tracks':tracks,'basemap_enabled':False});w.resize(1280,800);w.show();w._vtk_widget.Initialize();app.processEvents();w._vtk_widget.GetRenderWindow().Render();app.processEvents()
g=w._scene_layers_tree.topLevelItem(0);out=[]
for i in range(10):
 t=time.perf_counter();g.setCheckState(0,Qt.CheckState.Unchecked if i%2==0 else Qt.CheckState.Checked);a=time.perf_counter();app.processEvents();b=time.perf_counter();out.append([round((a-t)*1000,2),round((b-a)*1000,2)])
print(json.dumps({'scope':'synthetic 250 tracks, ms: synchronous state change and render; then Qt events','samples':out}));w.close();app.processEvents()
