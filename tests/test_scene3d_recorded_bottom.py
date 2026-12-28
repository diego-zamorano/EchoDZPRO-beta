import hashlib
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from echodzpro.domain.profile import Modality,PingDepth
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.recorded_bottom import recorded_bottom_line,place_recorded_bottom_line


def example():
    source=object();n=7
    ping=PingDepth(np.zeros(n),np.full(n,10.),np.full(n,3),np.array([1.,2.,np.nan,4.,5.,11.,6.]))
    mask=np.ones((3,n),dtype=bool);mask[1,4]=False
    profile=SimpleNamespace(modality=Modality.TRADITIONAL,source=source,shape=(3,n),ping_depth=ping,
        coordinates=SimpleNamespace(horizontal_valid=np.ones(n,dtype=bool)),valid_mask=mask)
    pos=np.array([0,1,3,4,6]);track=SimpleNamespace(source=source,positions=pos,
        points=np.c_[pos.astype(float),np.zeros((len(pos),2))],segments=((0,len(pos)),))
    return profile,track


def test_confirmed_relative_bottom_preserves_decimated_gaps_and_sources():
    profile,track=example();original=profile.ping_depth.bottom.copy();mask=profile.valid_mask.copy()
    line=recorded_bottom_line(profile,track,interpretation='depth_below_transducer')
    assert line.segments==((0,2),(2,3),(4,5))
    np.testing.assert_allclose(line.vertices[[0,1,2,4],2],[-1,-2,-4,-6])
    assert np.isnan(line.vertices[3]).all() and not line.vertices.flags.writeable
    assert 'not an elevation' in line.vertical_reference and 'no draft' in line.provenance
    np.testing.assert_array_equal(profile.ping_depth.bottom,original)
    np.testing.assert_array_equal(profile.valid_mask,mask)


def test_recorded_bottom_requires_explicit_interpretation_and_valid_source():
    profile,track=example()
    with pytest.raises(SceneError,match='Confirm'):recorded_bottom_line(profile,track,interpretation=None)
    track.source=object()
    with pytest.raises(SceneError,match='matching'):recorded_bottom_line(profile,track,interpretation='depth_below_transducer')
    def cancel():raise RuntimeError('cancelled')
    profile,track=example()
    with pytest.raises(RuntimeError,match='cancelled'):
        recorded_bottom_line(profile,track,interpretation='depth_below_transducer',check=cancel)


def test_recorded_bottom_placement_requires_documented_matching_reference_and_keeps_gaps():
    profile,track=example()
    relative=recorded_bottom_line(profile,track,interpretation='depth_below_transducer')
    original=relative.vertices.copy()
    args=dict(transducer_elevation_m=100,transducer_datum='EGM2008',terrain_datum='EGM2008',provenance='survey')
    with pytest.raises(SceneError,match='datums differ'):
        place_recorded_bottom_line(relative,**{**args,'terrain_datum':'ellipsoid'})
    with pytest.raises(SceneError,match='Document'):
        place_recorded_bottom_line(relative,**{**args,'provenance':''})
    placed=place_recorded_bottom_line(relative,**args)
    np.testing.assert_allclose(placed.vertices[[0,1,2,4],2],[99,98,96,94])
    np.testing.assert_array_equal(placed.vertices[:,:2],original[:,:2])
    np.testing.assert_array_equal(relative.vertices,original)
    assert np.isnan(placed.vertices[3]).all() and placed.segments==relative.segments
    assert not placed.vertices.flags.writeable and not placed.positions.flags.writeable
    assert 'EGM2008' in placed.vertical_reference and 'survey' in placed.provenance
    with pytest.raises(RuntimeError,match='cancelled'):
        place_recorded_bottom_line(relative,**args,check=lambda:(_ for _ in ()).throw(RuntimeError('cancelled')))


def test_recorded_bottom_placement_dialog_does_not_assume_height_or_datum(qtbot):
    from PySide6.QtWidgets import QDialog
    from echodzpro.scene3d.recorded_bottom_placement_ui import RecordedBottomPlacementDialog
    profile,track=example()
    line=recorded_bottom_line(profile,track,interpretation='depth_below_transducer')
    dialog=RecordedBottomPlacementDialog(line,'survey.RSD',terrain_datum='EGM2008');qtbot.addWidget(dialog)
    assert not dialog.elevation.text() and not dialog.transducer_datum.text() and dialog.terrain_datum.isReadOnly()
    dialog.accept();assert dialog.result()!=QDialog.DialogCode.Accepted and dialog.placed is None
    dialog.elevation.setText('100');dialog.transducer_datum.setText('WGS84 ellipsoid');dialog.source.setText('test survey')
    dialog.accept();assert dialog.result()!=QDialog.DialogCode.Accepted and 'datums differ' in dialog.error.text()
    dialog.transducer_datum.setText('EGM2008');dialog.accept()
    assert dialog.result()==QDialog.DialogCode.Accepted and dialog.placed.vertices[0,2]==99
    assert line.vertices[0,2]==-1 and 'test survey' in dialog.placed.provenance


