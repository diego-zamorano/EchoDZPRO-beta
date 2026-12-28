from PySide6.QtWidgets import QDialog
from echodzpro.scene3d.terrain_curtain_ui import TerrainCurtainDialog


def test_alignment_requires_explicit_datum_evidence_and_confirmation(qtbot):
    dialog=TerrainCurtainDialog(terrain_datum='EGM2008');qtbot.addWidget(dialog)
    assert dialog.datum.isReadOnly();dialog.accept();assert dialog.result()!=QDialog.DialogCode.Accepted
    dialog.provenance.setText('Independent survey comparison');dialog.accept()
    assert dialog.result()!=QDialog.DialogCode.Accepted
    dialog.confirm.setChecked(True);dialog.accept()
    assert dialog.result()==QDialog.DialogCode.Accepted
    assert dialog.reference.datum=='EGM2008' and dialog.reference.provenance=='Independent survey comparison'


def test_unknown_datum_is_not_accepted(qtbot):
    dialog=TerrainCurtainDialog();qtbot.addWidget(dialog)
    dialog.datum.setText('unknown');dialog.provenance.setText('source');dialog.confirm.setChecked(True);dialog.accept()
    assert dialog.result()!=QDialog.DialogCode.Accepted


def test_alignment_uses_dem_keeps_sources_and_roundtrips(qtbot,tmp_path,monkeypatch):
    import os
    import pytest
    if not os.environ.get('ECHODZPRO_TEST_3D'):pytest.skip('Native VTK required')
    import json
    from zipfile import ZipFile
    from dataclasses import replace
    import numpy as np
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QDoubleSpinBox,QMessageBox,QPushButton
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.terrain_curtain_ui import TerrainCurtainReference
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_airborne_surface import airborne_entry,surface
    entry=airborne_entry();ref=surface(entry,[0,10,np.nan,20]);entry=replace(entry,surface_reference=ref)
    payload=_payload([entry],{},entry.id,radar_options={entry.id:(.168,None,0.)},
        airborne_timing={entry.id:('stored_axis',None,'surface_relative',ref,None)})
    window=create_window(payload)
    qtbot.addWidget(window)
    window.show()
    window._vtk_widget.Initialize()
    points=np.array([[x,y,100+2*x+3*y] for y in (-1.,1.) for x in (-1.,0.,1.,2.,3.,4.)])
    faces=[]
    for i in range(5):faces.extend([[i,i+6,i+1],[i+1,i+6,i+7]])
    terrain=Terrain(points,np.array(faces,dtype=np.int64),'synthetic DEM','EGM2008 geoid',(),(2,6))
    original=points.copy();warnings=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,text:warnings.append(text))
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    source=next(row for row in window._scene_layers if row[0].parent().text(0)=='Airborne instrument-relative')
    source_point=source[1].GetMapper().GetInput().GetPoint(0)
    window._start_airborne_alignment(source[0],TerrainCurtainReference('ellipsoid','wrong datum'))
    assert warnings and window._terrain_job is None;warnings.clear()
    def confirmed(dialog):
        dialog.reference=TerrainCurtainReference('EGM2008','synthetic surface match')
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(TerrainCurtainDialog,'exec',confirmed)
    source[0].setSelected(True);button=window.findChild(QPushButton,'alignAirborneToDem3D')
    assert button.isEnabled();button.click()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings
    derived=next(row for row in window._scene_layers if row[0].parent().text(0)=='Airborne terrain-aligned')
    dem=next(row for row in window._scene_layers if row[0].parent().text(0)=='Terrain')
    assert derived[1].GetVisibility() and dem[1].GetVisibility() and not source[1].GetVisibility()
    assert 'synthetic surface match' in derived[0].toolTip(0) and 'EGM2008' in derived[0].toolTip(0)
    assert window._measurement_frame_for(derived[1])['frame_id'].startswith('aligned-airborne-')
    from echodzpro.scene3d.water_level import water_level
    window._apply_water_level(water_level(100,'EGM2008','Gauge 2024',terrain_datum='EGM2008'))
    water=next(row for row in window._scene_layers if row[0].parent().text(0)=='Water level')
    assert water[1].GetVisibility() and derived[1].GetVisibility() and dem[1].GetVisibility()
    source[0].setCheckState(0,Qt.CheckState.Checked)
    assert source[1].GetVisibility() and not derived[1].GetVisibility() and not dem[1].GetVisibility() and not water[1].GetVisibility()
    derived[0].setCheckState(0,Qt.CheckState.Checked)
    assert derived[1].GetVisibility() and dem[1].GetVisibility() and not source[1].GetVisibility()
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(3.)
    assert derived[1].GetScale()==(1.,1.,3.) and source[1].GetMapper().GetInput().GetPoint(0)==source_point
    target=tmp_path/'aligned.zip';window._start_scene_export(str(target))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    with ZipFile(target) as archive:manifest=json.loads(archive.read('manifest.json'))
    aligned=[layer for layer in manifest['layers'] if layer['group']=='Airborne terrain-aligned']
    assert len(aligned)==1 and 'EGM2008' in aligned[0]['vertical_reference'] and 'synthetic surface match' in aligned[0]['provenance']
    np.testing.assert_array_equal(points,original)
    far=points.copy();far[:,0]+=10000
    new=Terrain(far,np.array(faces,dtype=np.int64),'other DEM','EGM2008 geoid',(),(2,6))
    window._install_terrain(new,build_terrain_actors(new),False)
    assert not any(row[0].parent().text(0)=='Airborne terrain-aligned' for row in window._scene_layers)
    warnings.clear();window._start_airborne_alignment(source[0],TerrainCurtainReference('EGM2008','test outside'))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert warnings and 'No curtain faces' in warnings[0] and window._terrain_data is new
    assert not any(row[0].parent().text(0)=='Airborne terrain-aligned' for row in window._scene_layers)
    window.close()


def test_closing_cancels_alignment_worker(qtbot,monkeypatch):
    import os
    import pytest
    if not os.environ.get('ECHODZPRO_TEST_3D'):pytest.skip('Native VTK required')
    from threading import Event
    from dataclasses import replace
    import numpy as np
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.terrain_curtain_ui import TerrainCurtainReference
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_airborne_surface import airborne_entry,surface
    import echodzpro.scene3d.terrain_curtain as module
    entry=airborne_entry();ref=surface(entry,[0,10,np.nan,20]);entry=replace(entry,surface_reference=ref)
    payload=_payload([entry],{},entry.id,radar_options={entry.id:(.168,None,0.)},
        airborne_timing={entry.id:('stored_axis',None,'surface_relative',ref,None)})
    window=create_window(payload)
    qtbot.addWidget(window)
    window.show()
    window._vtk_widget.Initialize()
    terrain=Terrain(np.array([[0.,-1.,100.],[4.,-1.,100.],[0.,1.,100.]]),np.array([[0,1,2]]),
                    'DEM','EGM2008 geoid',(),(0,0))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    source=next(row for row in window._scene_layers if row[0].parent().text(0)=='Airborne instrument-relative')
    entered,release=Event(),Event()
    def slow(*args,check=None,**kwargs):
        entered.set();assert release.wait(5);check()
    monkeypatch.setattr(module,'align_curtain_to_terrain',slow)
    window._start_airborne_alignment(source[0],TerrainCurtainReference('EGM2008','test'))
    assert entered.wait(5);window.close();assert window.isVisible()
    release.set();qtbot.waitUntil(lambda:window._terrain_job is None and not window.isVisible(),timeout=10000)
