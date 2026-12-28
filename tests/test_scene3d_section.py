import numpy as np
import pytest

pytest.importorskip('vtkmodules')
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.section import sample_section


def patches():
    xy=np.array([[0,0],[1,0],[0,1],[1,1],[2,0],[3,0],[2,1],[3,1]],dtype=float)
    v=np.c_[xy,xy[:,0]+2*xy[:,1]]
    f=np.array([[0,1,2],[1,3,2],[4,5,6],[5,7,6]],dtype=np.int64)
    return v,f


def test_section_interpolates_existing_faces_without_filling_gap():
    v,f=patches();vc=v.copy();fc=f.copy()
    result=sample_section(v,f,(-.5,.5),(3.5,.5),samples=17)
    np.testing.assert_allclose(result.distance_m,np.linspace(0,4,17))
    valid=result.quality==1
    np.testing.assert_allclose(result.z_m[valid],result.xy[valid,0]+1.,atol=1e-12)
    assert np.isnan(result.z_m[(result.xy[:,0]>1)&(result.xy[:,0]<2)]).all()
    assert result.quality[0]==result.quality[-1]==0
    assert not result.z_m.flags.writeable
    np.testing.assert_array_equal(v,vc);np.testing.assert_array_equal(f,fc)


def test_conflicting_overlapping_faces_are_ambiguous():
    v,f=patches();duplicate=v[:3].copy();duplicate[:,2]+=10
    result=sample_section(np.vstack((v,duplicate)),np.vstack((f,[8,9,10])),(.1,.1),(.95,.15),samples=5)
    assert np.all(result.quality[:3]==2) and np.isnan(result.z_m[:3]).all()
    assert result.quality[-1]==1


def test_unsampled_gap_does_not_connect_two_valid_endpoints():
    v,f=patches()
    result=sample_section(v,f,(.5,.5),(2.5,.5),samples=2)
    assert np.all(result.quality==1) and not result.connected[0]


def test_unsampled_conflicting_overlap_does_not_connect_endpoints():
    v,f=patches();xy=np.array([[.3,.25],[.7,.25],[.5,.75]])
    extra=np.c_[xy,xy[:,0]+2*xy[:,1]+10]
    result=sample_section(np.vstack((v,extra)),np.vstack((f,[8,9,10])),(.1,.5),(.9,.5),samples=2)
    assert np.all(result.quality==1) and not result.connected[0]


def test_section_csv_preserves_quality_gaps_and_existing_file_on_cancel(tmp_path):
    import csv,json
    from echodzpro.scene3d.section_export import export_section
    v,f=patches();result=sample_section(v,f,(.5,.5),(2.5,.5),samples=3)
    path=tmp_path/'section.csv'
    export_section(result,path,horizontal_reference='local XY',vertical_reference='relative plane',provenance='test')
    lines=path.read_text(encoding='utf-8').splitlines();meta=json.loads(lines[0][2:]);rows=list(csv.DictReader(lines[1:]))
    assert meta['vertical_reference']=='relative plane' and rows[1]['vertical_m']=='' and rows[0]['continuous_to_next']=='0'
    previous=path.read_bytes()
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        export_section(result,path,horizontal_reference='local XY',vertical_reference='relative plane',provenance='test',check=cancel)
    assert path.read_bytes()==previous
    calls=[]
    def cancel_during_write():
        calls.append(1)
        if len(calls)==2:raise RuntimeError('cancelled during write')
    with pytest.raises(RuntimeError,match='cancelled during write'):
        export_section(result,path,horizontal_reference='local XY',vertical_reference='relative plane',provenance='test',check=cancel_during_write)
    assert path.read_bytes()==previous and list(tmp_path.iterdir())==[path]
    with pytest.raises(FileExistsError):
        export_section(result,path,horizontal_reference='local XY',vertical_reference='relative plane',provenance='test')
    assert path.read_bytes()==previous and list(tmp_path.iterdir())==[path]


@pytest.mark.skipif(__import__('os').name!='nt',reason='Windows non-replacing rename semantics')
def test_section_csv_works_without_hardlinks_and_never_replaces(tmp_path,monkeypatch):
    import echodzpro.scene3d.section_export as module
    v,f=patches();result=sample_section(v,f,(.25,.25),(.75,.25),samples=3)
    def unavailable(*args):raise OSError('hard links unavailable')
    monkeypatch.setattr(module.os,'link',unavailable)
    path=tmp_path/'section.csv'
    module.export_section(result,path,horizontal_reference='local',vertical_reference='relative',provenance='test')
    original=path.read_bytes()
    with pytest.raises(FileExistsError):
        module.export_section(result,path,horizontal_reference='local',vertical_reference='relative',provenance='test')
    assert path.read_bytes()==original and list(tmp_path.iterdir())==[path]