def test_source_dialog_requires_confirmation_and_one_channel_per_recording(qtbot):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog
    from echodzpro.scene3d.recorded_bottom_ui import RecordedBottomDialog
    def entry(id,modality,digest):
        profile=SimpleNamespace(modality=modality,source=SimpleNamespace(sha256=digest),
                                ping_depth=SimpleNamespace(bottom=np.array([1.,2.])))
        return SimpleNamespace(id=id,path=Path(id+'.RSD'),profile=profile)
    dialog=RecordedBottomDialog([entry('a',Modality.CLEARVU,'one'),entry('b',Modality.TRADITIONAL,'one'),
                                 entry('c',Modality.TRADITIONAL,'two')]);qtbot.addWidget(dialog)
    dialog.accept();assert dialog.result()!=QDialog.DialogCode.Accepted
    dialog.confirm.setChecked(True)
    assert sum(dialog.list.item(i).checkState()==Qt.CheckState.Checked for i in range(dialog.list.count()))==2
    for i in range(dialog.list.count()):dialog.list.item(i).setCheckState(Qt.CheckState.Checked)
    dialog.accept();assert dialog.result()!=QDialog.DialogCode.Accepted and 'one channel' in dialog.error.text()
    for i in range(dialog.list.count()):
        if dialog.list.item(i).data(Qt.ItemDataRole.UserRole)=='a':dialog.list.item(i).setCheckState(Qt.CheckState.Unchecked)
    dialog.accept();assert dialog.result()==QDialog.DialogCode.Accepted and set(dialog.selection)=={'b','c'}


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not configured')
def test_incremental_recorded_bottom_keeps_scene_camera_and_measurement(qtbot):
    from echodzpro.scene3d.worker import create_window,validate_payload
    ref='User-confirmed depth below transducer; relative, not an elevation or vertical datum'
    provenance='Instrument-recorded bottom; depth convention confirmed by user; no draft, water level or datum correction'
    def track(name,y):
        return {'name':name,'entry_id':name,'modality':'Traditional','points':[[0,y,0],[1,y,0]],
                'positions':[0,1],'segments':[[0,2]],'active':name=='A','color':'#ffffff'}
    def bottom(name,y):
        return {'entry_id':name,'profile_name':name,'name':'Recorded bottom','color':'#00ffff',
                'vertices':[[0,y,-2],[1,y,-3]],'positions':[0,1],'segments':[[0,2]],
                'vertical_reference':ref,'provenance':provenance}
    payload={'version':1,'local_crs':'Unassigned local XY (m)','origin_lon':None,'origin_lat':None,'local_origin_xy':[0,0],
             'tracks':[track('A',0),track('B',1)]}
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    before=[(row,actor,actor.GetVisibility()) for row,actor,_ in window._scene_layers]
    camera=window._vtk_renderer.GetActiveCamera();position=camera.GetPosition()
    sentinel=object();window._measurement_tool.first=sentinel
    bad=bottom('B',1);bad['vertices']=[[0,1,float('nan')],[1,1,-3]]
    with pytest.raises(SceneError):window._append_recorded_bottom([bottom('A',0),bad])
    assert len(window._scene_layers)==len(before) and window._measurement_tool.first is sentinel
    assert window._append_recorded_bottom([bottom('A',0),bottom('B',1)])==2
    rows=[r for r in window._scene_layers if r[0].parent().text(0)=='Recorded bottom (relative)']
    assert len(rows)==2 and not any(actor.GetVisibility() for _,actor,_ in rows)
    assert all(actor.GetVisibility()==visible for _,actor,visible in before)
    assert camera.GetPosition()==position and window._measurement_tool.first is sentinel
    assert window._append_recorded_bottom([bottom('A',0)])==0
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not configured')
def test_recorded_bottom_surface_is_relative_and_isolated(qtbot,monkeypatch,tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog,QMessageBox,QPushButton
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.surface_ui import SurfaceOptions
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    import echodzpro.scene3d.surface_ui as ui
    ref='User-confirmed depth below transducer; relative, not an elevation or vertical datum'
    provenance='Instrument-recorded bottom; depth convention confirmed by user; no draft, water level or datum correction'
    def track(name,y):
        return {'name':name,'entry_id':name,'modality':'Traditional','points':[[0,y,0],[1,y,0]],
                'positions':[0,1],'segments':[[0,2]],'active':name=='A','color':'#ffffff'}
    def bottom(name,y):
        return {'entry_id':name,'profile_name':name,'name':'Recorded bottom','color':'#00ffff',
                'vertices':[[0,y,-2],[1,y,-3]],'positions':[0,1],'segments':[[0,2]],
                'vertical_reference':ref,'provenance':provenance}
    payload={'version':1,'local_crs':'Unassigned local XY (m)','origin_lon':None,'origin_lat':None,'local_origin_xy':[0,0],
             'tracks':[track('A',0),track('B',1)],'recorded_bottom':[bottom('A',0),bottom('B',1)]}
    class FakeDialog:
        def __init__(self,parent,selected):self.options=SurfaceOptions(2.,'same relative zero confirmed',(0,0))
        def exec(self):return QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui,'SurfaceDialog',FakeDialog)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    v=np.array([[0,0,100.],[1,0,100.],[0,1,100.],[1,1,100.]])
    f=np.array([[0,1,2],[1,3,2]],dtype=np.int64)
    terrain=Terrain(v,f,'synthetic DEM','EGM2008',(),(2,2))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    placement=place_navigation(np.zeros((1,3)),elevation_m=100,navigation_datum='EGM2008',
                               terrain_datum='EGM2008',provenance='test datum')
    window._apply_vertical_placement(placement)
    group=next(row.parent() for row,_,_ in window._scene_layers if row.parent().text(0)=='Recorded bottom (relative)')
    group.setCheckState(0,Qt.CheckState.Checked)
    for row,actor,_ in window._scene_layers:
        if row.parent().text(0)=='Recorded bottom (relative)':row.setSelected(True);assert actor.GetVisibility()
        if row.parent().text(0)=='Navigation':assert not actor.GetVisibility()
        if row.parent().text(0)=='Terrain':assert not actor.GetVisibility()
    window.findChild(QPushButton,'interpolateSurface3D').click()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=10000)
    row,actor,_=window._scene_layers[-1]
    assert row.parent().text(0)=='Recorded bottom (relative)' and actor.GetMapper().GetInput().GetNumberOfPolys()==2
    assert actor.GetPosition()==(0.,0.,0.)
    assert 'no draft' in row.toolTip(0) and 'same relative zero confirmed' in row.toolTip(0)
    row.setSelected(True);window._section_button.click();assert window._section_button.isChecked()
    window._complete_section((.25,.25),(.75,.75))
    qtbot.waitUntil(lambda:window._terrain_job is None and bool(window._section_dialogs),timeout=15000)
    dialog=window._section_dialogs[0];assert dialog.vertical_reference==ref
    dialog.close()
    # Identical descriptions on two independently built surfaces are not proof
    # that they share a physical zero. Require and preserve an explicit choice.
    second_actor=build_terrain_actors(Terrain(v- np.array([0.,0.,102.]),f,'second',ref,(),(2,2))).neutral
    window._vtk_renderer.AddActor(second_actor)
    second=window._scene_add_layer('Recorded bottom (relative)','Second surface',second_actor,
        {'kind':'interpolated_surface','vertical_reference':ref,'provenance':'independent synthetic surface'})
    for item,_,_ in window._scene_layers:item.setSelected(False)
    row.setSelected(True);second.setSelected(True)
    answers=[]
    def no(*args):answers.append(args[2]);return QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox,'question',no)
    window._section_button.click();assert not window._section_button.isChecked() and answers
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    window._section_button.click();assert window._section_button.isChecked()
    window._complete_section((.25,.25),(.75,.75))
    qtbot.waitUntil(lambda:window._terrain_job is None and bool(window._section_dialogs),timeout=15000)
    dialog=window._section_dialogs[0]
    assert len(dialog.curves)==2 and all('user confirmed a common vertical zero' in c['provenance'] for c in dialog.curves)
    import json
    from echodzpro.scene3d.section_export import export_comparison
    out=tmp_path/'relative_comparison.csv'
    export_comparison(dialog.curves,out,horizontal_reference=dialog.horizontal_reference)
    metadata=json.loads(out.read_text(encoding='utf-8').splitlines()[0][2:])
    assert all('user confirmed a common vertical zero' in s['provenance'] for s in metadata['surfaces'])
    dialog.close();window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not configured')
