"""Exercise native interprocess detail requests using an actual Dickson profile."""
import hashlib
import json
import os
from pathlib import Path
import numpy as np
import pytest


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_DICKSON_LONG')),
                    reason='Real Dickson profile and native VTK required')
def test_real_processed_profile_requests_zoom_detail_from_connected_viewer(qtbot,tmp_path,monkeypatch):
    from echodzpro.projects import Entry,Project
    from echodzpro.processing import Stack
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    path=Path(os.environ['ECHODZPRO_TEST_DICKSON_LONG'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();profile=read_bubbles_txt(path,cache_directory=tmp_path).profile
    entry=Entry.create(path.name,path,profile)
    main=MainWindow();qtbot.addWidget(main,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    main.track_plot.set_provider('none');main.attach_project(Project([entry]));main.show()
    main.session.project.processing_history(entry.id).apply(lambda stack:stack.add('FFT Band-pass',(100,700,20)))
    main.refresh();main.actions['scene3d'].trigger();scene=main._scene3d_process
    try:
        qtbot.waitUntil(lambda:scene.ready or (scene.job is None and scene.process is None),timeout=120000)
        assert scene.ready,main.statusBar().currentMessage()
        curtain=next(c for c in scene._cursor_scene['curtains'] if c.get('data_layer')=='PROCESSED')
        assert 'detail_source' in curtain and 'texture' in curtain
        vertices=np.asarray(curtain['vertices']);faces=np.asarray(curtain['faces'])
        triangle=vertices[faces[len(faces)//2]];center=triangle.mean(axis=0)
        normal=np.cross(triangle[1]-triangle[0],triangle[2]-triangle[0]);normal/=np.linalg.norm(normal)
        camera={'position':(center+normal*100.).tolist(),'focal_point':center.tolist(),
                'view_up':[0.,0.,1.],'parallel':True,'parallel_scale':3.,'view_angle':30.,'exaggeration':1.}
        scene.socket.write(json.dumps({'type':'camera','value':camera},separators=(',',':')).encode()+b'\n');scene.socket.flush()
        qtbot.waitUntil(lambda:bool(getattr(scene,'_detail_applied',None)) or not scene.ready,timeout=90000)
        assert scene.ready and scene._detail_applied
    finally:
        scene.stop();main._dirty=False;main.close()
    assert digest()==before


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_DICKSON_LONG')),
                    reason='Real Dickson profile and native VTK required')
def test_real_zoom_overlay_changes_visible_pixels_without_changing_source(qtbot,tmp_path):
    from dataclasses import replace
    from PySide6.QtCore import QTimer
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from vtkmodules.vtkRenderingCore import vtkWindowToImageFilter
    from echodzpro.projects import Entry
    from echodzpro.processing import Stack
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.scene3d.detail_tiles import prepare_detail_tile
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window,validate_payload
    path=Path(os.environ['ECHODZPRO_TEST_DICKSON_LONG'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();profile=read_bubbles_txt(path,cache_directory=tmp_path).profile
    entry=replace(Entry.create(path.name,path,profile),processing=Stack().add('FFT Band-pass',(100,700,20)))
    scene=_payload([entry],{profile.source:'EPSG:4326'},entry.id,
                   curtain_options={entry.id:(1500.,None,99.,False,2000)})
    curtain=next(c for c in scene['curtains'] if c['data_layer']=='PROCESSED')
    track=next(t for t in scene['tracks'] if t['entry_id']==entry.id)
    window=create_window(validate_payload(scene));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    controller=window._detail_controller;tiles=[]
    def send(request):
        tile=prepare_detail_tile(entry,track,request,scale=curtain['texture']['scale']);tiles.append(tile)
        QTimer.singleShot(1,lambda:controller.receive('detail_tile',tile))
    vertices=np.asarray(curtain['vertices']);faces=np.asarray(curtain['faces'])
    triangle=vertices[faces[len(faces)//2]];center=triangle.mean(axis=0)
    normal=np.cross(triangle[1]-triangle[0],triangle[2]-triangle[0]);normal/=np.linalg.norm(normal)
    camera=window._vtk_renderer.GetActiveCamera();camera.SetFocalPoint(*center)
    camera.SetPosition(*(center+normal*100));camera.SetViewUp(0,0,1);camera.ParallelProjectionOn();camera.SetParallelScale(3.)
    window._vtk_renderer.ResetCameraClippingRange();render=window._vtk_widget.GetRenderWindow();render.Render()
    capture=vtkWindowToImageFilter();capture.SetInput(render);capture.ReadFrontBufferOff();capture.Update()
    overview=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    controller.send=send;controller.invalidate();qtbot.waitUntil(lambda:bool(controller.overlays),timeout=30000)
    render.Render();capture.Modified();capture.Update()
    detail=vtk_to_numpy(capture.GetOutput().GetPointData().GetScalars()).copy()
    assert np.count_nonzero(np.any(overview[:,:3]!=detail[:,:3],axis=1))>100
    assert tiles and tiles[0]['layer']=='PROCESSED' and digest()==before
    window._force_close=True;window.close()