def test_invalid_data_budgets_and_cancellation():
    v,f=patches()
    with pytest.raises(SceneError,match='distinct'):sample_section(v,f,(0,0),(0,0))
    with pytest.raises(SceneError,match='budget'):sample_section(v,f,(0,0),(1,0),samples=10001)
    bad=f.copy();bad[0,0]=999
    with pytest.raises(SceneError,match='valid vertices'):sample_section(v,bad,(0,0),(1,0))
    with pytest.raises(SceneError,match='intersection-work'):sample_section(v,f,(0,0),(1,0),max_candidates=1)
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):sample_section(v,f,(0,0),(1,0),check=cancel)


def test_snapshot_undoes_display_exaggeration_but_keeps_declared_placement():
    from types import SimpleNamespace
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.section_snapshot import surface_mesh
    v,f=patches();actor=build_terrain_actors(SimpleNamespace(vertices=v,faces=f)).neutral
    actor.SetScale(1,1,2);actor.SetPosition(0,0,20)
    out,faces=surface_mesh(actor,2.)
    np.testing.assert_allclose(out[:,:2],v[:,:2]);np.testing.assert_allclose(out[:,2],v[:,2]+10)
    np.testing.assert_array_equal(faces,f)
    result=sample_section(out,faces,(.25,.25),(.75,.25),samples=3)
    np.testing.assert_allclose(result.z_m,result.xy[:,0]+.5+10)
    actor.SetScale(1,1,3)
    with pytest.raises(SceneError,match='transform'):surface_mesh(actor,2.)


def test_plot_breaks_at_a_gap_between_samples():
    from echodzpro.scene3d.section_dialog import plot_values
    v,f=patches();result=sample_section(v,f,(.5,.5),(2.5,.5),samples=2)
    x,y=plot_values(result)
    assert len(x)==3 and np.isnan(x[1]) and np.isnan(y[1])


def test_section_reference_requires_origin_and_comparison_requires_datum():
    from types import SimpleNamespace
    from echodzpro.scene3d.section_compare import horizontal_reference,validate_comparison
    local={'local_crs':'Unassigned local XY (m)','origin_lon':None,'local_origin_xy':[500000.,6000000.]}
    assert '500000, 6000000' in horizontal_reference(local)
    with pytest.raises(SceneError,match='origin'):horizontal_reference({})
    terrain={'kind':'terrain','vertical_reference':'EGM2008 geoid (metres)'}
    surface={'kind':'surface','vertical_reference':'Relative zero-time plane','terrain_placement_applied':True}
    with pytest.raises(SceneError,match='placement'):validate_comparison([terrain,surface],None)
    bad=SimpleNamespace(reference='WGS84 ellipsoid',provenance='test')
    with pytest.raises(SceneError,match='references differ'):validate_comparison([terrain,surface],bad)
    with pytest.raises(SceneError,match='references differ'):
        validate_comparison([terrain,surface],SimpleNamespace(reference='EGM',provenance='test'))
    with pytest.raises(SceneError,match='placement'):
        validate_comparison([terrain,surface],SimpleNamespace(reference='unknown',provenance='test'))
    good=SimpleNamespace(reference='EGM2008',provenance='user survey')
    validate_comparison([terrain,surface],good)
    with pytest.raises(SceneError,match='not been placed'):
        validate_comparison([terrain,{**surface,'terrain_placement_applied':False}],good)
    other={'kind':'surface','vertical_reference':'Different reference'}
    with pytest.raises(SceneError,match='references differ'):validate_comparison([surface,other],None)
    with pytest.raises(SceneError,match='same vertical zero'):validate_comparison([surface,surface],None)
    validate_comparison([surface,surface],None,relative_confirmed=True)


def test_section_preview_exports_csv_from_button(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QFileDialog,QMessageBox,QPushButton
    from echodzpro.scene3d.section_dialog import SectionDialog
    v,f=patches();result=sample_section(v,f,(.5,.5),(2.5,.5),samples=3)
    dialog=SectionDialog(result,horizontal_reference='local XY',vertical_reference='relative',provenance='test')
    qtbot.addWidget(dialog);dialog.show();path=tmp_path/'section.csv';notices=[]
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(path),'CSV (*.csv)'))
    monkeypatch.setattr(QMessageBox,'information',lambda parent,title,text:notices.append(text))
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:notices.append('ERROR '+text))
    dialog.findChild(QPushButton,'exportSectionCSV').click()
    assert path.is_file() and notices and not notices[0].startswith('ERROR')
    dialog.close()


