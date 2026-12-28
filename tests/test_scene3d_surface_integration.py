import os
from types import SimpleNamespace
import pytest


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_conflicting_crossing_does_not_create_a_surface(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.surface_ui import SurfaceOptions
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    lines=[SimpleNamespace(vertices=v,segments=((0,2),),vertical_reference='relative test') for v in (
        [[-2,0,0],[2,0,4]], [[0,-2,2],[0,2,4]])]
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,message:warnings.append(message))
    before=len(window._scene_layers)
    window._start_surface(lines,SurfaceOptions(5.,'Synthetic common reference'))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=10000)
    assert len(window._scene_layers)==before
    assert warnings and 'conflicting heights' in warnings[0]
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_surface_runs_off_thread_and_registers_layer(qtbot):
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.surface_ui import SurfaceOptions
    payload={'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],'tracks':[{'name':'line','modality':'Seismics','points':[[0,0,0],[1,1,0]],
        'segments':[[0,2]],'active':True,'color':'#ffffff'}]}
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    ref='relative plane'
    lines=[SimpleNamespace(vertices=[[0,0,0],[1,0,0]],segments=((0,2),),vertical_reference=ref),
           SimpleNamespace(vertices=[[0,1,-1],[1,1,-1]],segments=((0,2),),vertical_reference=ref)]
    window._start_surface(lines,SurfaceOptions(2.,'operator confirmation'))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=10000)
    row,actor,_=window._scene_layers[-1]
    assert 'Interpolated surface' in row.text(0)
    assert 'operator confirmation' in row.toolTip(0)
    assert actor.GetMapper().GetInput().GetNumberOfPolys()>0
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_curved_surface_shortcut_stays_absent_after_scene_roundtrip(qtbot,tmp_path,monkeypatch):
    import numpy as np
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.surface_ui import SurfaceOptions
    from echodzpro.scene3d.import_scene import load_scene
    payload={'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],
             'tracks':[{'name':'line','modality':'Seismics','points':[[0,0,0],[1,1,0]],
                        'segments':[[0,2]],'active':True,'color':'#ffffff'}]}
    first=np.array([[0.,0.,0.],[0.,3.,0.],[3.,3.,0.],[3.,0.,0.]])
    second=np.array([[1.5,1.2,0.],[1.5,1.5,0.]])
    before=(first.copy(),second.copy())
    lines=[SimpleNamespace(vertices=a,segments=((0,len(a)),),vertical_reference='relative test')
           for a in (first,second)]
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._start_surface(lines,SurfaceOptions(5.,'Synthetic test: common zero'))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    surface=next(r for r in window._scene_layers if r[0].text(0).startswith('Interpolated surface'))
    assert 'non-consecutive' in surface[0].toolTip(0)
    warnings=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    path=tmp_path/'surface.zip';window._start_scene_export(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings and path.is_file()
    manifest,parts=load_scene(path)
    metadata,data=next((m,d) for m,d in parts if m['name'].startswith('Interpolated surface'))
    assert 'non-consecutive' in metadata['provenance']
    assert 'Synthetic test' in metadata['provenance'] and data.GetNumberOfPolys()>0
    for i in range(data.GetNumberOfCells()):
        cell=data.GetCell(i)
        points=[np.asarray(data.GetPoint(cell.GetPointId(j))) for j in range(cell.GetNumberOfPoints())]
        has_left=any(np.allclose(p[:2],[0,0]) for p in points)
        has_right=any(np.allclose(p[:2],[3,0]) for p in points)
        assert not (has_left and has_right)
    np.testing.assert_array_equal(first,before[0]);np.testing.assert_array_equal(second,before[1])
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_surface_dialog_selects_one_segment_per_broken_horizon(qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog,QPushButton
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.surface_ui import SurfaceOptions
    import echodzpro.scene3d.surface_ui as ui
    ref='Relative zero-time plane; not water level or a vertical datum'
    def horizon(name,y):
        return {'name':'Floor','profile_name':name,'entry_id':name,'horizon_id':1,'color':'#00ffff',
            'visible':True,'vertical_reference':ref,'velocity_m_s':1500.,'reference_z_m':0.,
            'sediment_velocity_m_s':2000.,'bottom_horizon_id':1,
            'vertices':[[0,y,0],[1,y,0],[100,y,0],[101,y,0]],'segments':[[0,2],[2,4]]}
    payload={'version':1,'local_crs':'Unassigned local XY (m)','local_origin_xy':[0,0],'tracks':[{'name':'line','modality':'Seismics','points':[[0,0,0],[1,1,0]],
        'segments':[[0,2]],'active':True,'color':'#ffffff'}], 'horizons':[horizon('A',0),horizon('B',1)]}
    class FakeDialog:
        def __init__(self,parent,selected):
            assert len(selected)==2
            self.options=SurfaceOptions(2.,'same datum',(0,0))
        def exec(self):return QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui,'SurfaceDialog',FakeDialog)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    for row,_,_ in window._scene_layers:
        if row.parent().text(0)=='Horizons':row.setSelected(True)
    window.findChild(QPushButton,'interpolateSurface3D').click()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=10000)
    row,actor,_=window._scene_layers[-1]
    assert 'Interpolated surface' in row.text(0) and actor.GetMapper().GetInput().GetNumberOfPolys()==2
    assert 'A P1 segment 1' in row.toolTip(0) and 'B P1 segment 1' in row.toolTip(0)
    assert 'sediment v=2000 m/s; bottom P1' in row.toolTip(0)
    assert max(actor.GetMapper().GetInput().GetPoint(i)[0] for i in range(actor.GetMapper().GetInput().GetNumberOfPoints()))==1
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_surface_rejects_two_horizons_from_same_profile(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox,QPushButton
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_curtain_integration import scene_payload
    payload=scene_payload();ref='Relative zero-time plane; not water level or a vertical datum'
    def horizon(number,y):
        return {'name':f'H{number}','profile_name':'Line A','entry_id':'same','horizon_id':number,
                'color':'#00ffff','visible':True,'vertical_reference':ref,'velocity_m_s':1500.,
                'reference_z_m':0.,'vertices':[[0,y,0],[1,y,0]],'segments':[[0,2]]}
    payload['horizons']=[horizon(1,0),horizon(2,1)]
    warnings=[];monkeypatch.setattr(QMessageBox,'information',lambda parent,title,message:warnings.append(message))
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    for row,_,_ in window._scene_layers:
        if row.parent().text(0)=='Horizons':row.setSelected(True)
    window.findChild(QPushButton,'interpolateSurface3D').click()
    assert len(warnings)==1 and 'different profiles' in warnings[0] and window._terrain_job is None
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_physical_gpr_horizons_build_isolated_relative_surface(qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog,QPushButton
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.surface_ui import SurfaceOptions
    import echodzpro.scene3d.surface_ui as ui
    ref='Relative GPR depth from explicit time zero; not an absolute vertical datum'
    def horizon(name,y):
        return {'name':'Ice bed','profile_name':name,'entry_id':name,'horizon_id':1,'color':'#00ffff',
            'visible':True,'vertical_reference':ref,'modality':'GPR','radar_mode':'physical',
            'zero_ns':10.,'offset_m':.5,'velocity_m_s':168000000.,'reference_z_m':0.,
            'vertical_quantity':'GPR estimated depth relative to explicit time zero',
            'vertices':[[0,y,-1],[1,y,-2]],'segments':[[0,2]]}
    payload={'version':1,'local_crs':'Unassigned local XY (m)','origin_lon':None,'origin_lat':None,'local_origin_xy':[0,0],
        'tracks':[{'name':'line','modality':'Seismics','points':[[0,0,0],[1,1,0]],
        'segments':[[0,2]],'active':True,'color':'#ffffff'}], 'horizons':[horizon('A',0),horizon('B',1)]}
    class FakeDialog:
        def __init__(self,parent,selected):self.options=SurfaceOptions(2.,'same reference',(0,0))
        def exec(self):return QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui,'SurfaceDialog',FakeDialog)
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    for row,_,_ in window._scene_layers:
        if row.parent().text(0)=='Radar curtains':row.setSelected(True)
    window.findChild(QPushButton,'interpolateSurface3D').click()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=10000)
    row,actor,_=window._scene_layers[-1]
    assert row.parent().text(0)=='Radar curtains' and 'Interpolated surface' in row.text(0)
    assert actor.GetMapper().GetInput().GetNumberOfPolys()==2 and actor.GetVisibility()
    assert 'time zero=10 ns' in row.toolTip(0) and 'antenna separation=0.5 m' in row.toolTip(0)
    assert all(not visual.GetVisibility() for item,visual,_ in window._scene_layers if item.parent().text(0)=='Navigation')
    row.setSelected(True);window._section_button.click();assert window._section_button.isChecked()
    window._complete_section((.25,.25),(.75,.75))
    qtbot.waitUntil(lambda:window._terrain_job is None and bool(window._section_dialogs),timeout=15000)
    dialog=window._section_dialogs[0]
    assert dialog.vertical_reference==ref and 'time zero=10 ns' in dialog.provenance
    dialog.close()
    window.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_unknown_zero_gpr_horizons_cannot_create_physical_surface(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox,QPushButton
    from echodzpro.scene3d.worker import create_window,validate_payload
    ref='Instrument-relative equivalent distance; not physical depth or vertical datum'
    def horizon(name,y):
        return {'name':'H','profile_name':name,'entry_id':name,'horizon_id':1,'color':'#00ffff',
            'visible':True,'vertical_reference':ref,'modality':'GPR','radar_mode':'instrument_relative',
            'zero_ns':None,'offset_m':0.,'velocity_m_s':168000000.,'reference_z_m':0.,
            'vertical_quantity':'Instrument-relative equivalent distance, not physical depth',
            'vertices':[[0,y,-1],[1,y,-2]],'segments':[[0,2]]}
    payload={'version':1,'tracks':[{'name':'line','modality':'Seismics','points':[[0,0,0],[1,1,0]],
        'segments':[[0,2]],'active':True,'color':'#ffffff'}], 'horizons':[horizon('A',0),horizon('B',1)]}
    messages=[];monkeypatch.setattr(QMessageBox,'information',lambda parent,title,text:messages.append(text))
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    for row,_,_ in window._scene_layers:
        if row.parent().text(0)=='Radar instrument-relative':row.setSelected(True)
    window.findChild(QPushButton,'interpolateSurface3D').click()
    assert messages and 'at least two horizon' in messages[-1] and window._terrain_job is None
    window.close()
