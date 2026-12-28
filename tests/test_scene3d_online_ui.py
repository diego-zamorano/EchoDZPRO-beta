import os

import numpy as np
import pytest
from PySide6.QtWidgets import QLabel, QMessageBox, QPushButton


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'), reason='Native VTK test not requested')
def test_online_dem_requires_user_acceptance_and_keeps_vertical_reference(qtbot, monkeypatch):
    from echodzpro.scene3d.terrain import Terrain
    import echodzpro.scene3d.terrain_online as online
    import echodzpro.scene3d.esri_tiles as esri
    from echodzpro.scene3d.geometry import SceneError
    from echodzpro.scene3d.worker import create_window
    calls=[]
    def fake(scene, cache, *, token):
        token.check()
        calls.append(scene)
        return Terrain(np.array([[0.,0.,100.],[10.,0.,101.],[0.,10.,102.]]),
                       np.array([[0,1,2]]),'Copernicus DEM (EGM2008)',
                       'EGM2008 geoid (metres)',('Surface, not bathymetry.',),(0,0))
    monkeypatch.setattr(online,'prepare_online_terrain',fake)
    monkeypatch.setattr(esri,'fetch_mosaic',lambda *args,**kwargs: (_ for _ in ()).throw(SceneError('offline test')))
    payload={'version':1,'origin_lon':-75.,'origin_lat':-50.,
             'local_crs':'+proj=aeqd +lat_0=-50 +lon_0=-75 +datum=WGS84 +units=m +type=crs',
             'tracks':[{'name':'line','modality':'RSD','points':[[0,0,0],[10,0,0]],
                        'segments':[[0,2]],'active':True,'color':'#ffba08'}]}
    window=create_window(payload)
    qtbot.addWidget(window)
    window.show(); window._vtk_widget.Initialize()
    button=window.findChild(QPushButton,'onlineDem')
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.No)
    button.click()
    assert not calls and window._terrain_job is None
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    button.click()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert len(calls)==1 and window._terrain_data.vertical_reference.startswith('EGM2008')
    assert not window._scene_layers[0][1].GetVisibility()
    assert window._scene_layers[1][1].GetVisibility()
    def complete_mosaic(plan, **kwargs):
        return esri.TileMosaic(np.full((256,256,4),255,dtype=np.uint8),plan.bounds,(),plan.attribution)
    monkeypatch.setattr(esri,'fetch_mosaic',complete_mosaic)
    window.findChild(QPushButton,'esriImagery').click()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert window._terrain_satellite
    row,visual,_=window._scene_layers[1]
    assert '2 display refinements' in row.toolTip(0)
    assert sum(part.GetMapper().GetInput().GetNumberOfPolys() for part in visual.parts)==16
    assert len(window._terrain_data.faces)==1
    assert any('Esri' in label.text() and 'Copernicus' in label.text() for label in window.findChildren(QLabel))
    window._vtk_widget.close()