def test_comparison_exports_independent_holes_and_metadata(tmp_path):
    import csv,json
    from echodzpro.scene3d.section_export import export_comparison
    v,f=patches();first=sample_section(v,f,(.5,.5),(2.5,.5),samples=5)
    lower=v.copy();lower[:,2]-=5
    second=sample_section(lower,f[:2],(.5,.5),(2.5,.5),samples=5)
    curves=[{'name':'Terrain','vertical_reference':'EGM2008','provenance':'DEM','section':first},
            {'name':'Bottom','vertical_reference':'User declared EGM2008','provenance':'interpretation','section':second}]
    path=tmp_path/'compare.csv';export_comparison(curves,path,horizontal_reference='local XY')
    lines=path.read_text(encoding='utf-8').splitlines();meta=json.loads(lines[0][2:]);rows=list(csv.DictReader(lines[1:]))
    assert [x['name'] for x in meta['surfaces']]==['Terrain','Bottom']
    assert rows[-1]['surface_1_vertical_m']!='' and rows[-1]['surface_2_vertical_m']==''
    assert rows[-1]['surface_2_quality']=='0' and rows[0]['surface_1_vertical_m']!=rows[0]['surface_2_vertical_m']
    with pytest.raises(FileExistsError):export_comparison(curves,path,horizontal_reference='local XY')
    wrong=sample_section(v,f,(0,.5),(2.5,.5),samples=5)
    with pytest.raises(SceneError,match='same sampling line'):
        export_comparison([curves[0],{**curves[1],'section':wrong}],tmp_path/'other.csv',horizontal_reference='local XY')


def test_comparison_preview_exports_both_curves(qtbot,tmp_path,monkeypatch):
    import json
    from PySide6.QtWidgets import QFileDialog,QMessageBox,QPushButton
    from echodzpro.scene3d.section_dialog import SectionDialog
    v,f=patches();a=sample_section(v,f,(.5,.5),(2.5,.5),samples=5)
    b=sample_section(v,f[:2],(.5,.5),(2.5,.5),samples=5)
    comparison={'name':'Bottom','vertical_reference':'relative','provenance':'manual','section':b}
    dialog=SectionDialog(a,horizontal_reference='local XY',vertical_reference='relative',provenance='terrain',
                         primary_name='Terrain',comparisons=[comparison])
    qtbot.addWidget(dialog);dialog.show();path=tmp_path/'comparison.csv';notices=[]
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(path),'CSV (*.csv)'))
    monkeypatch.setattr(QMessageBox,'information',lambda parent,title,text:notices.append(text))
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:notices.append('ERROR '+text))
    dialog.findChild(QPushButton,'exportSectionCSV').click()
    assert notices and not notices[0].startswith('ERROR')
    metadata=json.loads(path.read_text(encoding='utf-8').splitlines()[0][2:])
    assert [curve['name'] for curve in metadata['surfaces']]==['Terrain','Bottom']
    dialog.close()


