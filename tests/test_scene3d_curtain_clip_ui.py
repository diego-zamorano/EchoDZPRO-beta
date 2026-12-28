import os
import pytest
from PySide6.QtWidgets import QDialog
from echodzpro.scene3d.curtain_clip_ui import CurtainClipDialog


def test_clip_dialog_requires_finite_ordered_native_limits(qtbot):
    dialog=CurtainClipDialog(-5.,0.,'relative frame');qtbot.addWidget(dialog)
    assert dialog.low.text()=='-5' and dialog.high.text()=='0'
    for low,high in (('bad','0'),('nan','1'),('2','1'),('1','1')):
        dialog.low.setText(low);dialog.high.setText(high);dialog.accept()
        assert dialog.result()!=QDialog.DialogCode.Accepted and dialog.interval is None
    dialog.low.setText('-3.25');dialog.high.setText('-0.5');dialog.accept()
    assert dialog.result()==QDialog.DialogCode.Accepted and dialog.interval==(-3.25,-.5)


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_clip_creates_reversible_layer_and_exports_provenance(qtbot,tmp_path,monkeypatch):
    import numpy as np
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox,QPushButton
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.worker import create_window
    from echodzpro.scene3d.import_scene import load_scene
    from test_scene3d_curtain_integration import scene_payload
    import echodzpro.scene3d.curtain_clip_ui as ui
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    original=next(row for row in window._scene_layers if row[0].parent().text(0)=='Seismic curtains')
    data=original[1].GetMapper().GetInput();before=vtk_to_numpy(data.GetPoints().GetData()).copy()
    class FakeDialog:
        def __init__(self,low,high,reference,parent):
            assert low<high and 'Relative' in reference;self.interval=(-4.,-1.)
        def exec(self):return QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui,'CurtainClipDialog',FakeDialog)
    warnings=[];monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    original[0].setSelected(True);window.findChild(QPushButton,'clipCurtain3D').click()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings
    clipped=next(row for row in window._scene_layers if ' — Z [' in row[0].text(0))
    assert clipped[1].GetVisibility() and not original[1].GetVisibility()
    assert clipped[1].GetMapper().GetScalarRange()==original[1].GetMapper().GetScalarRange()
    assert clipped[1].GetMapper().GetLookupTable()==original[1].GetMapper().GetLookupTable()
    output=clipped[1].GetMapper().GetInput();xyz=vtk_to_numpy(output.GetPoints().GetData())
    assert xyz[:,2].min()>=-4.000001 and xyz[:,2].max()<=-.999999
    assert output.GetPointData().GetArray('Source trace index') is None
    assert 'interpolated' in clipped[0].toolTip(0)
    frame=window._measurement_frame_for(clipped[1]);assert 'display clip' in frame['provenance']
    assert all(actor is not clipped[1] for actor,*_ in window._profile_selection_tool.actors())
    target=tmp_path/'clipped_scene.zip';window._start_scene_export(str(target))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings and target.is_file()
    _,parts=load_scene(target)
    saved=[(m,d) for m,d in parts if ' — Z [' in m['name']]
    assert len(saved)==1 and 'edge geometry interpolated' in saved[0][0]['provenance']
    assert saved[0][1].GetPointData().GetArray('Source trace index') is None
    np.testing.assert_array_equal(vtk_to_numpy(data.GetPoints().GetData()),before)
    original[0].setCheckState(0,Qt.CheckState.Checked)
    assert original[1].GetVisibility()
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_closing_waits_for_clipping_cancellation(qtbot,monkeypatch):
    from threading import Event
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    import echodzpro.scene3d.curtain_clip as module
    entered,release=Event(),Event()
    def slow(data,low,high,check=None):
        entered.set();assert release.wait(5);check()
    monkeypatch.setattr(module,'clip_curtain',slow)
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    original=next(row for row in window._scene_layers if row[0].parent().text(0)=='Seismic curtains')
    window._start_curtain_clip(original[0],(-4.,-1.))
    assert entered.wait(5);window.close();assert window.isVisible() and window._close_when_ready
    release.set();qtbot.waitUntil(lambda:window._terrain_job is None and not window.isVisible(),timeout=10000)
    assert not any(' — Z [' in row[0].text(0) for row in window._scene_layers)


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_clip_native_z_preserves_explicit_placement_and_exaggeration(qtbot,monkeypatch):
    import numpy as np
    from PySide6.QtWidgets import QDoubleSpinBox,QMessageBox
    from echodzpro.scene3d.terrain import Terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.vertical import place_navigation
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    original=next(row for row in window._scene_layers if row[0].parent().text(0)=='Seismic curtains')
    terrain=Terrain(np.array([[0.,0.,100.],[1.,0.,100.],[0.,1.,100.]]),
                    np.array([[0,1,2]]),'Synthetic DEM','EGM2008',(),(0,0))
    window._install_terrain(terrain,build_terrain_actors(terrain),False)
    placement=place_navigation(np.zeros((1,3)),elevation_m=120.,navigation_datum='EGM2008',
                               terrain_datum='EGM2008',provenance='synthetic test')
    window._apply_vertical_placement(placement)
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(2.)
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    window._start_curtain_clip(original[0],(-4.,-1.))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings
    clipped=next(row for row in window._scene_layers if ' — Z [' in row[0].text(0))
    assert clipped[1].GetPosition()==original[1].GetPosition()==(0.,0.,240.)
    assert clipped[1].GetScale()==original[1].GetScale()==(1.,1.,2.)
    assert clipped[1].GetBounds()[4:6]==pytest.approx((232.,238.))
    assert 'EGM2008' in window._measurement_frame_for(clipped[1])['vertical_reference']
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
@pytest.mark.parametrize('kind',['gpr','airborne'])
def test_radar_clip_retains_instrument_reference(qtbot,monkeypatch,kind):
    import numpy as np
    from PySide6.QtWidgets import QMessageBox
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.scene3d.worker import create_window
    if kind=='gpr':
        from test_scene3d_gpr_integration import payload
        scene=payload();group='Radar instrument-relative'
    else:
        from test_scene3d_airborne_integration import payload
        scene=payload();group='Airborne instrument-relative'
    window=create_window(scene);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    original=next(row for row in window._scene_layers if row[0].parent().text(0)==group)
    data=original[1].GetMapper().GetInput();points=vtk_to_numpy(data.GetPoints().GetData()).copy()
    indices=vtk_to_numpy(data.GetPolys().GetConnectivityArray());lo,hi=np.min(points[indices,2]),np.max(points[indices,2])
    limits=(float(lo+.25*(hi-lo)),float(hi-.25*(hi-lo)))
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    window._start_curtain_clip(original[0],limits)
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings
    clipped=next(row for row in window._scene_layers if ' — Z [' in row[0].text(0))
    xyz=vtk_to_numpy(clipped[1].GetMapper().GetInput().GetPoints().GetData())
    assert xyz[:,2].min()>=limits[0]-1e-6 and xyz[:,2].max()<=limits[1]+1e-6
    assert 'not physical depth' in clipped[0].toolTip(0)
    assert clipped[1].GetVisibility() and not original[1].GetVisibility()
    np.testing.assert_array_equal(vtk_to_numpy(data.GetPoints().GetData()),points)
    window.close()


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_RSD')),
                    reason='Native VTK and real RSD required')
