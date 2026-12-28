"""Observe input-to-filter latency for a synthetic 250-track scene."""
import json
import statistics
import time
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from echodzpro.scene3d.worker import create_window

app=QApplication([])
tracks=[{'name':f'track-{i:03d}','entry_id':f's{i}','modality':'Seismics',
         'points':[[0.,float(i),0.],[100.,float(i),0.]],'segments':[[0,2]],
         'active':i==0,'color':'#ffffff'} for i in range(250)]
payload={'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],
         'tracks':tracks,'basemap_enabled':False}
window=create_window(payload);window.resize(1280,800);window.show()
window._vtk_widget.Initialize();app.processEvents()
rows=window._scene_layers;durations=[]
for i in range(6):
    selected=rows[i][0];start=time.perf_counter()
    window._layer_search_3d.setText(f'track-{i:03d}')
    while sum(not row.isHidden() for row,_,_ in rows)!=1 or selected.isHidden():
        QTest.qWait(5)
        if time.perf_counter()-start>5:raise RuntimeError('Tree search timed out.')
    durations.append((time.perf_counter()-start)*1000)
window._layer_search_3d.clear();QTest.qWait(150)
if any(row.isHidden() for row,_,_ in rows):raise RuntimeError('Search did not restore the tree.')
print(json.dumps({'tracks':len(rows),'input_to_filter_ms_median':round(statistics.median(durations),1),
                  'input_to_filter_ms_max':round(max(durations),1),'debounce_ms':100,
                  'scope':'Synthetic tree, one workstation; not a GPU or mouse benchmark.'}))
window.close();app.processEvents()
