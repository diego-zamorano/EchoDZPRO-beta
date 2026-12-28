import os
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_visible_zoom_requests_detail_and_ignores_stale_results(qtbot):
    from PySide6.QtCore import QTimer
    from echodzpro.scene3d.detail_tiles import prepare_detail_tile
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.camera_controls import view_curtain_face_on
    from test_scene3d_detail_tiles import source

    entry,_,_=source()
    scene=_payload([entry],{entry.profile.source:'EPSG:32718'},entry.id,
                   curtain_options={entry.id:(1500.,None,99.,False)})
    curtain=next(c for c in scene['curtains'] if c.get('detail_source'))
    track=next(t for t in scene['tracks'] if t['entry_id']==entry.id)
    window=create_window(validate_payload(scene));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    row,actor,_=next(r for r in window._scene_layers if r[0].parent().text(0)=='Seismic curtains')
    # Detail tests explicitly activate this profile; other profiles may default
    # to hidden in the 3D scene.
    from PySide6.QtCore import Qt
    row.setCheckState(0,Qt.CheckState.Checked)
    controller=window._detail_controller;requests=[];tiles=[]
    def send(request):
        requests.append(request)
        tile=prepare_detail_tile(entry,track,request,scale=curtain['texture']['scale'])
        tiles.append(tile)
        QTimer.singleShot(1,lambda:controller.receive('detail_tile',tile))
    controller.send=send
    assert view_curtain_face_on(window._vtk_renderer,window._vtk_widget.GetRenderWindow(),actor)
    window._vtk_renderer.GetActiveCamera().Dolly(4.)
    window._vtk_renderer.ResetCameraClippingRange();controller.invalidate()
    qtbot.waitUntil(lambda:bool(controller.overlays),timeout=15000)
    assert requests and controller.overlays[0].GetVisibility()
    assert controller.overlays[0].GetPickable()==0
    # Camera motion must not flash the coarse texture while a fresh detail
    # request is debounced or computed. Only one patch per actor is retained.
    previous=controller.overlays[0]
    window._vtk_renderer.GetActiveCamera().Azimuth(.5)
    assert controller.overlays==[previous]
    qtbot.waitUntil(lambda:len(requests)>=2 and controller.pending is None,timeout=15000)
    assert len(controller.overlays)==1
    assert controller.overlays[0] is not previous
    previous=controller.overlays[0]
    window._vtk_renderer.GetActiveCamera().Dolly(1.1)
    assert controller.overlays==[previous]  # abrupt zoom retains last valid patch
    # A geometry transform can never leave a stale copied patch in place.
    actor.SetPosition(actor.GetPosition()[0]+1.,*actor.GetPosition()[1:])
    window._vtk_renderer.GetActiveCamera().Azimuth(.2)
    assert not controller.overlays
    before=1
    controller.invalidate();assert not controller.overlays
    controller.receive('detail_tile',tiles[0]);assert not controller.overlays
    assert before==1
    window._force_close=True;window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_two_visible_profiles_receive_sequential_detail(qtbot):
    from dataclasses import replace
    from PySide6.QtCore import QTimer
    from echodzpro.scene3d.detail_tiles import prepare_detail_tile
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window,validate_payload
    from echodzpro.scene3d.camera_controls import view_curtain_face_on
    from test_scene3d_detail_tiles import source
    first,_,_=source();second=replace(first,id='second-profile')
    entries={entry.id:entry for entry in (first,second)}
    scene=_payload(list(entries.values()),{first.profile.source:'EPSG:32718'},first.id,
                   curtain_options={entry:(1500.,None,99.,False) for entry in entries})
    window=create_window(validate_payload(scene));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    from PySide6.QtCore import Qt
    for row,_,_ in window._scene_layers:
        if row.parent().text(0)=='Seismic curtains':row.setCheckState(0,Qt.CheckState.Checked)
    controller=window._detail_controller;sent=[]
    tracks={track['entry_id']:track for track in scene['tracks']}
    curtains={c['entry_id']:c for c in scene['curtains'] if c.get('detail_source')}
    def send(request):
        sent.append(request['entry_id']);entry=entries[request['entry_id']]
        tile=prepare_detail_tile(entry,tracks[entry.id],request,scale=curtains[entry.id]['texture']['scale'])
        QTimer.singleShot(1,lambda:controller.receive('detail_tile',tile))
    controller.send=send
    actor=next(a for row,a,_ in window._scene_layers if row.parent().text(0)=='Seismic curtains')
    assert view_curtain_face_on(window._vtk_renderer,window._vtk_widget.GetRenderWindow(),actor)
    window._vtk_renderer.GetActiveCamera().Dolly(4.);window._vtk_renderer.ResetCameraClippingRange()
    controller.invalidate();qtbot.waitUntil(lambda:len(controller.overlays)==2,timeout=15000)
    assert set(sent)==set(entries) and len(sent)==2
    window._force_close=True;window.close()

@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_detail_cache_has_hard_limit_and_replaces_same_source(monkeypatch):
    from types import SimpleNamespace
    import echodzpro.scene3d.detail_controller as module
    class Renderer:
        def __init__(self): self.items=[]
        def AddActor(self,a): self.items.append(a)
        def RemoveActor(self,a): self.items.remove(a)
    renderer=Renderer();context=SimpleNamespace(renderer=renderer,overlays=[],_overlay_sources={})
    monkeypatch.setattr(module,'_source_signature',lambda actor:id(actor))
    sources=[object() for _ in range(module.MAX_DETAIL_OVERLAYS+1)]
    overlays=[object() for _ in sources]
    for source,overlay in zip(sources,overlays):module.DetailController._install_overlay(context,source,overlay)
    assert len(context.overlays)==module.MAX_DETAIL_OVERLAYS
    assert len(context._overlay_sources)==module.MAX_DETAIL_OVERLAYS
    assert overlays[0] not in renderer.items
    replacement=object();module.DetailController._install_overlay(context,sources[-1],replacement)
    assert len(context.overlays)==module.MAX_DETAIL_OVERLAYS and replacement in renderer.items
    assert overlays[-1] not in renderer.items

@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_retained_patch_signature_detects_style_geometry_and_texture():
    from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper,vtkTexture
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    from echodzpro.scene3d.detail_controller import _source_signature
    actor=vtkActor();mapper=vtkPolyDataMapper();mesh=vtkPolyData();mapper.SetInputData(mesh)
    actor.SetMapper(mapper);texture=vtkTexture();actor.SetTexture(texture)
    first=_source_signature(actor);actor.SetPosition(1,0,0)
    assert _source_signature(actor)!=first
    first=_source_signature(actor);mesh.Modified();assert _source_signature(actor)!=first
    first=_source_signature(actor);texture.Modified();assert _source_signature(actor)!=first
    first=_source_signature(actor);actor.GetProperty().SetOpacity(.5);assert _source_signature(actor)!=first
    actor.SetVisibility(False);assert _source_signature(actor) is None
