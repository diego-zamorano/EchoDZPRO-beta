import hashlib
import os
from pathlib import Path
import pytest
from PySide6.QtCore import QProcess


@pytest.mark.skipif(not (os.environ.get('ECHODZPRO_TEST_3D') and os.environ.get('ECHODZPRO_TEST_RSD')),
                    reason='Native VTK and real RSD not configured')
def test_real_sidevu_session_opens_3d_child(qtbot,tmp_path,monkeypatch):
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.scene3d.launch import _side_inputs, _side_style
    from echodzpro.scene3d.sidevu_reference_ui import SideVuReferenceDialog
    from PySide6.QtWidgets import QDialog
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest()
    project=import_rsd(path,cache_directory=tmp_path).project
    port=next(e for e in project.entries if e.profile.source.stream=='rsd:11:2')
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    monkeypatch.setattr(SideVuReferenceDialog,'exec',lambda self:QDialog.DialogCode.Accepted)
    window=MainWindow()
    qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    window.show();window.attach_project(project)
    index=window.channel_selector.findData(port.id)
    assert index>=0
    window.channel_selector.setCurrentIndex(index)
    assert window.session.active.id==port.id
    entries,refs,active=_side_inputs(window)
    assert active==port.id and {e.profile.source.stream for e in entries}=={'rsd:11:2','rsd:13:3'}
    assert all(refs[e.profile.source] for e in entries)
    style=_side_style(window)
    assert isinstance(style[0],str) and len(style[1])>=2 and style[2][0]<style[2][1]
    window.actions['scene3d'].trigger()
    controller=window._scene3d_process
    qtbot.waitUntil(lambda:controller.ready or (controller.job is None and controller.process is None),timeout=120000)
    assert controller.ready and controller.process.state()==QProcess.ProcessState.Running,window.statusBar().currentMessage()
    assert window.isEnabled()
    controller.stop()
    assert digest()==before
