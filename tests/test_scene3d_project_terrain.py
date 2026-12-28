import os
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest
pytestmark=pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
from echodzpro.scene3d.project_terrain import capture,write,read,restore
from echodzpro.scene3d.terrain import Terrain
from echodzpro.scene3d.terrain_render import build_terrain_actors

class Row:
 def parent(self):return self
 def text(self,_):return 'Terrain'
 def setCheckState(self,*args):self.checked=args[1]
class Visual:
 def __init__(self,parts):self.parts=parts
 def GetVisibility(self):return True
class Opacity:
 def value(self):return 73
 def setValue(self,v):self.set=v

def sample():
 v=np.array([[0.,0.,10.],[1.,0.,11.],[0.,1.,12.],[1.,1.,13.]],dtype='f8')
 f=np.array([[0,1,2],[1,3,2]],dtype='i8')
 terrain=Terrain(v,f,'Copernicus DEM GLO-30','EGM2008 geoid (metres)',('Surface model',),(2,2))
 colors=np.array([[1,2,3,255],[4,5,6,255],[7,8,9,255],[10,11,12,0]],dtype='u1')
 actors=build_terrain_actors(terrain,colors)
 row=Row();visual=Visual((actors.textured,actors.neutral));opacity=Opacity()
 return SimpleNamespace(_terrain_data=terrain,_scene_layers=[(row,visual,opacity)],_terrain_style='satellite',_terrain_satellite=True,_visual_overlay_height=None)


def test_resource_roundtrip_preserves_mesh_colors_and_rejects_corruption(tmp_path):
 before=sample();snapshot=capture(before);path=tmp_path/'terrain.npz';descriptor=write(snapshot,path)
 restored=read(descriptor)
 assert restored.metadata==snapshot.metadata
 for k in snapshot.arrays:np.testing.assert_array_equal(restored.arrays[k],snapshot.arrays[k])
 output=[]
 def install(t,a,textured,**kw):output.append((t,a,textured,kw))
 row=Row();opacity=Opacity();window=SimpleNamespace(_install_terrain=install,_scene_layers=[(row,Visual(()),opacity)])
 restore(window,restored)
 assert output[0][2] and output[0][3]['satellite'] and output[0][3]['style']=='satellite'
 assert opacity.set==73 and output[0][0].vertical_reference=='EGM2008 geoid (metres)'
 with path.open('ab') as f:f.write(b'x')
 with pytest.raises(ValueError,match='changed'):read(descriptor)

def test_terrain_companion_project_roundtrip_and_missing(tmp_path):
 from echodzpro.projects import Project,save_project,ProjectError
 from echodzpro.readers.rsd_project import reopen_rsd
 from test_merge_026 import file
 from test_scene3d_project_state import scene
 entry=file(tmp_path,'line.txt',1,30);before=entry.path.read_bytes()
 stage=tmp_path/('.echo-scene-'+'a'*32+'-private');stage.mkdir()
 descriptor=write(capture(sample()),stage/'terrain.npz')
 project=Project([entry]);state=scene();state['terrain']=descriptor;state['unsupported']=[]
 project._scene3d_state=state;project._scene3d_staging_root=stage
 path=save_project(project,tmp_path/'project.echo')
 stored=project._scene3d_state['terrain'];assert not Path(stored['path']).is_absolute()
 resource=tmp_path/stored['path'];assert resource.is_file()
 (stage/'terrain.npz').unlink();stage.rmdir()
 reopened=reopen_rsd(path,mixed=True).project
 assert reopened._scene3d_state['terrain']==stored
 loaded=dict(stored,path=str(resource));snap=read(loaded)
 np.testing.assert_array_equal(snap.arrays['vertices'],capture(sample()).arrays['vertices'])
 assert entry.path.read_bytes()==before
 resource.unlink()
 with pytest.raises(ProjectError,match='missing or changed'):reopen_rsd(path,mixed=True)


def test_resource_save_rejects_untrusted_staging_and_preserves_project(tmp_path):
 from echodzpro.projects import Project,save_project
 from test_merge_026 import file
 from test_scene3d_project_state import scene
 entry=file(tmp_path,'line.txt',1,30);directory=tmp_path/'wrong';directory.mkdir()
 descriptor=write(capture(sample()),directory/'terrain.npz')
 project=Project([entry]);state=scene();state['terrain']=descriptor;state['unsupported']=[]
 project._scene3d_state=state;project._scene3d_staging_root=directory
 dest=tmp_path/'project.echo';dest.write_bytes(b'old project')
 with pytest.raises(ValueError,match='staging'):save_project(project,dest)
 assert dest.read_bytes()==b'old project'

def test_vtk_scene_with_terrain_overlay_profiles_and_colors_reopens(tmp_path,qtbot):
 from echodzpro.scene3d.worker import create_window
 from echodzpro.scene3d.project_scene import capture_scene,restore_scene
 from test_scene3d_curtain_integration import scene_payload
 payload=scene_payload();source=sample();terrain=source._terrain_data
 from echodzpro.scene3d.terrain_render import build_terrain_actors
 colors=np.array([[1,2,3,255],[4,5,6,255],[7,8,9,255],[10,11,12,0]],dtype='u1')
 a=create_window(payload);qtbot.addWidget(a);a.show();a._vtk_widget.Initialize()
 a._install_terrain(terrain,build_terrain_actors(terrain,colors),True,satellite=True,style='satellite',visual_overlay=True)
 original_profile=next((r,v,o) for r,v,o in a._scene_layers if a._scene_layer_metadata[id(r)].get('kind')=='curtain')
 assert original_profile[1].GetVisibility() and a._visual_overlay_height is not None
 stage=tmp_path/'capture';stage.mkdir();state=capture_scene(a,payload,resource_root=stage)
 assert 'terrain' in state and not any('DEM' in x for x in state['unsupported'])
 b=create_window(payload);qtbot.addWidget(b);b.show();b._vtk_widget.Initialize()
 warnings=restore_scene(b,payload,state)
 assert not warnings
 assert b._terrain_data.source==terrain.source and b._terrain_data.vertical_reference==terrain.vertical_reference
 np.testing.assert_array_equal(b._terrain_data.vertices,terrain.vertices)
 np.testing.assert_array_equal(b._terrain_data.faces,terrain.faces)
 assert b._terrain_style=='satellite' and b._terrain_satellite and b._visual_overlay_height==a._visual_overlay_height
 from vtkmodules.util.numpy_support import vtk_to_numpy
 visual=next(v for r,v,o in b._scene_layers if r.parent().text(0)=='Terrain')
 assert any(part.GetMapper().GetScalarVisibility() for part in visual.parts)
 rgba=next(vtk_to_numpy(part.GetMapper().GetInput().GetPointData().GetScalars()) for part in visual.parts if part.GetMapper().GetScalarVisibility())
 np.testing.assert_array_equal(rgba,colors)
 cropped=next((r,v,o) for r,v,o in b._scene_layers if b._scene_layer_metadata[id(r)].get('kind')=='curtain')
 assert cropped[1].GetVisibility() and b._capture_camera()==state['camera']
 a._force_close=True;a.close();b._force_close=True;b.close()