@pytest.mark.skipif(not __import__('os').getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not requested')
def test_section_clicks_on_terrain_and_previews_without_bridging_gap(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    v,f=patches();terrain=Terrain(v.copy(),f.copy(),'synthetic DEM','EGM2008',(),(2,4))
    payload=scene_payload();payload.update(local_crs='Unassigned local XY (m)',origin_lon=None,origin_lat=None,local_origin_xy=[0,0])
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    terrain_row=next(item for item,_,_ in window._scene_layers if item.parent().text(0)=='Terrain')
    terrain_row.setSelected(True)
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:warnings.append(text))
    renderer=window._vtk_renderer;camera=renderer.GetActiveCamera()
    camera.SetParallelProjection(True);camera.SetPosition(1.5,.5,20);camera.SetFocalPoint(1.5,.5,0)
    camera.SetViewUp(0,1,0);camera.SetParallelScale(2.5);renderer.ResetCameraClippingRange()
    window._vtk_widget.GetRenderWindow().Render();window._section_button.click()
    assert window._section_button.isChecked()
    for x in (.25,2.75):
        renderer.SetWorldPoint(x,.5,x+1,1);renderer.WorldToDisplay();px,py,_=renderer.GetDisplayPoint()
        window._vtk_interactor.SetEventPosition(round(px),round(py));window._section_tool._click(None,None)
    qtbot.waitUntil(lambda:window._terrain_job is None and bool(window._section_dialogs),timeout=15000)
    assert not warnings and not window._section_button.isChecked()
    dialog=window._section_dialogs[0];result=dialog.section
    assert dialog.vertical_reference=='EGM2008' and np.any(result.quality==0) and np.any(~result.connected)
    good=result.quality==1;np.testing.assert_allclose(result.z_m[good],result.xy[good,0]+2*result.xy[good,1],atol=1e-7)
    np.testing.assert_array_equal(v,terrain.vertices)
    dialog.close();window.close()


@pytest.mark.skipif(not __import__('os').getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not requested')
def test_section_selection_requires_surface_and_cancels_on_scale_change(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox,QDoubleSpinBox
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    v,f=patches();terrain=Terrain(v.copy(),f.copy(),'synthetic DEM','EGM2008',(),(2,4))
    payload=scene_payload();payload.update(local_crs='Unassigned local XY (m)',origin_lon=None,origin_lat=None,local_origin_xy=[0,0])
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    messages=[];monkeypatch.setattr(QMessageBox,'information',lambda parent,title,text:messages.append(text))
    window._section_button.click()
    assert not window._section_button.isChecked() and 'Select one or two visible' in messages[-1]
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    row=next(item for item,_,_ in window._scene_layers if item.parent().text(0)=='Terrain');row.setSelected(True)
    window._section_button.click();assert window._section_button.isChecked()
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(2.)
    assert not window._section_button.isChecked() and not window._section_tool.enabled
    window.close()


@pytest.mark.skipif(not __import__('os').getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not requested')
def test_two_surface_section_uses_common_declared_reference(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    v,f=patches();terrain=Terrain(v.copy(),f.copy(),'synthetic DEM','EGM2008',(),(2,4))
    payload=scene_payload();payload.update(local_crs='Unassigned local XY (m)',origin_lon=None,origin_lat=None,local_origin_xy=[500000,6000000])
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    lower=v.copy();lower[:,2]-=5
    actor=build_terrain_actors(Terrain(lower,f,'bottom','relative plane',(),(2,4))).neutral
    window._vtk_renderer.AddActor(actor)
    row=window._scene_add_layer('Horizons','Bottom',actor,{'kind':'interpolated_surface',
        'vertical_reference':'relative plane','provenance':'synthetic interpretation'})
    placement=place_navigation(np.zeros((1,3)),elevation_m=0,navigation_datum='EGM2008',
                               terrain_datum='EGM2008',provenance='user reference')
    window._apply_vertical_placement(placement)
    ground=next(item for item,_,_ in window._scene_layers if item.parent().text(0)=='Terrain')
    ground.setSelected(True);row.setSelected(True)
    errors=[];monkeypatch.setattr(QMessageBox,'information',lambda parent,title,text:errors.append(text))
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:errors.append(text))
    renderer=window._vtk_renderer;camera=renderer.GetActiveCamera()
    camera.SetParallelProjection(True);camera.SetPosition(1.5,.5,20);camera.SetFocalPoint(1.5,.5,0)
    camera.SetViewUp(0,1,0);camera.SetParallelScale(2.5);renderer.ResetCameraClippingRange()
    window._vtk_widget.GetRenderWindow().Render()
    window._section_button.click();assert window._section_button.isChecked()
    for x in (.25,2.75):
        renderer.SetWorldPoint(x,.5,x+1,1);renderer.WorldToDisplay();px,py,_=renderer.GetDisplayPoint()
        window._vtk_interactor.SetEventPosition(round(px),round(py));window._section_tool._click(None,None)
    qtbot.waitUntil(lambda:window._terrain_job is None and bool(window._section_dialogs),timeout=15000)
    assert not errors
    dialog=window._section_dialogs[0]
    assert len(dialog.curves)==2 and '500000, 6000000' in dialog.horizontal_reference
    a,b=(curve['section'] for curve in dialog.curves);both=(a.quality==1)&(b.quality==1)
    assert np.any(both) and np.any(~a.connected) and np.any(~b.connected)
    np.testing.assert_allclose(np.abs(a.z_m[both]-b.z_m[both]),5,atol=1e-8)
    assert any('User-declared EGM2008' in curve['vertical_reference'] for curve in dialog.curves)
    dialog.close();window.close()
