"""Validate the full Dickson filtered 3D snapshot without modifying its source."""
import hashlib
import os
from dataclasses import replace
from pathlib import Path
import pytest


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_DICKSON_LONG')),
                    reason='Real long Dickson profile and native VTK required')
def test_full_filtered_dickson_curtain_is_present_and_visible(qtbot,monkeypatch):
    import numpy as np
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
    from echodzpro.processing import Stack
    from echodzpro.projects import Entry
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window,validate_payload
    path=Path(os.environ['ECHODZPRO_TEST_DICKSON_LONG'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();profile=read_bubbles_txt(path).profile
    assert profile.shape==(3920,6497)
    stack=Stack().add('FFT Band-pass',(100,700,20))
    entry=replace(Entry.create('dickson',path,profile),processing=stack)
    payload=_payload([entry],{profile.source:'EPSG:4326'},entry.id,
                     curtain_options={entry.id:(1500,None,99,False,2000)})
    from echodzpro.scene3d.terrain import Terrain
    import echodzpro.scene3d.basemap_plane as basemap
    def fake_basemap(scene,**kwargs):
        xy=np.asarray(scene.tracks[0].points)[:,:2]
        low=xy.min(axis=0)-200;high=xy.max(axis=0)+200
        v=np.array([[low[0],low[1],-.01],[high[0],low[1],-.01],
                    [low[0],high[1],-.01],[high[0],high[1],-.01]])
        return Terrain(v,np.array([[0,1,2],[1,3,2]]),'synthetic map','relative',(),(0,0)),np.full((4,4),255,dtype=np.uint8),np.ones(2,dtype=bool)
    monkeypatch.setattr(basemap,'prepare_basemap_plane',fake_basemap)
    payload['basemap_enabled']=True
    validate_payload(payload)
    assert {c['data_layer'] for c in payload['curtains']}=={'ORIGINAL','PROCESSED'}
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(lambda:any(r[0].parent().text(0)=='Basemap' for r in window._scene_layers),timeout=15000)
    base=next(r for r in window._scene_layers if r[0].parent().text(0)=='Basemap')
    assert base[2].value()==60
    base[1].SetVisibility(False)
    rows=[r for r in window._scene_layers if r[0].parent().text(0)=='Seismic curtains']
    processed=next(r for r in rows if window._scene_layer_metadata[id(r[0])].get('data_layer')=='PROCESSED')
    original=next(r for r in rows if window._scene_layer_metadata[id(r[0])].get('data_layer')=='ORIGINAL')
    assert processed[1].GetVisibility() and not original[1].GetVisibility()
    assert processed[1].GetMapper().GetInput().GetNumberOfPolys()>0
    render=window._vtk_widget.GetRenderWindow();render.Render()
    capture=vtkWindowToImageFilter();capture.SetInput(render);capture.ReadFrontBufferOff();capture.Update()
    with_profile=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    processed[1].SetVisibility(False);render.Render();capture.Modified();capture.Update()
    without_profile=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    assert np.count_nonzero(np.any(with_profile[:,:3]!=without_profile[:,:3],axis=1))>100
    # A relative basemap plane at zero time must not obscure the profile below it.
    base[1].SetVisibility(True);render.Render();capture.Modified();capture.Update()
    plane_only=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    processed[1].SetVisibility(True);render.Render();capture.Modified();capture.Update()
    plane_and_profile=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    assert np.count_nonzero(np.any(plane_and_profile[:,:3]!=plane_only[:,:3],axis=1))>100
    assert digest()==before
    window.close()


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_DICKSON_FOLDER')),
                    reason='Dickson survey folder and native VTK required')
def test_four_real_dickson_filtered_profiles_produce_curtains(qtbot,monkeypatch):
    import numpy as np
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
    from echodzpro.processing import Stack
    from echodzpro.projects import Entry
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.scene3d.launch import _payload
    folder=Path(os.environ['ECHODZPRO_TEST_DICKSON_FOLDER'])
    paths=[folder/name for name in (
        'Dickson_2018-11-21_18-36-55to18-53-42_merged_cut2.txt',
        'Dickson_2018-11-21_18-53-42to19-10-26_merged_cut2.txt',
        'Dickson2018-11-21_17-29-46to18-20-09_cut2.txt',
        'Dickson201811_trz_2018-11-16_20-19-47_merged_interval.txt')]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(p) for p in paths];entries=[]
    for index,path in enumerate(paths):
        profile=read_bubbles_txt(path).profile
        entries.append(replace(Entry.create(str(index),path,profile),
                               processing=Stack().add('FFT Band-pass',(100,700,20))))
    options={entry.id:(1500,None,99,False,2000) for entry in entries}
    payload=_payload(entries,{e.profile.source:'EPSG:4326' for e in entries},'2',curtain_options=options)
    assert {c['entry_id'] for c in payload['curtains'] if c['data_layer']=='PROCESSED'}==set(options),payload['description']
    assert all(c['faces'] for c in payload['curtains'])
    from echodzpro.scene3d.terrain import Terrain
    import echodzpro.scene3d.basemap_plane as basemap
    def fake_basemap(scene,**kwargs):
        xy=np.concatenate([track.points[:,:2] for track in scene.tracks])
        low=xy.min(axis=0)-200;high=xy.max(axis=0)+200
        v=np.array([[low[0],low[1],-.01],[high[0],low[1],-.01],
                    [low[0],high[1],-.01],[high[0],high[1],-.01]])
        return Terrain(v,np.array([[0,1,2],[1,3,2]]),'synthetic map','relative',(),(0,0)),np.full((4,4),255,dtype=np.uint8),np.ones(2,dtype=bool)
    monkeypatch.setattr(basemap,'prepare_basemap_plane',fake_basemap);payload['basemap_enabled']=True
    from echodzpro.scene3d.worker import create_window
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(lambda:any(r[0].parent().text(0)=='Basemap' for r in window._scene_layers),timeout=15000)
    assert next(r for r in window._scene_layers if r[0].parent().text(0)=='Basemap')[2].value()==60
    rows=[r for r in window._scene_layers if r[0].parent().text(0)=='Seismic curtains' and
          window._scene_layer_metadata[id(r[0])].get('data_layer')=='PROCESSED']
    assert len(rows)==4 and all(r[1].GetVisibility() for r in rows)
    render=window._vtk_widget.GetRenderWindow();render.Render()
    capture=vtkWindowToImageFilter();capture.SetInput(render);capture.ReadFrontBufferOff();capture.Update()
    full=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    for _,actor,_ in rows:actor.SetVisibility(False)
    render.Render();capture.Modified();capture.Update()
    no_profiles=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    assert np.count_nonzero(np.any(full[:,:3]!=no_profiles[:,:3],axis=1))>100
    window.close()
    assert [digest(p) for p in paths]==before
