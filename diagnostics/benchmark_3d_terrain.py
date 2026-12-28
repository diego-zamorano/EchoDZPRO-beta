import json,time,statistics
import numpy as np
from PySide6.QtWidgets import QApplication
from echodzpro.scene3d.terrain import Terrain
from echodzpro.scene3d.terrain_render import build_terrain_actors
from echodzpro.scene3d.worker import create_window

n=512; yy,xx=np.mgrid[0:n,0:n];ids=np.arange(n*n).reshape(n,n)
vertices=np.column_stack((xx.ravel(),yy.ravel(),(15*np.sin(xx/40)*np.cos(yy/50)).ravel()))
a=ids[:-1,:-1].ravel();b=ids[:-1,1:].ravel();c=ids[1:,:-1].ravel();d=ids[1:,1:].ravel()
faces=np.concatenate((np.column_stack((a,b,c)),np.column_stack((b,d,c))))
terrain=Terrain(vertices,faces,'synthetic test DEM','synthetic datum',(),(n,n))
rgba=np.column_stack(((xx.ravel()%255).astype('uint8'),(yy.ravel()%255).astype('uint8'),np.full(n*n,130,dtype='uint8'),np.full(n*n,255,dtype='uint8')))
start=time.perf_counter();actors=build_terrain_actors(terrain,rgba);built=time.perf_counter()
app=QApplication([]);payload={'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],'tracks':[{'name':'synthetic','modality':'Seismics','points':[[0,0,0],[1,1,0]],'segments':[[0,2]],'active':True,'color':'#ffffff'}]}
w=create_window(payload);w.resize(1280,800);w.show();w._vtk_widget.Initialize();app.processEvents();w._install_terrain(terrain,actors,True)
item,visual,_=next(row for row in w._scene_layers if row[0].parent().text(0)=='Terrain')
assert visual.GetVisibility() and actors.textured.GetVisibility() and actors.textured_faces==len(faces)
r=w._vtk_renderer;rw=w._vtk_widget.GetRenderWindow();r.ResetCamera();r.ResetCameraClippingRange();rw.Render();app.processEvents()
for _ in range(10):r.GetActiveCamera().Azimuth(.4);rw.Render()
v=[]
for _ in range(80):
 st=time.perf_counter();r.GetActiveCamera().Azimuth(.4);rw.Render();app.processEvents();v.append((time.perf_counter()-st)*1000)
v.sort();print(json.dumps({'type':'synthetic textured DEM alone','points':len(vertices),'faces':len(faces),'framebuffer':list(rw.GetSize()),'actor_build_ms':round((built-start)*1000,1),'frames':len(v),'median_ms':round(statistics.median(v),2),'p95_ms':round(v[75],2),'max_ms':round(v[-1],2),'scope':'source-build Render and Qt events; no mouse, compositor or assured GPU completion'}))
w.close();app.processEvents()
