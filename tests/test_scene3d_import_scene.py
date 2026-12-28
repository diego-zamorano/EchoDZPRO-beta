import json
import numpy as np
from zipfile import ZIP_DEFLATED,ZipFile
import pytest

pytest.importorskip('vtkmodules')
from echodzpro.scene3d.export_scene import export_scene
from echodzpro.scene3d.import_scene import load_scene
from test_scene3d_export_scene import layer


def test_import_scene_roundtrip_and_original_archive_unchanged(tmp_path):
    path=tmp_path/'scene.zip'
    export_scene([layer(),layer('sonar','acoustic range')],path,
                 horizontal_reference='local CRS',camera={'vertical_exaggeration':2})
    before=path.read_bytes();manifest,parts=load_scene(path)
    assert len(parts)==2 and parts[1][0]['vertical_reference']=='acoustic range'
    assert parts[0][1].GetPoint(1)==pytest.approx((3,4,-5))
    assert manifest['camera']['vertical_exaggeration']==2 and path.read_bytes()==before


def test_import_rejects_tamper_and_unexpected_entries(tmp_path):
    original=tmp_path/'source.zip';export_scene([layer()],original,horizontal_reference='local',camera={})
    with ZipFile(original) as z:members={n:z.read(n) for n in z.namelist()}
    for name in ('tamper','extra'):
        altered=dict(members)
        if name=='tamper':altered['layers/0001.vtp']+=b'bad'
        else:altered['../outside.txt']=b'bad'
        target=tmp_path/(name+'.zip')
        with ZipFile(target,'w',ZIP_DEFLATED) as z:
            for key,value in altered.items():z.writestr(key,value)
        with pytest.raises(ValueError):load_scene(target)
    assert not (tmp_path.parent/'outside.txt').exists()


def test_import_rejects_oversized_internal_vtk_array_before_read(tmp_path):
    import base64,hashlib,struct,re
    original=tmp_path/'source.zip';export_scene([layer()],original,horizontal_reference='local',camera={})
    with ZipFile(original) as z:members={n:z.read(n) for n in z.namelist()}
    contents=members['layers/0001.vtp']
    # A forged compressed-array header advertises a huge expansion even though
    # the enclosing ZIP and VTP are small.
    match=re.search(rb'format="binary">\s*([A-Za-z0-9+/=]{16})',contents)
    assert match
    old=match.group(1);new=base64.b64encode(struct.pack('<III',1000,10000000,1))
    contents=contents.replace(old,new,1);members['layers/0001.vtp']=contents
    manifest=json.loads(members['manifest.json']);manifest['layers'][0]['sha256']=hashlib.sha256(contents).hexdigest()
    members['manifest.json']=json.dumps(manifest).encode()
    target=tmp_path/'oversized.zip'
    with ZipFile(target,'w',ZIP_DEFLATED) as z:
        for key,value in members.items():z.writestr(key,value)
    with pytest.raises(ValueError,match='memory budget'):load_scene(target)


def test_import_cancellation_does_not_modify_archive(tmp_path):
    path=tmp_path/'scene.zip';export_scene([layer()],path,horizontal_reference='local',camera={})
    before=path.read_bytes();calls=[]
    def cancel():
        calls.append(1)
        if len(calls)==3:raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):load_scene(path,check=cancel)
    assert path.read_bytes()==before


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_reopen_exported_scene_preserves_visual_and_native_state(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox,QDoubleSpinBox,QPushButton
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window.findChild(QDoubleSpinBox,'verticalExaggeration3D').setValue(3.)
    window._scene_layers[0][0].setCheckState(0,Qt.CheckState.Unchecked)
    warnings=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    path=tmp_path/'scene.zip';window._start_scene_export(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert path.is_file() and not warnings
    window._start_scene_import(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings and len(window._archive_windows)==1
    archive=window._archive_windows[0];assert len(archive._archive_rows)==len(window._scene_layers)
    if hasattr(window._vtk_widget,'_capture_lock'):
        assert archive._vtk_widget._capture_lock is window._vtk_widget._capture_lock
    orientation=archive.findChild(QPushButton,'showOrientation3D')
    assert orientation.isChecked() and archive._orientation_marker.GetEnabled()
    orientation.click();assert not archive._orientation_marker.GetEnabled()
    orientation.click();assert archive._orientation_marker.GetEnabled()
    item,actor,_=archive._archive_rows[0]
    assert not actor.GetVisibility() and actor.GetUserMatrix().GetElement(2,2)==pytest.approx(3.)
    item.setCheckState(0,Qt.CheckState.Checked);assert actor.GetVisibility()
    item.setSelected(True);bounds=actor.GetBounds();archive.findChild(QPushButton,'focusSelection3D').click()
    np.testing.assert_allclose(archive._vtk_renderer.GetActiveCamera().GetFocalPoint(),
        [(bounds[i]+bounds[i+1])/2 for i in (0,2,4)],atol=1e-6)
    archive._archive_ve.setValue(1.)
    assert actor.GetUserMatrix().GetElement(2,2)==pytest.approx(1.)
    assert actor.GetMapper().GetInput().GetPoint(0)==window._scene_layers[0][1].GetMapper().GetInput().GetPoint(0)
    archive._camera_bookmarks.save('Archive view')
    archive._archive_ve.setValue(4.)
    archive._camera_bookmarks.recall('Archive view')
    assert archive._archive_ve.value()==1.
    item.setCheckState(0,Qt.CheckState.Unchecked)
    with pytest.raises(ValueError,match='Visible layers'):
        archive._camera_bookmarks.recall('Archive view')
    marker=archive._orientation_marker
    archive.close()
    assert not archive.isVisible() and marker.GetEnabled()
    archive.show()
    assert archive.isVisible() and marker.GetEnabled()
    archive._force_close=True
    archive.close()
    assert not marker.GetEnabled()
    window.close()


def test_open_archive_menu_available_without_project(qtbot,monkeypatch,tmp_path):
    from PySide6.QtWidgets import QFileDialog
    from echodzpro.ui.main import MainWindow
    import echodzpro.scene3d.launch as launch
    class Controller:
        def __init__(self,window):self.paths=[]
        def open_archive(self,path):self.paths.append(path)
        def stop(self):pass
    monkeypatch.setattr(launch,'SceneProcess',Controller)
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *args:(str(tmp_path/'scene.zip'),''))
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    assert window.session.active is None and window.actions['open_scene3d_archive'].isEnabled()
    window.actions['open_scene3d_archive'].trigger()
    assert window._scene3d_process.paths==[str(tmp_path/'scene.zip')]


@pytest.mark.skipif(not __import__('os').environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_standalone_archive_opens_in_isolated_process(qtbot,tmp_path,monkeypatch):
    import os,subprocess,sys
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:pytest.fail(v))
    path=tmp_path/'scene.zip';window._start_scene_export(str(path))
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    code='''
import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
app=QApplication([])
def close_view():
 for w in app.topLevelWidgets():
  if "3D scene snapshot" in w.windowTitle(): w.close()
timer=QTimer();timer.timeout.connect(close_view);timer.start(100)
from echodzpro.scene3d.archive_viewer import run_archive
sys.exit(run_archive(sys.argv[1]))
'''
    result=subprocess.run([sys.executable,'-c',code,str(path)],capture_output=True,text=True,timeout=30,env=os.environ.copy())
    assert result.returncode==0,result.stderr
    window.close()