def test_real_sonar_clip_preserves_acoustic_reference(qtbot,tmp_path,monkeypatch):
    import hashlib
    from pathlib import Path
    import numpy as np
    from PySide6.QtWidgets import QMessageBox
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.domain.profile import Modality
    from echodzpro.projects import Entry
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    from echodzpro.ui.palettes import palette,RSD_DEFAULT
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    original=next(e.profile for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    profile=original.take_traces(np.arange(min(32,original.shape[1])));entry=Entry.create('sonar',path,profile)
    style=(RSD_DEFAULT,palette(RSD_DEFAULT,False).tolist(),None,0.,1.)
    scene=_payload([entry],{profile.source:'EPSG:4326'},entry.id,basemap_enabled=False,sonar_options={entry.id:style})
    window=create_window(scene);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    source=next(row for row in window._scene_layers if row[0].parent().text(0)=='Sonar acoustic range')
    data=source[1].GetMapper().GetInput();points=vtk_to_numpy(data.GetPoints().GetData()).copy()
    indices=vtk_to_numpy(data.GetPolys().GetConnectivityArray());lo,hi=np.min(points[indices,2]),np.max(points[indices,2])
    limits=(float(lo+.25*(hi-lo)),float(hi-.25*(hi-lo)))
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    window._start_curtain_clip(source[0],limits)
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=30000)
    assert not warnings
    clipped=next(row for row in window._scene_layers if ' — Z [' in row[0].text(0))
    assert 'not physical depth' in clipped[0].toolTip(0)
    assert clipped[1].GetMapper().GetScalarRange()==source[1].GetMapper().GetScalarRange()
    np.testing.assert_array_equal(vtk_to_numpy(data.GetPoints().GetData()),points)
    window.close();assert digest()==before


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_TXT')),
                    reason='Native VTK and real seismic TXT required')
def test_real_seismic_clip_keeps_original_and_source_hash(qtbot,tmp_path,monkeypatch):
    import hashlib
    from pathlib import Path
    import numpy as np
    from PySide6.QtWidgets import QMessageBox
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.projects import Entry
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window
    path=Path(os.environ['ECHODZPRO_TEST_TXT'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();profile=read_bubbles_txt(path,cache_directory=tmp_path).profile
    profile=profile.take_traces(np.arange(min(32,profile.shape[1])))
    entry=Entry.create('real seismic test',path,profile)
    payload=_payload([entry],{profile.source:'EPSG:4326'},entry.id,
                     basemap_enabled=False,curtain_options={entry.id:(1500.,None,99.,False)})
    window=create_window(payload);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    original=next(row for row in window._scene_layers if row[0].parent().text(0)=='Seismic curtains')
    data=original[1].GetMapper().GetInput();points=vtk_to_numpy(data.GetPoints().GetData()).copy()
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    window._start_curtain_clip(original[0],(-30.,-10.))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=30000)
    assert not warnings
    clipped=next(row for row in window._scene_layers if ' — Z [' in row[0].text(0))
    result=vtk_to_numpy(clipped[1].GetMapper().GetInput().GetPoints().GetData())
    assert result[:,2].min()>=-30.00001 and result[:,2].max()<=-9.99999
    np.testing.assert_array_equal(vtk_to_numpy(data.GetPoints().GetData()),points)
    window.close();assert digest()==before
