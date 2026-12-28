from dataclasses import replace

import pytest

from echodzpro.scene3d.processing_sync import changed_processing,processed_updates
from test_scene3d_processed_curtain import example


def test_processing_changes_require_matching_scene_and_keep_all_ids():
    first,_,_=example()
    second=replace(first,id='second')
    project=object()
    old=(project,((first,second),{},None),{}, {},())
    updated=(project,((replace(first,processing=first.processing.add('Offset',1)),
                       replace(second,processing=second.processing.add('Offset',2))),{},None),{}, {},())
    assert changed_processing(old,updated)==(first.id,second.id)
    assert changed_processing(old,old)==()
    assert changed_processing(old,(object(),*updated[1:])) is None
    assert changed_processing(old,(project,((updated[1][0][0],),{},None),{}, {},())) is None
    assert changed_processing(old,(project,(updated[1][0],{'changed':'crs'},None),{}, {},())) is None
    assert changed_processing(old,(project,updated[1],{'different':'velocity'}, {},())) is None


def test_missing_processed_data_never_silently_becomes_raw():
    entry,_,_=example()
    processed=replace(entry,processing=entry.processing.add('Offset',1))
    with pytest.raises(ValueError,match='Cannot prepare'):
        processed_updates({'curtains':[]},[processed],[entry.id])
    fake={'entry_id':entry.id,'data_layer':'PROCESSED'}
    assert processed_updates({'curtains':[fake]},[processed],[entry.id])==[{'entry_id':entry.id,'curtain':fake,'original':None}]
    raw=replace(entry,processing=type(entry.processing)())
    with pytest.raises(ValueError,match='current original'):
        processed_updates({'curtains':[]},[raw],[entry.id])
    source={'entry_id':entry.id,'data_layer':'ORIGINAL'}
    assert processed_updates({'curtains':[source]},[raw],[entry.id])==[{'entry_id':entry.id,'curtain':None,'original':source}]


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_update_curtain_preserves_scene_and_can_restore_original(qtbot):
    import numpy as np
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.processing import Stack
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    initial=scene_payload();entry_id=initial['curtains'][0]['entry_id']
    modified=scene_payload(processing=Stack().add('Gain',2))
    curtain=next(c for c in modified['curtains'] if c['data_layer']=='PROCESSED')
    curtain['entry_id']=entry_id
    window=create_window(initial);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    rows=window._scene_layers
    original=next(row for row in rows if row[0].parent().text(0)=='Seismic curtains')
    original[2].setValue(47)
    raw=vtk_to_numpy(original[1].GetMapper().GetInput().GetPointData().GetScalars()).copy()
    camera=tuple(window._vtk_renderer.GetActiveCamera().GetPosition())
    with pytest.raises(ValueError,match='Invalid processing entry'):
        window._update_processing_curtains([{'entry_id':entry_id,'curtain':curtain},
                                            {'entry_id':entry_id,'curtain':curtain}])
    assert original[1].GetVisibility() and not any(window._scene_layer_metadata[id(row[0])].get('data_layer')=='PROCESSED' for row in rows)
    window._update_processing_curtains([{'entry_id':entry_id,'curtain':curtain}])
    processed=next(row for row in rows if window._scene_layer_metadata[id(row[0])].get('data_layer')=='PROCESSED')
    assert processed[1].GetVisibility() and not original[1].GetVisibility()
    assert processed[1].GetProperty().GetOpacity()==pytest.approx(.47)
    np.testing.assert_allclose(vtk_to_numpy(processed[1].GetMapper().GetInput().GetPointData().GetScalars()),2*raw)
    np.testing.assert_array_equal(vtk_to_numpy(original[1].GetMapper().GetInput().GetPointData().GetScalars()),raw)
    assert tuple(window._vtk_renderer.GetActiveCamera().GetPosition())==camera
    restored=dict(initial['curtains'][0]);restored.update(palette_name='custom',colors=[[i,0,0] for i in range(256)],display_levels=[-3.,3.])
    geometry=original[1].GetMapper().GetInput()
    window._update_processing_curtains([{'entry_id':entry_id,'curtain':None,'original':restored}])
    assert original[1].GetVisibility() and not original[0].isHidden()
    assert original[1].GetMapper().GetInput() is geometry
    assert original[1].GetMapper().GetScalarRange()==pytest.approx((-3.,3.))
    assert original[1].GetMapper().GetLookupTable().GetTableValue(255)[:3]==pytest.approx((1.,0.,0.))
    assert not any(window._scene_layer_metadata[id(row[0])].get('data_layer')=='PROCESSED' for row in rows)
    window.close()


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_reopen_synchronizes_new_filter_without_replacing_3d_process(qtbot):
    from echodzpro.domain.profile import Modality
    from echodzpro.ui.main import MainWindow
    main=MainWindow();qtbot.addWidget(main,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    main.show();main.open_demo()
    entry=next(e for e in main.session.entries if e.profile.modality is Modality.SEISMICS)
    main.session.select(entry.id);main.refresh()
    main.actions['scene3d'].trigger();scene=main._scene3d_process
    qtbot.waitUntil(lambda:scene.ready or (scene.job is None and scene.process is None),timeout=30000)
    assert scene.ready
    process=scene.process;pid=process.processId()
    scene.socket.write(b'HIDE\n');scene.socket.flush()
    qtbot.waitUntil(lambda:scene._visibility_ack=='HIDDEN',timeout=10000)
    history=main.session.project.processing_history(entry.id)
    history.apply(lambda stack:stack.add('Gain',2));main.refresh()
    main.actions['scene3d'].trigger()
    qtbot.waitUntil(lambda:scene.job is None and scene._processing_update_snapshot is None and
        any(e.id==entry.id and e.processing is history.current for e in scene._snapshot_state[1][0]),timeout=60000)
    assert scene.process is process and process.processId()==pid and scene.ready
    assert 'updated with current processing' in main.statusBar().currentMessage()
    scene.stop();main._dirty=False;main.close()


@pytest.mark.skipif(not (__import__('os').environ.get('ECHODZPRO_TEST_3D') and
                         __import__('os').environ.get('ECHODZPRO_TEST_DICKSON_FOLDER')),
                    reason='Four real Dickson files and VTK required')
def test_reopen_four_real_dickson_profiles_after_bandpass(qtbot,tmp_path,monkeypatch):
    import hashlib,os
    from pathlib import Path
    from echodzpro.projects import Entry,Project
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    folder=Path(os.environ['ECHODZPRO_TEST_DICKSON_FOLDER'])
    paths=[folder/name for name in (
        'Dickson_2018-11-21_18-36-55to18-53-42_merged_cut2.txt',
        'Dickson_2018-11-21_18-53-42to19-10-26_merged_cut2.txt',
        'Dickson2018-11-21_17-29-46to18-20-09_cut2.txt',
        'Dickson201811_trz_2018-11-16_20-19-47_merged_interval.txt')]
    def digest(path):
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=[digest(p) for p in paths]
    entries=[Entry.create(p.name,p,read_bubbles_txt(p,cache_directory=tmp_path).profile) for p in paths]
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    main=MainWindow();qtbot.addWidget(main,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    main.track_plot.set_provider('none');main.attach_project(Project(entries));main.show()
    main.actions['scene3d'].trigger();scene=main._scene3d_process
    qtbot.waitUntil(lambda:scene.ready or (scene.job is None and scene.process is None),timeout=120000)
    assert scene.ready,main.statusBar().currentMessage()
    process=scene.process;pid=process.processId()
    scene.socket.write(b'HIDE\n');scene.socket.flush()
    qtbot.waitUntil(lambda:scene._visibility_ack=='HIDDEN',timeout=10000)
    histories=[main.session.project.processing_history(e.id) for e in entries]
    for history in histories:history.apply(lambda stack:stack.add('FFT Band-pass',(100,700,20)))
    main.refresh();main.actions['scene3d'].trigger()
    qtbot.waitUntil(lambda:scene.job is None and scene._processing_update_snapshot is None and
        all(next(e for e in scene._snapshot_state[1][0] if e.id==entry.id).processing is history.current
            for entry,history in zip(entries,histories)),timeout=240000)
    assert scene.process is process and process.processId()==pid and scene.ready
    assert 'updated with current processing' in main.statusBar().currentMessage()
    scene.stop();main._dirty=False;main.close()
    assert [digest(p) for p in paths]==before


def test_processing_update_includes_styles_but_rejects_geometry_changes():
    first,_,_=example()
    second=replace(first,id='second')
    changed=replace(first,processing=first.processing.add('Offset',1))
    project=object()
    old_options={first.id:(1500,None,99,False,1800,('style',(-1,1))),
                 second.id:(1500,None,99,False,1800,('other',(-2,2)))}
    newer=dict(old_options); newer[first.id]=(1500,None,99,False,1800,('style',(-3,3)))
    old=(project,((first,second),{},None),old_options,{},())
    updated=(project,((changed,second),{},None),newer,{},())
    assert changed_processing(old,updated)==(first.id,)
    geometry=dict(newer);geometry[first.id]=(1450,None,99,False,1800,('style',(-3,3)))
    assert changed_processing(old,(project,updated[1],geometry,{},())) is None
    unrelated=dict(newer);unrelated[second.id]=(1500,None,99,False,1800,('other',(-5,5)))
    assert changed_processing(old,(project,updated[1],unrelated,{},()))==(first.id,second.id)
    assert changed_processing(old,(project,old[1],newer,{},()))==(first.id,)
