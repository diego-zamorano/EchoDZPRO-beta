"""Opt-in Esri request restricted to the approved Dickson seismic profile."""
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

pytestmark=pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and
                                    os.getenv('ECHODZPRO_TEST_DICKSON_ESRI') and
                                    os.getenv('ECHODZPRO_TEST_TXT')),
                             reason='Explicitly authorized Dickson Esri test not configured')


def test_real_dickson_track_and_esri_basemap(qtbot,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.projects import Entry
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene

    path=Path(os.environ['ECHODZPRO_TEST_TXT'])
    if path.name!='Dickson2018-11-21_17-29-46to18-20-09_cut2.txt':
        pytest.fail('This online test is restricted to the approved Dickson profile.')
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest()
    profile=read_bubbles_txt(path,cache_directory=tmp_path).profile
    entry=Entry.create('Dickson approved test',path,profile)
    payload=_payload([entry],{profile.source:'EPSG:4326'},entry.id,basemap_enabled=True)
    if not (-74.<payload['origin_lon']<-72. and -52.<payload['origin_lat']<-50.):
        pytest.fail('Navigation falls outside the approved Dickson area; no request was made.')
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    qtbot.waitUntil(lambda:window._basemap_job is None and any(
        row.parent().text(0)=='Basemap' for row,_,_ in window._scene_layers),timeout=45000)
    base=next(row for row in window._scene_layers if row[0].parent().text(0)=='Basemap')
    assert base[1].GetVisibility() and window._terrain_data is None
    assert 'not elevation' in base[0].toolTip(0)
    navigation=next(row for row in window._scene_layers if row[0].parent().text(0)=='Navigation')
    assert navigation[1].GetVisibility()
    x0,x1,y0,y1,_,_=base[1].assembly.GetBounds()
    track=np.asarray(payload['tracks'][0]['points'])
    assert np.all((track[:,0]>=x0)&(track[:,0]<=x1)&(track[:,1]>=y0)&(track[:,1]<=y1))
    textured=[p.GetMapper().GetInput() for p in base[1].parts if p.GetMapper().GetScalarVisibility()]
    assert textured
    rgba=vtk_to_numpy(textured[0].GetPointData().GetArray('ImageryRGBA'))
    assert np.unique(rgba[:,:3],axis=0).shape[0]>10
    warnings=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    path_out=tmp_path/'dickson_esri_3d.zip';window._start_scene_export(str(path_out))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=30000)
    assert not warnings and path_out.is_file()
    manifest,parts=load_scene(path_out)
    layers=[meta for meta,_ in parts if meta['group']=='Basemap']
    assert layers and all('Esri' in meta['attribution'] and 'relative' in meta['vertical_reference'].lower() for meta in layers)
    assert any(meta['visible'] for meta in layers)
    window.close();assert digest()==before
