import hashlib
import os
from pathlib import Path
import numpy as np
import pytest


@pytest.mark.skipif(not (os.environ.get('ECHODZPRO_TEST_3D') and os.environ.get('ECHODZPRO_TEST_RSD')),
                    reason='Native VTK and real RSD not configured')
def test_real_traditional_and_clearvu_snapshot(qtbot,tmp_path):
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.ui.palettes import palette
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    for mode in (Modality.TRADITIONAL,Modality.CLEARVU):
        original=next(e.profile for e in project.entries if e.profile.modality is mode)
        p=original.take_traces(np.arange(min(512,original.shape[1])))
        entry=Entry.create('sonar',path,p)
        style={entry.id:('Inferno',palette('Inferno').tolist(),(0.,65535.))}
        scene=_payload((entry,),{p.source:'EPSG:4326'},entry.id,sonar_options=style)
        item=scene['curtains'][0]
        assert item['modality']==mode.value and 'not physical depth' in item['vertical_reference']
        window=create_window(validate_payload(scene));qtbot.addWidget(window);window.show()
        window._vtk_widget.Initialize();window._vtk_widget.GetRenderWindow().Render()
        nav,sonar=window._scene_layers
        assert not nav[1].GetVisibility() and sonar[1].GetVisibility()
        assert 'acoustic range' in sonar[0].text(0) and 'Inferno' in sonar[0].toolTip(0)
        assert sonar[1].GetMapper().GetInput().GetNumberOfPolys()==len(item['faces'])
        from test_scene3d_real_pick_helper import assert_curtain_click
        assert_curtain_click(window,entry,scene,'EPSG:4326',sonar[1])
        window.close()
    assert digest()==before


@pytest.mark.skipif(not (os.environ.get('ECHODZPRO_TEST_3D') and os.environ.get('ECHODZPRO_TEST_RSD')),
                    reason='Native VTK and real RSD not configured')
def test_real_recorded_bottom_and_curtain_share_frame(qtbot, tmp_path, monkeypatch):
    from dataclasses import replace
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox
    from zipfile import ZipFile
    import json
    from echodzpro.domain.profile import Modality
    from echodzpro.picking.rsd import recorded_bottom_updates
    from echodzpro.processing import Stack
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window, validate_payload
    from echodzpro.ui.palettes import palette
    path = Path(os.environ['ECHODZPRO_TEST_RSD'])
    with path.open('rb') as f:
        before = hashlib.file_digest(f, 'sha256').digest()
    project = import_rsd(path, cache_directory=tmp_path).project
    entry = next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    entry = replace(entry, catalog=entry.catalog.edit_bottom(recorded_bottom_updates(entry.catalog)),
                    processing=Stack().add('Gain',2))
    style = {entry.id: ('Inferno', palette('Inferno').tolist(), (0., 65535.))}
    scene = _payload((entry,), {entry.profile.source: 'EPSG:4326'}, entry.id, sonar_options=style)
    assert scene['horizons'] and scene['horizons'][0]['segments']
    assert [item['data_layer'] for item in scene['curtains']] == ['ORIGINAL','PROCESSED']
    from echodzpro.scene3d.navigation_selection import trace_for_hit
    curtain=scene['curtains'][0];resolved=[]
    assert len(curtain['trace_indices'])==len(curtain['vertices'])
    for face_id in np.linspace(0,len(curtain['faces'])-1,min(300,len(curtain['faces'])),dtype=int):
        face=curtain['faces'][face_id];by_trace={}
        for vertex in face:
            by_trace[curtain['trace_indices'][vertex]]=curtain['vertices'][vertex][:2]
        if len(by_trace)!=2:continue
        traces=list(by_trace);ends=[by_trace[t] for t in traces]
        if np.linalg.norm(np.asarray(ends[0])-ends[1])<=1e-6:continue
        hit={'kind':'curtain','xy':ends[0],'ends':ends,'traces':traces}
        selected=trace_for_hit(entry.profile,'EPSG:4326',scene,entry.id,hit)
        if selected is not None:
            resolved.append((selected,traces[0]));break
    assert resolved and resolved[0][0]==resolved[0][1]
    window = create_window(validate_payload(scene))
    qtbot.addWidget(window); window.show(); window._vtk_widget.Initialize()
    _, original, sonar, horizon = window._scene_layers
    assert not original[1].GetVisibility() and sonar[1].GetVisibility() and horizon[1].GetVisibility()
    assert window._measurement_frame_for(sonar[1])['frame_id'] == window._measurement_frame_for(horizon[1])['frame_id']
    from test_scene3d_real_pick_helper import assert_curtain_click
    assert_curtain_click(window,entry,scene,'EPSG:4326',sonar[1])
    original[0].setCheckState(0,Qt.CheckState.Checked)
    assert original[1].GetVisibility() and not sonar[1].GetVisibility() and horizon[1].GetVisibility()
    sonar[0].setCheckState(0,Qt.CheckState.Checked)
    assert not original[1].GetVisibility() and sonar[1].GetVisibility() and horizon[1].GetVisibility()
    errors=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:errors.append(v))
    archive_path=tmp_path/'real-rsd-scene.zip'
    window._start_scene_export(str(archive_path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=30000)
    assert not errors and archive_path.is_file()
    with ZipFile(archive_path) as archive:
        manifest=json.loads(archive.read('manifest.json'))
        assert any('PROCESSED' in item['name'] and item['visible'] for item in manifest['layers'])
        assert any('P1' in item['name'] for item in manifest['layers'])
    from echodzpro.scene3d.import_scene import load_scene
    reopened,parts=load_scene(archive_path)
    assert len(parts)==len(reopened['layers'])
    assert any('PROCESSED' in meta['name'] for meta,_ in parts)
    window.close()
    with path.open('rb') as f:
        assert hashlib.file_digest(f, 'sha256').digest() == before