def test_placing_one_recorded_bottom_with_terrain_keeps_relative_source(qtbot,monkeypatch,tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDialog,QDoubleSpinBox,QMessageBox,QPushButton
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    import echodzpro.scene3d.recorded_bottom_placement_ui as ui
    ref='User-confirmed depth below transducer; relative, not an elevation or vertical datum'
    provenance='Instrument-recorded bottom; depth convention confirmed by user; no draft, water level or datum correction'
    track={'name':'RSD','entry_id':'a','modality':'Traditional','points':[[0,0,0],[1,1,0]],
           'positions':[0,1],'segments':[[0,2]],'active':True,'color':'#ffffff'}
    bottom={'entry_id':'a','profile_name':'RSD','name':'Recorded bottom','color':'#00ffff',
            'vertices':[[0,0,-2],[1,1,-3]],'positions':[0,1],'segments':[[0,2]],
            'vertical_reference':ref,'provenance':provenance}
    payload={'version':1,'local_crs':'Unassigned local XY (m)','origin_lon':None,'origin_lat':None,
             'local_origin_xy':[0,0],'tracks':[track],'recorded_bottom':[bottom]}
    class FakeDialog(ui.RecordedBottomPlacementDialog):
        def exec(self):
            self.elevation.setText('100');self.transducer_datum.setText('EGM2008');self.source.setText('synthetic test')
            self.accept();return self.result()
    monkeypatch.setattr(ui,'RecordedBottomPlacementDialog',FakeDialog)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    relative=next(r for r in window._scene_layers if r[0].parent().text(0)=='Recorded bottom (relative)')
    vertices=np.array([[0,0,100.],[1,0,100.],[0,1,100.]])
    faces=np.array([[0,1,2]],dtype=np.int64)
    terrain=Terrain(vertices,faces,'DEM','EGM2008',(),(1,1))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    relative[0].setSelected(True)
    window.findChild(QPushButton,'placeRecordedBottom3D').click()
    placed=next(r for r in window._scene_layers if r[0].parent().text(0)=='Placed RSD bottom')
    dem=next(r for r in window._scene_layers if r[0].parent().text(0)=='Terrain')
    assert placed[1].GetVisibility() and dem[1].GetVisibility() and not relative[1].GetVisibility()
    assert placed[1].GetMapper().GetInput().GetPoint(0)[2]==98
    assert relative[1].GetMapper().GetInput().GetPoint(0)[2]==-2
    from echodzpro.scene3d.water_level import water_level
    with pytest.raises(ValueError,match='conflict'):
        window._apply_water_level(water_level(101,'ellipsoid','synthetic gauge',terrain_datum='ellipsoid'))
    assert placed[1].GetVisibility() and dem[1].GetVisibility()
    window._apply_water_level(water_level(101,'EGM2008','synthetic gauge',terrain_datum='EGM2008'))
    water=next(r for r in window._scene_layers if r[0].parent().text(0)=='Water level')
    assert water[1].GetVisibility() and placed[1].GetVisibility() and dem[1].GetVisibility()
    assert not water[1].GetPickable()
    candidates=window._profile_selection_tool.actors()
    assert any(actor is placed[1] and entry_id=='a' and kind=='bottom_line' for actor,entry_id,kind in candidates)
    from echodzpro.scene3d.profile_selection import _line_hit
    from echodzpro.scene3d.navigation_selection import trace_for_hit
    from echodzpro.domain import NativeCoordinates
    hit=_line_hit(placed[1],0,0,(.9,.9,97.1))
    synthetic=SimpleNamespace(shape=(3,2),coordinates=NativeCoordinates([0.,1.],[0.,1.],x_unit='m',y_unit='m'))
    assert hit['kind']=='line' and hit['traces']==[0,1] and trace_for_hit(synthetic,None,payload,'a',hit)==1
    assert _line_hit(placed[1],0,1,(.9,.9,97.1)) is None
    renderer=window._vtk_renderer;camera=renderer.GetActiveCamera()
    camera.SetParallelProjection(True);camera.SetPosition(.5,.5,200);camera.SetFocalPoint(.5,.5,98)
    camera.SetViewUp(0,1,0);camera.SetParallelScale(2);renderer.ResetCameraClippingRange()
    window._vtk_widget.GetRenderWindow().Render()
    renderer.SetWorldPoint(.9,.9,97.1,1);renderer.WorldToDisplay();x,y,_=renderer.GetDisplayPoint()
    window._vtk_interactor.SetEventPosition(round(x),round(y))
    selected=[];window._profile_selection_callback=lambda *args:selected.append(args)
    selection=window._profile_selection_tool;selection.set_enabled(True);selection._press(None,None);selection._release(None,None)
    assert selected and selected[0][0]=='a' and selected[0][1]['kind']=='line'
    assert trace_for_hit(synthetic,None,payload,'a',selected[0][1])==1
    selection.set_enabled(False)
    assert 'synthetic test' in placed[0].toolTip(0)
    relative[0].setCheckState(0,Qt.CheckState.Checked)
    assert relative[1].GetVisibility() and not placed[1].GetVisibility() and not dem[1].GetVisibility() and not water[1].GetVisibility()
    placed[0].setCheckState(0,Qt.CheckState.Checked)
    assert placed[1].GetVisibility() and dem[1].GetVisibility() and not relative[1].GetVisibility()
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(2.)
    assert placed[1].GetScale()[2]==2 and placed[1].GetMapper().GetInput().GetPoint(0)[2]==98
    class Picker:
        def Pick(self,*args):return 1
        def GetActor(self):return self.actor
        def GetPickPosition(self):return self.point
    picker=Picker();tool=window._measurement_tool;tool.picker=picker;tool.set_enabled(True)
    picker.actor=dem[1].parts[0];picker.point=(0,0,200);tool._click(None,None)
    picker.actor=placed[1];picker.point=(0,0,196);tool._click(None,None)
    assert tool.last_measurement.vertical_m==pytest.approx(-2)
    assert 'DEM' in tool.last_measurement.provenance and 'synthetic test' in tool.last_measurement.provenance
    assert 'egm2008' in tool.last_measurement.vertical_reference
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(3.)
    assert tool.last_measurement.vertical_m==pytest.approx(-2) and tool.line.GetPoint2()[2]==pytest.approx(294)
    tool.set_enabled(False)
    messages=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:messages.append(text))
    path=tmp_path/'placed.vtp';window._start_layer_export(placed[0],str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    from vtkmodules.vtkIOXML import vtkXMLPolyDataReader
    import json
    assert not messages and path.exists()
    reader=vtkXMLPolyDataReader();reader.SetFileName(str(path));reader.Update();data=reader.GetOutput()
    assert data.GetPoint(0)[2]==98
    metadata=json.loads(data.GetFieldData().GetAbstractArray('EchoDZPRO_metadata_json').GetValue(0))
    assert 'EGM2008' in metadata['vertical_reference'] and 'synthetic test' in metadata['provenance']
    from echodzpro.scene3d.vertical import place_navigation
    placement=place_navigation(np.zeros((1,3)),elevation_m=103,navigation_datum='EGM2008',
                               terrain_datum='EGM2008',provenance='separate navigation reference')
    window._apply_vertical_placement(placement)
    assert not placed[1].GetVisibility()
    terrain2=Terrain(vertices+np.array([0,0,1]),faces,'new DEM','EGM2008',(),(1,1))
    window._install_terrain(terrain2,build_terrain_actors(terrain2),False)
    assert not any(r[0].parent().text(0)=='Placed RSD bottom' for r in window._scene_layers)
    window._apply_water_level(water_level(101,'EGM2008','new synthetic gauge',terrain_datum='EGM2008'))
    for item,_,_ in window._scene_layers:item.setSelected(False)
    relative[0].setSelected(True);window.findChild(QPushButton,'placeRecordedBottom3D').click()
    water=next(r for r in window._scene_layers if r[0].parent().text(0)=='Water level')
    placed=next(r for r in window._scene_layers if r[0].parent().text(0)=='Placed RSD bottom')
    terrain_row=next(r for r in window._scene_layers if r[0].parent().text(0)=='Terrain')
    assert water[1].GetVisibility() and placed[1].GetVisibility() and terrain_row[1].GetVisibility()
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not configured')
def test_placed_recorded_bottom_surface_uses_each_profile_elevation(qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog,QPushButton
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.surface_ui import SurfaceOptions
    import echodzpro.scene3d.recorded_bottom_placement_ui as placement_ui
    import echodzpro.scene3d.surface_ui as surface_ui
    ref='User-confirmed depth below transducer; relative, not an elevation or vertical datum'
    prov='Instrument-recorded bottom; depth convention confirmed by user; no draft, water level or datum correction'
    tracks=[];bottoms=[]
    for name,y in [('A',0),('B',1),('C',2),('D',3)]:
        tracks.append({'name':name,'entry_id':name,'modality':'Traditional','points':[[0,y,0],[1,y,0]],
                       'positions':[0,1],'segments':[[0,2]],'active':name=='A','color':'#ffffff'})
        bottoms.append({'entry_id':name,'profile_name':name,'name':'Recorded bottom','color':'#00ffff',
                        'vertices':[[0,y,-2],[1,y,-3]],'positions':[0,1],'segments':[[0,2]],
                        'vertical_reference':ref,'provenance':prov})
    payload={'version':1,'local_crs':'Unassigned local XY (m)','origin_lon':None,'origin_lat':None,
             'local_origin_xy':[0,0],'tracks':tracks,'recorded_bottom':bottoms}
    class Placement(placement_ui.RecordedBottomPlacementDialog):
        def __init__(self,line,profile_name,**kwargs):
            super().__init__(line,profile_name,**kwargs);self.profile_name=profile_name
        def exec(self):
            self.elevation.setText('100' if self.profile_name=='A' else '101')
            self.transducer_datum.setText('EGM2008');self.source.setText('synthetic survey');self.accept();return self.result()
    class Surface:
        def __init__(self,parent,selected):self.options=SurfaceOptions(3.,'same datum confirmed',(0,0))
        def exec(self):return QDialog.DialogCode.Accepted
    monkeypatch.setattr(placement_ui,'RecordedBottomPlacementDialog',Placement)
    monkeypatch.setattr(surface_ui,'SurfaceDialog',Surface)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    v=np.array([[0,0,100.],[1,0,100.],[0,1,100.],[1,1,100.]])
    f=np.array([[0,1,2],[1,3,2]],dtype=np.int64);terrain=Terrain(v,f,'DEM','EGM2008',(),(2,2))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    relative=[r[0] for r in window._scene_layers if r[0].parent().text(0)=='Recorded bottom (relative)']
    for row in relative[:2]:
        for item,_,_ in window._scene_layers:item.setSelected(False)
        row.setSelected(True);window.findChild(QPushButton,'placeRecordedBottom3D').click()
    placed=[r for r in window._scene_layers if r[0].parent().text(0)=='Placed RSD bottom']
    assert len(placed)==2
    for item,_,_ in window._scene_layers:item.setSelected(False)
    for row,_,_ in placed:row.setSelected(True)
    window.findChild(QPushButton,'interpolateSurface3D').click()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=10000)
    surface=next(r for r in window._scene_layers if r[0].text(0).startswith('Interpolated surface'))
    assert surface[0].parent().text(0)=='Placed RSD bottom' and surface[1].GetVisibility()
    assert all(actor is not surface[1] for actor,_,_ in window._profile_selection_tool.actors())
    assert surface[1].GetMapper().GetInput().GetNumberOfPolys()==2
    points=surface[1].GetMapper().GetInput().GetPoints()
    coords=np.array([points.GetPoint(i) for i in range(points.GetNumberOfPoints())])
    np.testing.assert_allclose(np.sort(coords[coords[:,1]==0,2]),[97,98])
    np.testing.assert_allclose(np.sort(coords[coords[:,1]==1,2]),[98,99])
    assert 'synthetic survey' in surface[0].toolTip(0)
    for item,_,_ in window._scene_layers:item.setSelected(False)
    dem=next(r[0] for r in window._scene_layers if r[0].parent().text(0)=='Terrain')
    dem.setSelected(True);surface[0].setSelected(True)
    window._section_button.click();assert window._section_button.isChecked()
    window._complete_section((.25,.25),(.75,.75))
    qtbot.waitUntil(lambda:window._terrain_job is None and bool(window._section_dialogs),timeout=15000)
    window._section_dialogs[0].close()
    for item,_,_ in window._scene_layers:item.setSelected(False)
    relative[2].setSelected(True);window.findChild(QPushButton,'placeRecordedBottom3D').click()
    assert any(r[0].text(0).startswith('Interpolated surface') for r in window._scene_layers)
    for item,_,_ in window._scene_layers:item.setSelected(False)
    relative[3].setSelected(True);window.findChild(QPushButton,'placeRecordedBottom3D').click()
    for item,_,_ in window._scene_layers:item.setSelected(False)
    other_lines=[r[0] for r in window._scene_layers if r[0].parent().text(0)=='Placed RSD bottom'
                 and r[0].text(0).startswith(('C —','D —'))]
    assert len(other_lines)==2
    for item in other_lines:item.setSelected(True)
    window.findChild(QPushButton,'interpolateSurface3D').click()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=10000)
    surfaces=[r for r in window._scene_layers if r[0].text(0).startswith('Interpolated surface')]
    assert len(surfaces)==2
    independent=next(r[0] for r in surfaces if r[0] is not surface[0])
    for item,_,_ in window._scene_layers:item.setSelected(False)
    relative[0].setSelected(True);window.findChild(QPushButton,'placeRecordedBottom3D').click()
    remaining=[r[0] for r in window._scene_layers if r[0].text(0).startswith('Interpolated surface')]
    assert remaining==[independent]
    window.close()


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_RSD') and os.getenv('ECHODZPRO_TEST_RSD_SECOND')),
                    reason='Two real RSD recordings not configured')
