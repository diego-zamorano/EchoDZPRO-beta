import hashlib
import os
from pathlib import Path
import numpy as np
import pytest


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_RSD')
                         and os.getenv('ECHODZPRO_TEST_TXT')),reason='Real RSD and seismic data required')
def test_mixed_project_keeps_both_sonar_channels_when_seismic_is_active(qtbot,tmp_path,monkeypatch):
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry,Project
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import SceneProcess,_inputs,_sonar_options
    from echodzpro.scene3d.worker import create_window
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    paths=[Path(os.environ['ECHODZPRO_TEST_RSD']),Path(os.environ['ECHODZPRO_TEST_TXT'])]
    def digest(path):
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=[digest(p) for p in paths]
    sonar=import_rsd(paths[0],cache_directory=tmp_path).project
    channels=[]
    for mode in (Modality.TRADITIONAL,Modality.CLEARVU):
        original=next(e.profile for e in sonar.entries if e.profile.modality is mode)
        channels.append(Entry.create(mode.value,paths[0],original.take_traces(np.arange(min(256,original.shape[1])))))
    original=read_bubbles_txt(paths[1],cache_directory=tmp_path).profile
    seismic=Entry.create('seismic',paths[1],original.take_traces(np.arange(min(256,original.shape[1]))))
    project=Project([*channels,seismic],active_id=seismic.id)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    main=MainWindow();qtbot.addWidget(main,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    main.attach_project(project);main.show()
    main.track_plot.basemap=False  # The real mixed-project test is offline.
    entries,refs,active=_inputs(main)
    assert {e.id for e in entries}=={e.id for e in [*channels,seismic]} and active==seismic.id
    assert set(_sonar_options(main,entries))=={e.id for e in channels}
    controller=SceneProcess(main);captured=[]
    monkeypatch.setattr(controller,'_start_process',lambda payload:captured.append(payload))
    controller.open();qtbot.waitUntil(lambda:controller.job is None,timeout=120000)
    assert captured,main.statusBar().currentMessage()
    payload=captured[0]
    assert {c.get('modality') for c in payload['curtains']}=={'Traditional','ClearVu',None}
    sonar_curtains=[c for c in payload['curtains'] if c.get('modality') in ('Traditional','ClearVu')]
    assert {c['entry_id'] for c in sonar_curtains}=={e.id for e in channels}
    assert all(c['display_levels'][0]<c['display_levels'][1] and not c['active'] for c in sonar_curtains)
    assert set(controller._scene_entries)=={e.id for e in entries}
    assert all(controller._cursor_profiles[id(e.profile)][1]==e.id for e in entries)
    scene_window=create_window(payload);qtbot.addWidget(scene_window);scene_window.show();scene_window._vtk_widget.Initialize()
    records=[record for record in scene_window._scene_layers if record[0].parent().text(0)=='Sonar acoustic range']
    assert len(records)==2 and all(not actor.GetVisibility() for _,actor,_ in records)
    metadata=scene_window._scene_layer_metadata
    assert {metadata[id(row)]['modality'] for row,_,_ in records}=={'Traditional','ClearVu'}
    assert all(metadata[id(row)]['recording_id']==channels[0].profile.source.sha256 for row,_,_ in records)
    from PySide6.QtCore import Qt
    seismic_actor=next(actor for row,actor,_ in scene_window._scene_layers if row.parent().text(0)=='Seismic curtains')
    records[0][0].setCheckState(0,Qt.CheckState.Checked)
    assert records[0][1].GetVisibility() and not seismic_actor.GetVisibility()
    records[1][0].setCheckState(0,Qt.CheckState.Checked)
    assert records[1][1].GetVisibility() and not records[0][1].GetVisibility()
    scene_window.close();controller.stop();main._dirty=False;main.close()
    assert [digest(p) for p in paths]==before
