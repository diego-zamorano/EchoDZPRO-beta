import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.mark.skipif(not all(os.getenv(k) for k in ('ECHODZPRO_TEST_RSD','ECHODZPRO_TEST_RSD_SECOND','ECHODZPRO_TEST_TXT')),
                    reason='Two real RSD recordings and a seismic TXT are required')
def test_two_real_rsd_and_seismic_build_all_channels_with_stable_links(tmp_path,qtbot,monkeypatch):
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry, Project
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _all_side_inputs, _inputs, _payload
    from echodzpro.scene3d.worker import MAX_PACKET
    from echodzpro.ui.palettes import RSD_DEFAULT, palette

    paths=[Path(os.environ[k]) for k in ('ECHODZPRO_TEST_RSD','ECHODZPRO_TEST_RSD_SECOND','ECHODZPRO_TEST_TXT')]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(path) for path in paths]
    entries=[]
    for i,path in enumerate(paths[:2]):
        project=import_rsd(path,cache_directory=tmp_path).project
        for e in project.entries:
            if e.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU,Modality.SIDEVU):
                profile=e.profile.take_traces(np.arange(min(256,e.profile.shape[1])))
                entries.append(Entry.create(f'{i}-{e.profile.source.stream}',path,profile))
    p=read_bubbles_txt(paths[2],cache_directory=tmp_path).profile
    seismic=Entry.create('seismic',paths[2],p.take_traces(np.arange(256)))
    entries.append(seismic)
    window=SimpleNamespace(session=SimpleNamespace(active=seismic,entries=entries),
        track_plot=SimpleNamespace(source_reference=lambda p:'EPSG:4326'))
    inputs=_inputs(window);sides=_all_side_inputs(window)
    sonar={e.id:(RSD_DEFAULT,palette(RSD_DEFAULT).tolist(),None,0.,1.) for e in entries
           if e.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU)}
    payload=_payload(*inputs,side_inputs=sides,sonar_options=sonar,
        curtain_options={seismic.id:(1500.,None,99.,False)})
    ids={e.profile.source.sha256 for e in entries if e.profile.modality is Modality.SIDEVU}
    assert len(ids)==2 and payload['rsd_modes']=={v:'Traditional' for v in ids}
    assert all(any(c.get('recording_id')==r and c.get('modality')==m for c in payload['curtains'])
               for r in ids for m in ('Traditional','ClearVu'))
    assert all({s['side'] for s in payload['sidevu'] if s['recording_id']==r}=={'Port','Starboard'}
               for r in ids),payload['description']
    tracks={t['entry_id']:t for t in payload['tracks']}
    assert all(tracks[s['entry_id']]['recording_id']==s['recording_id'] for s in payload['sidevu'])
    assert all(s['depth_method']=='recorded bottom' for s in payload['sidevu'])
    assert sum(len(s['points']) for s in payload['sidevu'])<=30000
    assert len(json.dumps(payload,allow_nan=False,separators=(',',':')).encode())<=MAX_PACKET
    # Force the total packet budget below the size with full seismic/sonar
    # curtains. The active SideVu bands must survive and omissions be stated.
    import copy
    import echodzpro.scene3d.launch as launch
    side_entry=next(e for e in entries if e.profile.modality is Modality.SIDEVU)
    window.session.active=side_entry
    side_inputs=_inputs(window);all_sides=_all_side_inputs(window)
    active_payload=_payload(*side_inputs,side_inputs=all_sides,sonar_options=sonar,
        curtain_options={seismic.id:(1500.,None,99.,False)})
    minimal=copy.deepcopy(active_payload);minimal['curtains']=[];minimal['horizons']=[];minimal['cut_pickings']=[]
    low=len(json.dumps(minimal,allow_nan=False,separators=(',',':')).encode())
    no_texture=copy.deepcopy(active_payload)
    for c in no_texture['curtains']:c.pop('texture',None)
    high=len(json.dumps(no_texture,allow_nan=False,separators=(',',':')).encode())
    assert high-low>4000
    with monkeypatch.context() as constrained:
        constrained.setattr(launch,'MAX_PACKET',(low+high)//2)
        limited=_payload(*side_inputs,side_inputs=all_sides,sonar_options=sonar,
            curtain_options={seismic.id:(1500.,None,99.,False)})
    active_record=side_entry.profile.source.sha256
    assert limited['rsd_modes'][active_record]=='SideVu'
    assert {s['side'] for s in limited['sidevu'] if s['recording_id']==active_record}=={'Port','Starboard'}
    assert not limited['curtains'] and 'curtains omitted' in limited['description']
    # Normal 3D opening must load all bands in the background without
    # presenting either a recording selector or a bottom-source dialog.
    from PySide6.QtWidgets import QInputDialog
    from echodzpro.scene3d.launch import SceneProcess
    from echodzpro.scene3d.sidevu_reference_ui import SideVuReferenceDialog
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    def forbidden(*args,**kwargs):raise AssertionError('Unexpected acquisition dialog')
    monkeypatch.setattr(QInputDialog,'getItem',forbidden)
    monkeypatch.setattr(SideVuReferenceDialog,'exec',forbidden)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    app=MainWindow();qtbot.addWidget(app,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    app.attach_project(Project(entries,active_id=seismic.id));app.show();app.track_plot.basemap=False
    controller=SceneProcess(app);captured=[]
    monkeypatch.setattr(controller,'_start_process',lambda value:captured.append(value))
    controller.open()
    qtbot.waitUntil(lambda:controller.job is None,timeout=120000)
    assert captured,app.statusBar().currentMessage()
    assert captured[0]['rsd_modes']=={v:'Traditional' for v in ids}
    assert all({s['side'] for s in captured[0]['sidevu'] if s['recording_id']==r}=={'Port','Starboard'}
               for r in ids)
    controller.stop();app._dirty=False;app.close()
    assert [digest(path) for path in paths]==before