def test_two_real_recorded_bottom_lines_can_form_placed_surface_without_source_changes():
    from dataclasses import replace
    from echodzpro.readers.traditional import import_traditional
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.scene3d.horizon_surface import interpolate_horizon_surface
    paths=[Path(os.environ['ECHODZPRO_TEST_RSD']),Path(os.environ['ECHODZPRO_TEST_RSD_SECOND'])]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(path) for path in paths]
    entries=[]
    for index,path in enumerate(paths):
        result=import_traditional(path)
        entry=next(entry for entry in result.project.entries if entry.profile.modality is Modality.TRADITIONAL)
        entries.append(replace(entry,id=f'rsd-{entry.profile.source.sha256}:{entry.profile.source.stream}'))
    scene=build_scene(entries,{entry.profile.source:'EPSG:4326' for entry in entries},entries[0].id,max_points=4000)
    lines=[];relative_lines=[]
    for index,entry in enumerate(entries):
        track=next(track for track in scene.tracks if track.entry_id==entry.id)
        relative=recorded_bottom_line(entry.profile,track,interpretation='depth_below_transducer')
        placed=place_recorded_bottom_line(relative,transducer_elevation_m=100+index,transducer_datum='EGM2008',
                                          terrain_datum='EGM2008',provenance='synthetic test, not surveyed elevation')
        start,end=max(placed.segments,key=lambda segment:segment[1]-segment[0]);assert end-start>=2
        selected=placed.vertices[start:end]
        np.testing.assert_allclose(selected[:,2],100+index-entry.profile.ping_depth.bottom[placed.positions[start:end]])
        lines.append(SimpleNamespace(vertices=selected,segments=((0,len(selected)),),
                                     vertical_reference='Synthetic common datum',source_id=entry.id))
        relative_lines.append(relative)
    surface=interpolate_horizon_surface(lines,max_edge_m=100000,horizontal_reference=scene.local_crs)
    assert len(surface.faces)>0 and len(surface.vertices)>=4
    assert all(not line.vertices.flags.writeable for line in relative_lines)
    assert [digest(path) for path in paths]==before


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_RSD'),reason='Real RSD not configured')
def test_real_recorded_bottom_relative_line_keeps_hash(tmp_path,qtbot,monkeypatch):
    import copy
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.geometry import build_scene
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import validate_payload
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    entry=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    track=build_scene([entry],{entry.profile.source:'EPSG:4326'},entry.id,max_points=5000).tracks[0]
    line=recorded_bottom_line(entry.profile,track,interpretation='depth_below_transducer')
    used=np.concatenate([np.arange(a,b) for a,b in line.segments])
    assert len(used)>100 and len(line.segments)>1
    np.testing.assert_allclose(line.vertices[used,2],-entry.profile.ping_depth.bottom[track.positions[used]])
    placed=place_recorded_bottom_line(line,transducer_elevation_m=100,transducer_datum='EGM2008',
                                      terrain_datum='EGM2008',provenance='synthetic test only')
    np.testing.assert_allclose(placed.vertices[used,2],100-entry.profile.ping_depth.bottom[track.positions[used]])
    assert placed.segments==line.segments
    scene=_payload([entry],{entry.profile.source:'EPSG:4326'},entry.id,recorded_ids=(entry.id,))
    assert len(scene['recorded_bottom'])==1 and len(scene['recorded_bottom'][0]['segments'])>1
    assert validate_payload(scene) is scene
    tampered=copy.deepcopy(scene);tampered['recorded_bottom'][0]['vertices'][0][0]+=1.
    with pytest.raises(ValueError,match='captured navigation'):validate_payload(tampered)
    if os.getenv('ECHODZPRO_TEST_3D'):
        from echodzpro.scene3d.worker import create_window
        window=create_window(scene);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
        recorded=[(row,actor) for row,actor,_ in window._scene_layers if row.parent().text(0)=='Recorded bottom (relative)']
        assert len(recorded)==1 and recorded[0][1].GetVisibility()
        assert all(not actor.GetVisibility() for row,actor,_ in window._scene_layers if row.parent().text(0)=='Navigation')
        assert 'no draft' in recorded[0][0].toolTip(0)
        from echodzpro.scene3d.profile_selection import _line_hit
        from echodzpro.scene3d.navigation_selection import trace_for_hit
        actor=recorded[0][1];mesh=actor.GetMapper().GetInput();resolved=None;attempts=0
        for cell_id in range(mesh.GetNumberOfVerts(),mesh.GetNumberOfCells()):
            cell=mesh.GetCell(cell_id)
            for sub in range(0,cell.GetNumberOfPoints()-1,5):
                a=np.asarray(mesh.GetPoint(cell.GetPointId(sub)));b=np.asarray(mesh.GetPoint(cell.GetPointId(sub+1)))
                hit=_line_hit(actor,cell_id,sub,a*.8+b*.2)
                if hit is not None:
                    attempts+=1
                    resolved=trace_for_hit(entry.profile,'EPSG:4326',scene,entry.id,hit)
                    if resolved is not None:break
                if attempts>=300:break
            if resolved is not None or attempts>=300:break
        assert attempts>0 and resolved is not None and entry.profile.coordinates.horizontal_valid[resolved]
        window.close()
        # Exercise the 2D menu workflow and the refresh of a confirmed mode.
        from PySide6.QtWidgets import QMessageBox
        from echodzpro.projects import Entry,Project
        from echodzpro.scene3d.launch import SceneProcess
        from echodzpro.scene3d.recorded_bottom_ui import RecordedBottomDialog
        from echodzpro.ui.main import MainWindow
        from echodzpro.ui.qt_tiles import TileLayer
        small=entry.profile.take_traces(np.arange(min(512,entry.profile.shape[1])))
        chosen=Entry.create('recorded test',path,small);confirmed=[]
        def accept_recorded(dialog):
            dialog.confirm.setChecked(True);dialog.accept();confirmed.append(dialog.result());return dialog.result()
        monkeypatch.setattr(RecordedBottomDialog,'exec',accept_recorded)
        monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
        monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
        main=MainWindow();qtbot.addWidget(main,before_close_func=lambda obj:setattr(obj,'_dirty',False))
        main.attach_project(Project([chosen],active_id=chosen.id));main.show()
        assert main.actions['scene3d_recorded_bottom'].isEnabled()
        old=SceneProcess(main);main._scene3d_process=old;old.open(with_recorded_bottom=True)
        qtbot.waitUntil(lambda:old.ready or (old.job is None and old.process is None),timeout=60000)
        assert old.ready and len(old._cursor_scene['recorded_bottom'])==1,main.statusBar().currentMessage()
        old.request_refresh()
        qtbot.waitUntil(lambda:main._scene3d_process is not old and main._scene3d_process.ready,timeout=60000)
        new=main._scene3d_process
        assert len(confirmed)==2 and len(new._cursor_scene['recorded_bottom'])==1
        new.stop();main._dirty=False;main.close()
    assert digest()==before


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_RSD')),
                    reason='Real RSD and native VTK required')
