import os
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_stale_notice_is_visible_and_in_exported_image(qtbot,tmp_path,monkeypatch):
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QFileDialog,QLabel,QMessageBox,QPushButton
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    banner=window.findChild(QLabel,'sceneSnapshotStale3D')
    assert banner is not None and not banner.isVisible()
    camera=window._vtk_renderer.GetActiveCamera();before=(camera.GetPosition(),camera.GetFocalPoint())
    window._set_snapshot_stale(True)
    assert banner.isVisible() and 'changed' in banner.text()
    path=tmp_path/'stale.png'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(path),'PNG image (*.png)'))
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(args[-1]))
    menu=window.findChild(QPushButton,'exportScene3D').menu()
    next(a for a in menu.actions() if a.text()=='Image PNG…').trigger()
    assert '2D project changed' in QImage(str(path)).text('Description')
    assert (camera.GetPosition(),camera.GetFocalPoint())==before
    window._set_snapshot_stale(False);assert not banner.isVisible()
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_project_edit_marks_connected_snapshot_stale(qtbot):
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.open_demo();window.actions['scene3d'].trigger();controller=window._scene3d_process
    qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=30000)
    assert controller.ready,window.statusBar().currentMessage()
    qtbot.waitUntil(lambda:controller._snapshot_ack is False,timeout=10000)
    first=window.session.active
    second=next(entry for entry in window.session.entries if entry.id in controller._scene_entries and entry.id!=first.id)
    window.session.select(second.id);window.refresh()
    qtbot.waitUntil(lambda:controller._active_ack==second.id,timeout=10000)
    assert controller._snapshot_ack is False
    window.actions['add'].trigger()
    qtbot.waitUntil(lambda:controller._snapshot_ack is True,timeout=10000)
    assert controller.process is not None and window.isEnabled()
    window.actions['undo'].trigger()
    qtbot.waitUntil(lambda:controller._snapshot_ack is False,timeout=10000)
    controller.stop();window._dirty=False;window.close()