def test_add_real_recorded_bottom_without_replacing_viewer(tmp_path,qtbot,monkeypatch):
    from echodzpro.projects import Entry,Project
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.scene3d.recorded_bottom_ui import RecordedBottomDialog
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    original=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    chosen=Entry.create('recorded test',path,original.profile.take_traces(np.arange(min(512,original.profile.shape[1]))))
    def accept_recorded(dialog):
        dialog.confirm.setChecked(True);dialog.accept();return dialog.result()
    monkeypatch.setattr(RecordedBottomDialog,'exec',accept_recorded)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    main=MainWindow();qtbot.addWidget(main,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    main.track_plot.set_provider('none');main.attach_project(Project([chosen]));main.show()
    scene=SceneProcess(main);main._scene3d_process=scene;scene.open()
    qtbot.waitUntil(lambda:scene.ready or (scene.job is None and scene.process is None),timeout=60000)
    assert scene.ready,main.statusBar().currentMessage()
    process=scene.process;pid=process.processId();scene.request_recorded_bottom()
    qtbot.waitUntil(lambda:scene.job is None and scene._recorded_add_snapshot is None and
                    'Recorded bottom added' in main.statusBar().currentMessage(),timeout=60000)
    assert scene.process is process and process.processId()==pid and scene.ready
    scene.stop();main._dirty=False;main.close()
    assert digest()==before


@pytest.mark.skipif(not all(os.getenv(k) for k in ('ECHODZPRO_TEST_3D','ECHODZPRO_TEST_RSD','ECHODZPRO_TEST_TXT')),
                    reason='Real mixed RSD/seismic and native VTK required')
def test_add_recorded_bottom_to_real_mixed_scene_with_seismic_active(tmp_path,qtbot,monkeypatch):
    from echodzpro.projects import Entry,Project
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.scene3d.recorded_bottom_ui import RecordedBottomDialog
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    rsd,txt=map(Path,(os.environ['ECHODZPRO_TEST_RSD'],os.environ['ECHODZPRO_TEST_TXT']))
    def digest(path):
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=[digest(p) for p in (rsd,txt)]
    raw=import_rsd(rsd,cache_directory=tmp_path).project
    original=next(e for e in raw.entries if e.profile.modality is Modality.TRADITIONAL)
    sonar=Entry.create('RSD',rsd,original.profile.take_traces(np.arange(min(256,original.profile.shape[1]))))
    profile=read_bubbles_txt(txt,cache_directory=tmp_path).profile
    seismic=Entry.create('seismic',txt,profile.take_traces(np.arange(min(256,profile.shape[1]))))
    def accept_recorded(dialog):
        dialog.confirm.setChecked(True);dialog.accept();return dialog.result()
    monkeypatch.setattr(RecordedBottomDialog,'exec',accept_recorded)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    main=MainWindow();qtbot.addWidget(main,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    main.track_plot.set_provider('none');main.attach_project(Project([sonar,seismic],active_id=seismic.id));main.show()
    scene=SceneProcess(main);main._scene3d_process=scene;scene.open()
    qtbot.waitUntil(lambda:scene.ready or (scene.job is None and scene.process is None),timeout=60000)
    assert scene.ready,main.statusBar().currentMessage()
    process=scene.process;pid=process.processId();origin=scene._cursor_scene['local_crs']
    scene.request_recorded_bottom()
    qtbot.waitUntil(lambda:scene.job is None and scene._recorded_add_snapshot is None and
                    'Recorded bottom added' in main.statusBar().currentMessage(),timeout=60000)
    assert scene.process is process and process.processId()==pid and scene._cursor_scene['local_crs']==origin
    assert main.session.active.id==seismic.id
    scene.stop();main._dirty=False;main.close()
    assert [digest(p) for p in (rsd,txt)]==before
