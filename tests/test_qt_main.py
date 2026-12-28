"""Main-window tests; not counted as passed if Qt is unavailable."""
import pytest
pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("pytestqt")
from PySide6.QtCore import Qt
from echodzpro.ui.main import MainWindow
from echodzpro.ui.demo import demo_project
from echodzpro.projects import Project

@pytest.fixture
def window(qtbot):
    w=MainWindow()
    qtbot.addWidget(w, before_close_func=lambda widget: setattr(widget, "_dirty", False))
    w.show()
    qtbot.waitUntil(w.isVisible)
    yield w
    # pytest-qt invokes before_close_func before its own teardown close.

def test_empty(window):
    assert window.profiles.count()==0
    assert not window.actions["add"].isEnabled()
    assert not window.windowIcon().isNull()


def test_wrong_profile_picking_explains_mismatch_without_mutation(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from echodzpro.picking.files import save_picking
    project,metadata=demo_project()
    window.attach_project(Project(project.entries[:2]),metadata=metadata[:2],demo=True)
    active=window.session.active
    path=tmp_path/'same-name.epick'
    save_picking(project.entries[1].catalog,path)
    before=active.catalog
    messages=[]
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *args:(str(path),''))
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,message:messages.append(message))
    window.load_picking()
    assert window.session.active.catalog is before
    assert len(messages)==1 and active.path.name in messages[0]
    assert 'file names alone' in messages[0]

def test_dynamic(window):
    p,m=demo_project()
    window.attach_project(Project(p.entries[:2]),metadata=m[:2],demo=True)
    assert window.profiles.count()==2
    assert "50 kHz" in window.profiles.item(0).text()
    assert "200 kHz" in window.profiles.item(1).text()
    window.profiles.setCurrentRow(1)
    assert window.session.active.id=="1"

def test_sidevu(window):
    window.open_demo()
    window.profiles.setCurrentRow(3)
    assert not window.actions["add"].isEnabled()
    assert window.horizons.count()==0
    assert not window.plot.getViewBox().state["yInverted"]
    window.profiles.setCurrentRow(0)
    assert window.actions["add"].isEnabled()
    assert window.plot.getViewBox().state["yInverted"]

def test_undo_redo(window,qtbot):
    window.open_demo()
    window.actions["add"].trigger()
    assert window.horizons.count()==2
    window.activateWindow()
    window.profiles.setFocus()
    qtbot.keyClick(window,Qt.Key.Key_Z,modifier=Qt.KeyboardModifier.ControlModifier)
    qtbot.waitUntil(lambda:window.horizons.count()==1)
    qtbot.keyClick(window,Qt.Key.Key_Z,modifier=Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier)
    qtbot.waitUntil(lambda:window.horizons.count()==2)

def test_protected(window):
    window.open_demo()
    assert not window.actions["delete"].isEnabled()
    window.actions["add"].trigger()
    window.actions["lock"].trigger()
    assert not window.actions["delete"].isEnabled()
    window.actions["lock"].trigger()
    assert window.actions["delete"].isEnabled()

def test_preflight(window,tmp_path):
    p=tmp_path/"profile.txt"
    p.write_bytes(b"SAMPLERATE 8000\nTRAZA 0x00000000\n")
    window.session.inspect([p])
    window.refresh()
    assert window.profiles.count()==0 and window.inspection.count()==1
    assert "not decoded" in window.inspection.item(0).text()

def test_render_and_close(window,qtbot):
    window.open_demo()
    qtbot.wait(100)
    assert not window.plot.grab().isNull()
    assert window.image.image.shape[0]==64 and 0 < window.image.image.shape[1] <= 128
    assert window.close()
    assert not window.isVisible()

def test_main_process_closes():
    import os,sys,subprocess
    from pathlib import Path
    launcher=Path(__file__).resolve().parents[1]/"EchoDZPRO.py"
    r=subprocess.run([sys.executable,str(launcher),"--smoke-gui"],env=dict(os.environ),capture_output=True,text=True,timeout=20)
    assert r.returncode==0,r.stderr
    assert "GUI smoke OK" in r.stdout

def test_scientific_axes_and_stretch(window,qtbot):
    window.open_demo()
    window.actions["reset_view"].trigger()
    assert window.plot.display_geometry.y.label=="Depth (m)"
    x0,y0=window.plot.getViewBox().viewRange()
    window.actions["stretch_h"].trigger()
    qtbot.waitUntil(lambda:window.plot.getViewBox().viewRange()[0][1]-window.plot.getViewBox().viewRange()[0][0] < x0[1]-x0[0])
    x1,y1=window.plot.getViewBox().viewRange()
    assert y1==pytest.approx(y0)
    window.actions["stretch_v"].trigger()
    qtbot.waitUntil(lambda:window.plot.getViewBox().viewRange()[1][1]-window.plot.getViewBox().viewRange()[1][0] < y0[1]-y0[0])
    window.actions["reset_view"].trigger()
    assert window.plot.getViewBox().viewRange()[0]==pytest.approx(x0)
    window.profiles.setCurrentRow(4)
    assert window.plot.display_geometry.y.label=="TWT (ms)"

def test_viewport_per_channel_and_arrows(window,qtbot):
    window.open_demo()
    window.actions["stretch_h"].trigger()
    window.plot.setFocus()
    old=window.plot.getViewBox().viewRange()[0]
    qtbot.keyClick(window.plot,Qt.Key.Key_Right)
    new=window.plot.getViewBox().viewRange()[0]
    assert new[0]>old[0]
    window.profiles.setCurrentRow(1)
    window.profiles.setCurrentRow(0)
    assert window.plot.getViewBox().viewRange()[0]==pytest.approx(new)
    window.clear_session()
    qtbot.wait(60)
    assert window.plot.profile is None and not window.plot._timer.isActive()

def test_viewer_wheel(window,qtbot):
    from PySide6.QtCore import QPoint, QPointF
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    window.open_demo()
    viewport=window.plot.viewport()
    pos=window.plot.mapFromScene(window.plot.getViewBox().sceneBoundingRect().center())
    before=window.plot.getViewBox().viewRange()[0]
    event=QWheelEvent(QPointF(pos),QPointF(viewport.mapToGlobal(pos)),QPoint(),QPoint(0,120),
                      Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.NoScrollPhase,False)
    QApplication.sendEvent(viewport,event)
    qtbot.waitUntil(lambda:window.plot.getViewBox().viewRange()[0][1]-window.plot.getViewBox().viewRange()[0][0]<before[1]-before[0])

def test_dirty_close_cancel_and_discard(window,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    window.open_demo()
    window.actions["add"].trigger()
    assert window._dirty
    calls=[]
    def answer(*args):
        calls.append(args)
        return QMessageBox.StandardButton.Cancel
    monkeypatch.setattr(QMessageBox,"question",answer)
    assert not window.close()
    assert window.isVisible() and window.horizons.count()==2
    monkeypatch.setattr(QMessageBox,"question",lambda *args: QMessageBox.StandardButton.Discard)
    assert window.close()
    assert not window.isVisible() and len(calls)==1


def test_compact_selectors(window):
    assert not window.dock_profiles.isVisible()
    assert not window.dock_picking.isVisible()
    window.open_demo()
    assert window.channel_selector.count()==5
    window.channel_selector.setCurrentIndex(1)
    assert window.session.active.id=="1"
    assert window.profiles.currentRow()==1
    window.actions["add"].trigger()
    assert window.horizon_selector.count()==2
    window.horizon_selector.setCurrentIndex(0)
    assert window.session.selected_horizon.label=="P1"
    window.channel_selector.setCurrentIndex(3)
    assert not window.picking_group.isEnabled()
    assert window.horizon_selector.count()==0

def test_along_track_slider_qt(window):
    window.open_demo()
    window.actions["reset_view"].trigger()
    assert not window.trace_slider.isEnabled()
    window.actions["stretch_h"].trigger()
    assert window.trace_slider.isEnabled()
    window.trace_slider.setValue(1000)
    assert window.plot.getViewBox().viewRange()[0][1]==pytest.approx(window.plot.display_geometry.x.bounds[1])
    window.channel_selector.setCurrentIndex(3)
    window.actions["stretch_v"].trigger()
    window.trace_slider.setValue(0)
    assert window.plot.getViewBox().viewRange()[1][0]==pytest.approx(window.plot.display_geometry.y.bounds[0])

def test_planned_tools_disabled(window):
    from PySide6.QtGui import QAction
    window.open_demo()
    for key in ("cut","merge"):
        a=window.findChild(QAction,key+"Action")
        assert a is not None and not a.isEnabled()
    assert window.findChild(QAction,"flipPlannedAction") is None
    assert window.findChild(QAction,"erasePlannedAction") is None
    assert not window.actions["add"].icon().isNull()

def test_processing_panel(window):
    import numpy as np
    window.open_demo()
    panel=window.processing_panel
    assert not panel.buttons["delete"].isEnabled()
    before=window.plot.frame.data.copy()
    panel.command(lambda s:s.add("Gain",2))
    assert window.processing.count()==2
    np.testing.assert_allclose(window.plot.frame.data,before*2)
    from PySide6.QtWidgets import QToolButton
    window.processing.setCurrentRow(0)
    row=window.processing.itemWidget(window.processing.item(0))
    row.findChild(QToolButton,"visibleLayerButton").click()
    np.testing.assert_allclose(window.plot.frame.data,before)
    window.actions["undo"].trigger()
    np.testing.assert_allclose(window.plot.frame.data,before*2)
    window.channel_selector.setCurrentIndex(1)
    assert window.processing.count()==1
    window.channel_selector.setCurrentIndex(0)
    assert window.processing.count()==2
    assert window._dirty

def test_native_track_demo(window):
    window.open_demo()
    assert window.track_plot.isVisible()
    assert "Local XY" in window.map_notice.text()
    assert not window.track_plot.projected and not window.track_plot.tiles.enabled


def test_close_releases_session_and_timer(window,qtbot):
    window.open_demo()
    window.actions["stretch_h"].trigger()
    assert window.plot.profile is not None
    assert window.close()
    qtbot.wait(70)
    assert window.session.project is None
    assert window.plot.profile is None and window.plot.frame is None
    assert not window.plot._timer.isActive()
    assert not window._viewports
    window.show()
    window.open_demo()
    assert window.plot.profile is not None


def test_traditional_import_dialog(window,tmp_path,monkeypatch):
    from test_rsd_index import write,record
    from test_rsd_decode import header,metadata
    from PySide6.QtWidgets import QFileDialog
    p=write(tmp_path,header()+record(extra=metadata())+record(21,1,extra=metadata()))
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(p)],""))
    window.open_rsd()
    assert window.channel_selector.count()==2
    assert all('kHz' not in window.channel_selector.itemText(i) for i in range(window.channel_selector.count()))
    assert window.frequency_label.text()=='200 kHz'
    window.channel_selector.setCurrentIndex(1)
    assert window.frequency_label.text()=='45–55 kHz'
    assert window.plot.display_geometry.y.label=="Acoustic range (m)"
    window.actions["palette_Amber"].trigger()
    window.actions["recorded_bottom"].setChecked(True)
    window.plot.show_recorded_bottom(True)
    assert window.plot.bottom_curve.xData is not None

def test_traditional_failed_import_keeps_session(window,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QFileDialog,QMessageBox
    window.open_demo()
    before=window.session.project
    p=tmp_path/"bad.rsd";p.write_bytes(b"broken")
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(p)],""))
    monkeypatch.setattr(QMessageBox,"warning",lambda *args:None)
    window.open_rsd()
    assert window.session.project is before


def test_mixed_clearvu_import(window,tmp_path,monkeypatch):
    from test_rsd_index import write,record
    from test_rsd_decode import header,metadata
    from PySide6.QtWidgets import QFileDialog,QMessageBox
    p=write(tmp_path,header()+record(20,1,extra=metadata())+
            record(21,4,extra=metadata())+record(11,2))
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(p)],""))
    def unexpected(*args): pytest.fail("Unexpected automatic summary dialog")
    monkeypatch.setattr(QMessageBox,"information",unexpected)
    window.open_rsd()
    assert window.channel_selector.count()==3
    assert [window.channel_selector.itemText(i).split(" — ")[0] for i in range(3)] == ["Traditional", "ClearVu", "SideVu"]
    assert window.channel_selector.currentIndex() == 0
    idx=next(i for i in range(3) if "ClearVu" in window.channel_selector.itemText(i))
    window.channel_selector.setCurrentIndex(idx)
    assert str(window.session.active.profile.modality)=="ClearVu"
    assert window.plot.display_geometry.y.label=="Acoustic range (m)"
    assert window.plot.getViewBox().state["yInverted"]
    assert 'kHz' not in window.channel_selector.currentText()
    assert window.frequency_label.text()=='45–55 kHz'
    assert "rsd:" not in window.channel_selector.currentText()
    assert "ClearVu" not in window.notice.text()
    assert "Full track" in window.nav_label.text()


def test_sidevu_real_import_and_overview(window,tmp_path,monkeypatch):
    from test_rsd_index import write,record,head
    from test_rsd_decode import metadata
    from PySide6.QtWidgets import QFileDialog
    from echodzpro.ui.qt_sidevu import SideVuOverview
    p=write(tmp_path,head()+record(11,2,width=3,extra=metadata())+
            record(13,3,width=3,extra=metadata()))
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(p)],""))
    window.open_rsd()
    assert window.channel_selector.count()==1
    assert window.channel_selector.currentText()=="SideVu"
    assert window.plot.pair is not None
    assert not window.picking_group.isEnabled()
    assert not window.plot.getViewBox().state["yInverted"]
    assert window.plot.display_geometry.x.label=="Signed slant range (m)"
    window.actions["individual_sidevu"].setChecked(True)
    window._set_individual_sidevu(True)
    assert window.channel_selector.count()==2 and window.plot.pair is None
    window.actions["individual_sidevu"].setChecked(False)
    window._set_individual_sidevu(False)
    assert window.channel_selector.count()==1 and window.plot.pair is not None
    called=[]
    monkeypatch.setattr(SideVuOverview,"exec",lambda self:called.append(self.windowTitle()))
    window.open_sidevu_overview()
    assert called==["SideVu — paired overview"]


def test_offline_recovery(window, tmp_path, monkeypatch):
    from PySide6.QtNetwork import QNetworkReply
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.ui.qt_tiles import TileLayer
    from test_rsd_project import files
    a,_ = files(tmp_path)
    monkeypatch.setattr(TileLayer,"schedule",lambda self,*args:None)
    window._import_transaction(str(a),"import")
    original = window.session.project
    track = window.track_plot.active_track
    assert track is not None
    layer = TileLayer(window.track_plot)
    events = []
    layer.unavailable.connect(events.append)
    class Offline:
        def error(self): return QNetworkReply.NetworkError.HostNotFoundError
        def deleteLater(self): pass
    key = (0,0,0)
    layer.enabled = True
    layer.wanted = {key}
    layer.pending[key] = Offline()
    layer.finished(key,layer.pending[key],layer.generation)
    assert events == [True] and not layer.pending
    layer.retry()
    assert not events[-1] and not layer.failed
    errors = []
    monkeypatch.setattr(QMessageBox,"warning",lambda w,t,m:errors.append(m))
    corrupt = tmp_path / "broken.echo"
    corrupt.write_bytes(b'{"format":"EchoDZPRO","schema":5,"active":"a","profiles":[null]}')
    window._import_transaction(str(corrupt),"reopen")
    assert errors and window.session.project is original
    assert window.track_plot.active_track is track


def test_recover_relocate_and_rollback(window, qtbot, tmp_path, monkeypatch):
    from test_rsd_project import files
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from echodzpro.projects import storage
    a,b = files(tmp_path)
    window.recovery.directory = tmp_path / "recovery"
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda w,t,m: errors.append(m))
    window._import_transaction([str(a),str(b)], "many")
    original = window.session.project
    assert window._dirty and not errors
    def autosave():
        window.recovery.save()
        qtbot.waitUntil(lambda: window.recovery.worker is None)
    autosave()
    copy = window.recovery.path
    before = copy.read_bytes()
    assert window._dirty
    with monkeypatch.context() as patch:
        def full(*args):
            raise OSError(28, "No space left on device")
        patch.setattr(storage.os,"fsync",full)
        autosave()
        assert "failed" in window.statusBar().currentMessage()
    assert copy.read_bytes() == before and not list(copy.parent.glob(".echo-*.tmp"))
    moved = a.rename(tmp_path / "moved.RSD")
    monkeypatch.setattr(window, "_confirm_discard", lambda: True)
    for replacement in ("",str(b),str(moved)):
        answers = iter([str(copy), replacement])
        monkeypatch.setattr(QFileDialog,"getOpenFileName", lambda *args:(next(answers),""))
        window.recover_project()
        if replacement != str(moved):
            assert window.session.project is original
    assert len(errors) == 1 and "SHA-256" in errors[0]
    assert window.session.project is not original and window._dirty
    assert moved in [e.path for e in window.session.project.entries]
    assert copy.read_bytes() == before


def test_multi_rsd_save_reopen_and_map(window,tmp_path,monkeypatch):
    from test_rsd_project import files
    from PySide6.QtWidgets import QFileDialog
    a,b=files(tmp_path)
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(a),str(b)],""))
    window.open_rsd()
    assert window.file_selector.count()==3 and window.channel_selector.count()==1
    assert window.track_plot.active_track is not None
    assert window.track_plot.rectangle.xData is not None
    assert window.actions["large_map"].isEnabled()
    window.open_large_map()
    assert window._large_map.isVisible() and not window._large_map.isModal()
    assert window._large_map.map.active_track is not None
    window._large_map.close()
    dest=tmp_path/"saved.echo"
    monkeypatch.setattr(QFileDialog,"getSaveFileName",lambda *args:(str(dest),""))
    window.save_rsd_project()
    assert dest.exists()
    window.clear_session()
    monkeypatch.setattr(QFileDialog,"getOpenFileName",lambda *args:(str(dest),""))
    window.open_rsd_project()
    assert window.file_selector.count()==3 and window.channel_selector.count()==1


def test_measurement_actions_and_cancel(window,qtbot):
    window.open_demo()
    assert window.actions["measure_ab"].isEnabled()
    assert window.actions["measure_depth"].isEnabled()
    assert not window.actions["measure_shadow"].isEnabled()
    window.actions["measure_depth"].trigger()
    result=window.plot.measurement.select(0,1.25)
    assert result.value_m==1.25
    assert window.plot.measurement.text.isVisible()
    window.actions["measure_ab"].trigger()
    window.plot.measurement.select(0,1.25)
    assert len(window.plot.measurement.points)==1
    qtbot.keyClick(window.plot,Qt.Key.Key_Escape)
    assert window.plot.measurement.mode is None
    assert not window.plot.measurement.line.isVisible()
    window.actions["measure_depth"].trigger()
    window.profiles.setCurrentRow(3)
    assert window.plot.measurement.mode is None
    assert not window.actions["measure_depth"].isEnabled()


def test_rsd_picking_manual_gap_and_smart(window,qtbot):
    from PySide6.QtCore import Qt
    window.open_demo()
    assert window.actions["pick_manual"].isEnabled()
    tool=window.plot.picking_tool
    window.actions["pick_manual"].trigger()
    tool.select(0,1.25)
    p=window.session.active.profile
    assert not window.session.active.catalog.get(1).picks
    assert tool.pending is not None
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    assert window.session.active.catalog.get(1).picks[p.key_at(0)].value==1.25
    assert 1 in tool.curves
    window.plot._set_range(((-.5, 10.), (0., 4.)))
    window.actions["pick_gap"].trigger();tool.select(0,1.25)
    assert not window.session.active.catalog.get(1).picks
    window.actions["undo"].trigger()
    assert window.session.active.catalog.get(1).picks
    window.actions["pick_smart"].trigger()
    tool.select(0,1.25);tool.select(5,1.5)
    assert tool.pending is None
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    qtbot.waitUntil(lambda:tool.pending is not None,timeout=10000)
    assert tool.pending is not None
    qtbot.keyClick(window.plot,Qt.Key.Key_Escape)
    assert tool.pending is None and len(window.session.active.catalog.get(1).picks)==1
    window.actions["pick_smart"].trigger()
    tool.select(0,1.25);tool.select(5,1.5)
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    qtbot.waitUntil(lambda:tool.pending is not None,timeout=10000)
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    assert window.session.active.catalog.get(1).picks[p.key_at(5)].value==1.5
    window.channel_selector.setCurrentIndex(3)
    assert not window.actions["pick_manual"].isEnabled()
    assert not window.actions["pick_smart"].isEnabled()
    assert not window.actions["pick_auto"].isEnabled()
    assert not tool.curves


def test_export_action(window):
    assert not window.actions['export'].isEnabled()
    window.open_demo()
    assert window.actions['export'].isEnabled()
    window.clear_session()
    assert not window.actions['export'].isEnabled()


def test_rsd_datum_settings(window,tmp_path,monkeypatch):
    from test_rsd_project import files
    from echodzpro.readers.rsd_project import import_many
    from PySide6.QtWidgets import QInputDialog
    assert not window.actions["settings"].isEnabled()
    project=import_many(files(tmp_path)).project
    window.attach_project(project)
    assert window.actions["settings"].isEnabled()
    assert window.plot.measurement.source_crs=="EPSG:4326"
    monkeypatch.setattr(QInputDialog,"getItem",lambda *a,**kw:(next(s for s in a[3] if "EPSG:4248" in s),True))
    window.actions["settings"].trigger()
    assert project.rsd_crs=="EPSG:4248" and window._dirty
    assert window.plot.measurement.source_crs=="EPSG:4248"
    assert "EPSG:4248" in window.map_notice.text()
    monkeypatch.setattr(QInputDialog,"getItem",lambda *a,**kw:("",False))
    window.actions["settings"].trigger()
    assert project.rsd_crs=="EPSG:4248"

def test_hotfix_ui(window):
    from PySide6.QtWidgets import QToolButton
    import numpy as np
    window.open_demo()
    assert window.findChild(QToolButton,"fileButton") is None
    assert window.findChild(QToolButton,"paletteButton").menu() is not None
    assert window.plot._palette=="Inferno"
    window.actions["palette_Blue"].trigger()
    assert window.plot._palette=="Blue"
    window.plot.move(zoom=(3,2))
    old=window.plot.getViewBox().viewRange()
    window.profiles.setCurrentRow(2)
    assert np.allclose(window.plot.getViewBox().viewRange(),old)
    window.profiles.setCurrentRow(0)
    assert np.allclose(window.plot.getViewBox().viewRange(),old)
    assert all(len(d.data)==0 for d in window.plot.picking_tool.dots.values())


def test_rsd_inferno_default_and_user_choice_per_channel(window,tmp_path,monkeypatch):
    from test_rsd_index import write,record
    from test_rsd_decode import header,metadata
    from PySide6.QtWidgets import QFileDialog
    path=write(tmp_path,header()+record(20,1,extra=metadata())+
               record(21,4,extra=metadata())+record(11,2)+record(13,3))
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(path)],""))
    window.open_rsd()
    indices={window.channel_selector.itemText(i).split(" — ")[0]:i
             for i in range(window.channel_selector.count())}
    assert set(indices)=={"Traditional","ClearVu","SideVu"}
    for name in ("Traditional","ClearVu","SideVu"):
        window.channel_selector.setCurrentIndex(indices[name])
        assert window.plot._palette=="Inferno"
    window.channel_selector.setCurrentIndex(indices["Traditional"])
    window.palette_control.combo.setCurrentText("Thermal")
    assert window.plot._palette=="Thermal"
    window.channel_selector.setCurrentIndex(indices["ClearVu"])
    assert window.plot._palette=="Inferno"
    window.channel_selector.setCurrentIndex(indices["Traditional"])
    assert window.plot._palette=="Thermal"


def test_palette_control_and_single_settings(window,qtbot):
    import numpy as np
    from PySide6.QtWidgets import QToolButton
    from echodzpro.ui.palettes import PALETTE_NAMES,palette
    window.open_demo()
    control=window.palette_control
    assert control.combo.count()==len(PALETTE_NAMES)
    assert control.auto.isChecked()
    original_levels = window.plot._levels
    control.brightness.setValue(25)
    assert window.plot._brightness == .25 and window.plot._levels != original_levels
    qtbot.mouseDClick(control.brightness, Qt.LeftButton)
    assert control.brightness.value() == 0 and window.plot._brightness == 0
    control.contrast.setValue(50)
    assert window.plot._contrast == 2
    qtbot.mouseDClick(control.contrast, Qt.LeftButton)
    assert control.contrast.value() == 0 and window.plot._contrast == 1
    assert all(not control.combo.itemIcon(i).isNull() for i in range(control.combo.count()))
    assert not any(b.defaultAction() is window.actions["settings"] for b in window.findChildren(QToolButton))
    control.combo.setCurrentText("Ocean")
    control.inverse.setChecked(True)
    assert window.plot._palette=="Ocean" and window.plot._palette_inverse
    np.testing.assert_array_equal(window.image.lut,palette("Ocean",True))
    window.profiles.setCurrentRow(3)
    assert not window.plot._palette_inverse and window.plot._palette=="Inferno"
    window.profiles.setCurrentRow(0)
    assert window.plot._palette_inverse and window.plot._palette=="Ocean"
    control.inverse.setChecked(False)
    np.testing.assert_array_equal(window.image.lut,palette("Ocean"))

def test_rsd_cross_orientation_record_window(window,tmp_path):
    import numpy as np
    from test_startup_palette_sync import acquisition
    from echodzpro.projects import Entry,Project
    from echodzpro.ui.paired import _record_axis
    profiles=acquisition(tmp_path)
    window.attach_project(Project([Entry.create(str(i),tmp_path/"sample.rsd",p) for i,p in enumerate(profiles)]))
    window.plot._set_range(((2.,5.5),(1.,4.)))
    before=window.plot.getViewBox().viewRange()
    a=_record_axis(profiles[0],window.plot.display_geometry)
    expected=np.interp(before[0],a[0],a[1])
    window.profiles.setCurrentRow(1)
    b=_record_axis(profiles[1],window.plot.display_geometry)
    np.testing.assert_allclose(np.interp(window.plot.getViewBox().viewRange()[0],b[0],b[1]),expected,atol=1e-7,rtol=0)
    window.profiles.setCurrentRow(2)
    assert window.plot.pair is not None
    c=_record_axis(profiles[2],window.plot.display_geometry,window.plot.pair)
    np.testing.assert_allclose(np.interp(window.plot.getViewBox().viewRange()[1],c[0],c[1]),expected,atol=1e-7,rtol=0)
    window.profiles.setCurrentRow(0)
    np.testing.assert_allclose(window.plot.getViewBox().viewRange(),before,atol=1e-7,rtol=0)

def test_splash_pixmap(window):
    from echodzpro.ui.splash import splash_pixmap
    pix=splash_pixmap()
    assert not pix.isNull() and pix.width()==720 and pix.height()==396

def test_workspace_layout_and_menu(window,qtbot):
    from PySide6.QtWidgets import QToolButton,QWidget,QSplitter
    from PySide6.QtCore import Qt
    file=window.menuBar().actions()[0].menu()
    assert [a.text() for a in file.actions()]==["Open File...","Load Project...","Save Project...","Recover Project...","Export..."]
    assert window.actions["undo"].shortcut().toString()=="Ctrl+Z"
    assert window.actions["redo"].shortcut().toString()=="Ctrl+Shift+Z"
    top=window.findChild(QWidget,"mainTools")
    bottom=window.findChild(QWidget,"profileViewControls")
    vertical=window.findChild(QWidget,"profileVerticalControls")
    side=window.findChild(QWidget,"sideTools")
    assert not any(b.defaultAction() in [window.actions[k] for k in ("undo","redo","export","pick_gap")] for b in top.findChildren(QToolButton))
    buttons = {b.defaultAction().objectName(): b
               for group in (bottom,vertical) for b in group.findChildren(QToolButton)}
    view = window.menuBar().actions()[2].menu()
    for key in ("reset_view","stretch_h","shrink_h","stretch_v","shrink_v"):
        assert key+"Action" in buttons
        assert window.actions[key] not in view.actions()
    assert side.isAncestorOf(vertical)
    assert not window.plot.parentWidget().isAncestorOf(bottom)
    assert not window.plot.parentWidget().isAncestorOf(vertical)
    assert all(button.width() == 28 and button.height() == 28 for button in buttons.values())
    assert buttons["stretch_hAction"].x() > buttons["reset_viewAction"].x()
    assert "contrast" not in window.actions and "display_reset" not in window.actions
    assert window.palette_control.auto.isChecked()
    tools = window.findChild(QToolButton, "pickingMenuButton")
    assert window.actions["pick_gap"] in tools.menu().actions()
    pickbar = tools.parentWidget().layout()
    assert pickbar.indexOf(tools) < pickbar.indexOf(window.horizon_color_button)
    assert window.workspace_splitter.orientation()==Qt.Orientation.Horizontal
    assert window.panel_splitter.orientation()==Qt.Orientation.Vertical
    assert window.workspace_splitter.count()==2 and window.panel_splitter.count()==3
    assert window.basemap_toggle.isChecked()
    assert window.track_plot.provider=="satellite"
    window.open_demo()
    combo = window.horizon_selector
    assert combo.width() == combo.fontMetrics().horizontalAdvance(combo.currentText()) + 32
    assert not window.track_plot.projected
    window.basemap_toggle.setChecked(True)
    assert not window.track_plot.projected  # demo CRS unknown; no external calls
    assert not window.track_plot.tiles.enabled


def test_fast_picking_click_does_not_pan(window,qtbot):
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QEvent, QPointF
    window.open_demo()
    window.actions["add"].trigger()
    if window.plot.picking_tool.mode != "manual":
        window.actions["pick_manual"].trigger()
    plot = window.plot
    plot.move(zoom=(2,2))
    box = plot.getViewBox()
    start = plot.mapFromScene(box.sceneBoundingRect().center())
    end = start + QPoint(40,0)
    target = plot.viewport()

    def move_while_pressed():
        event = QMouseEvent(QEvent.Type.MouseMove, QPointF(end),
                            QPointF(target.mapToGlobal(end)), Qt.MouseButton.NoButton,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(target,event)

    before = box.viewRange()
    qtbot.mousePress(target,Qt.MouseButton.LeftButton,pos=start)
    move_while_pressed()
    qtbot.mouseRelease(target,Qt.MouseButton.LeftButton,pos=end)
    assert box.viewRange() == before
    anchor, = plot.picking_tool.anchors

    qtbot.mousePress(target,Qt.MouseButton.LeftButton,pos=start)
    qtbot.wait(plot.PAN_HOLD_MS + 20)
    move_while_pressed()
    assert plot.viewport().cursor().shape() == Qt.CursorShape.ClosedHandCursor
    qtbot.mouseRelease(target,Qt.MouseButton.LeftButton,pos=end)
    assert box.viewRange() != before
    assert plot.picking_tool.anchors == [anchor]
    assert plot.picking_tool.mode == 'manual'
    # The cross is now set on the viewport only over valid samples; the
    # surrounding plot widget intentionally keeps its normal cursor.
    assert plot.cursor().shape() == Qt.CursorShape.ArrowCursor

def test_processing_visual_stack(window):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QToolButton
    import numpy as np
    window.open_demo()
    before=window.plot.frame.data.copy()
    panel=window.processing_panel
    panel.command(lambda s:s.add("Gain",2))
    panel.command(lambda s:s.add("Offset",3))
    ids=[window.processing.item(i).data(Qt.ItemDataRole.UserRole) for i in range(3)]
    assert ids==[2,1,0]
    np.testing.assert_allclose(window.plot.frame.data,before*2+3)
    original=window.processing.itemWidget(window.processing.item(2))
    assert not original.findChild(QToolButton,"visibleLayerButton").isEnabled()
    assert not original.findChild(QToolButton,"lockedLayerButton").isEnabled()
    row=window.processing.itemWidget(window.processing.item(0))
    assert row.layout().itemAt(0).widget().objectName()=="visibleLayerButton"
    assert row.layout().itemAt(1).widget().objectName()=="lockedLayerButton"

def test_history_and_map_layout(window,qtbot):
    from PySide6.QtWidgets import QGroupBox
    window.open_demo()
    assert window.history_list.count()==0
    assert window.findChild(QGroupBox,"processingGroup").title()=="Layers"
    assert window.map_notice.isHidden()
    assert window.trace_slider.maximumWidth()>420
    window.actions["add"].trigger()
    window.processing_panel.command(lambda s:s.add("Gain",2),"Add Gain layer")
    assert window.history_list.count()==2
    window.actions["undo"].trigger()
    assert window.processing.count()==1
    window.actions["undo"].trigger()
    assert window.horizons.count()==1
    window.actions["redo"].trigger()
    assert window.horizons.count()==2
    window._history_jump(window.history_list.item(1))
    assert window.processing.count()==2
    window.track_plot.set_provider("street")
    assert window.track_plot.provider=="street"
    window.track_plot.set_provider("none")
    assert not window.track_plot.basemap
    window._dirty=False
    window.clear_session()
    assert window.history_list.count()==0


def test_map_follow_cursor_and_compact_header(window,qtbot):
    import numpy as np
    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QWidget,QToolButton
    from echodzpro.ui.map_model import track_point
    window.open_demo()
    m=window.track_plot
    assert m.follow and m.follow_button.isChecked()
    assert m.getAxis("left").labelText==m.getAxis("bottom").labelText==""
    assert [a.text().replace("&","") for a in window.menuBar().actions()]==["File","Edit","View","Settings","Processing","Cut  Merge","Picking","3D Mode"]
    left=window.workspace_splitter.widget(0)
    assert left.isAncestorOf(window.findChild(QWidget,"topBar"))
    assert not left.isAncestorOf(window.findChild(QWidget,"rightPanel"))
    assert window.file_selector.parentWidget() is window.channel_selector.parentWidget()
    top = window.findChild(QWidget,"topBar")
    assert top.layout().indexOf(window.file_selector) > top.layout().indexOf(window.channel_selector)
    window.actions["show_picking_toolbar"].trigger()
    qtbot.wait(30)
    assert window.picking_group.geometry().right() == top.rect().right()
    assert window.trace_slider.width() > .7 * window.plot.width()
    assert window.processing_panel.buttons["delete"].x() > window.processing_panel.buttons["rename"].x()
    side=window.findChild(QWidget,"sideTools")
    assert any(b.defaultAction() is window.actions["clear_annotations"] for b in side.findChildren(QToolButton))
    window.plot.move(zoom=(4,1))
    b=m._last_box
    r=m.getViewBox().viewRange()
    np.testing.assert_allclose([np.mean(r[0]),np.mean(r[1])],[(b[0]+b[1])/2,(b[2]+b[3])/2])
    p=window.plot.profile
    ids=np.flatnonzero(np.isfinite(m.active_track.x)&np.isfinite(m.active_track.y))
    j=int(ids[len(ids)//2])
    window.plot.trace_hovered.emit((p,j))
    x,y=m.cross.getData()
    np.testing.assert_allclose([x[0],y[0]],track_point(m.active_track,j))
    window.plot.trace_hovered.emit(None)
    assert len(m.cross.data)==0
    m.set_follow(False)
    old=np.array(m.getViewBox().viewRange())
    window.plot.move(pan=(.15,0))
    np.testing.assert_allclose(m.getViewBox().viewRange(),old)
    m.set_follow(True)
    assert m.follow_button.isChecked()

def test_append_and_recording_view_memory(window,tmp_path,monkeypatch):
    import numpy as np
    from PySide6.QtWidgets import QFileDialog,QMessageBox
    from test_rsd_index import head,record
    from test_rsd_decode import header,metadata
    a=tmp_path/"a.rsd";b=tmp_path/"b.rsd"
    a.write_bytes(header()+b"".join(record(20,1,tick=i,extra=metadata()) for i in range(30)))
    b.write_bytes(head()+b"".join(record(20,1,tick=i,extra=metadata())+record(9,4,tick=i,extra=metadata()) for i in range(40)))
    window.track_plot.set_provider("none")
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(a)],""))
    window.open_rsd()
    assert window.actions["open_rsd"].text()=="Add Files..."
    assert window.file_selector.count()==2
    window.plot.move(zoom=(3,2))
    va=np.array(window.plot.getViewBox().viewRange())
    pa=window.session.active.profile
    window.actions["add"].trigger()
    project=window.session.project
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(b)],""))
    window.open_rsd()
    assert window.session.project is project
    assert window.session.active.profile is pa
    assert window.file_selector.count()==3 and len(window.session.entries)==3
    assert window.horizons.count()==2
    np.testing.assert_allclose(window.plot.getViewBox().viewRange(),va)
    window.file_selector.setCurrentIndex(1)
    assert window.channel_selector.count()==2
    clear = next(e for e in window.session.entries if str(e.profile.modality)=="ClearVu")
    index = window.channel_selector.findData(clear.id)
    assert index >= 0
    window.channel_selector.setCurrentIndex(index)
    assert str(window.session.active.profile.modality)=="ClearVu"
    window.plot.move(zoom=(2,2))
    vb=np.array(window.plot.getViewBox().viewRange())
    window.file_selector.setCurrentIndex(0)
    np.testing.assert_allclose(window.plot.getViewBox().viewRange(),va)
    window.file_selector.setCurrentIndex(1)
    assert str(window.session.active.profile.modality)=="ClearVu"
    np.testing.assert_allclose(window.plot.getViewBox().viewRange(),vb)
    monkeypatch.setattr(QMessageBox,"question",lambda *args:QMessageBox.StandardButton.Yes)
    window.remove_recordings([window.session.active.profile.source.sha256])
    assert window.file_selector.count()==2 and window.session.active.profile is pa
    np.testing.assert_allclose(window.plot.getViewBox().viewRange(),va)
    assert b.exists()

def test_bubbles_import_and_toolbar(window,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QFileDialog,QToolButton,QWidget
    from PySide6.QtCore import Qt
    from test_bubbles_txt import make
    from test_rsd_project import files
    p=make(tmp_path); a,b=files(tmp_path)
    window.track_plot.set_provider("none")
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(a),str(p)],""))
    window.open_rsd()
    assert len(window.session.recordings)==2
    assert window.actions["open_rsd"].text()=="Add Files..."
    seismic=next(e for e in window.session.entries if str(e.profile.modality)=="Seismics")
    window.channel_selector.setCurrentIndex(window.channel_selector.findData(seismic.id))
    assert str(window.session.active.profile.modality)=="Seismics"
    assert window.plot.display_geometry.y.label=="TWT (ms)"
    assert window.plot.frame is not None
    assert window.actions["pick_manual"].isEnabled()
    assert window.actions["pick_smart"].isEnabled()
    assert not window.actions["pick_auto"].isEnabled()
    palette=window.findChild(QToolButton,"paletteButton")
    assert window.findChild(QWidget,"sideTools").isAncestorOf(palette)
    assert palette.toolButtonStyle()==Qt.ToolButtonStyle.ToolButtonIconOnly
    assert not palette.icon().isNull()
    assert window.menuBar().actions()[-2].text()=="&Picking"
    assert window.menuBar().actions()[-1].text()=="&3D Mode"
    scene_menu=window.menuBar().actions()[-1].menu()
    assert scene_menu.actions()==[window.actions['scene3d']]
    assert window.actions['scene3d'].text()=="Open 3D Viewer"
    assert window.actions['scene3d'] not in window.menuBar().actions()[2].menu().actions()
    actions = next(a.menu().actions() for a in window.menuBar().actions() if a.text()=="Cut && Merge")
    assert actions == [window.actions["cut"], window.actions["merge"]]
    assert actions[0].isEnabled() and not actions[1].isEnabled()

def test_dat_and_annotation_controls(window,tmp_path,monkeypatch):
    window.actions["advanced_import"].setChecked(True)
    from test_bubbles_dat import make,gps
    from PySide6.QtWidgets import QFileDialog,QInputDialog,QMessageBox,QToolButton,QWidget
    from echodzpro.annotations import Mark
    p,_=make(tmp_path); c=gps(tmp_path)
    window.track_plot.set_provider("none")
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *args:([str(p)],""))
    monkeypatch.setattr(QInputDialog,"getDouble",lambda *args:(8000.,True))
    monkeypatch.setattr(QMessageBox,"question",lambda *args:QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QFileDialog,"getOpenFileName",lambda *args:(str(c),""))
    window.open_rsd()
    assert window.session.active.profile.source.stream=="bubbles:dat"
    assert window.actions["save_project"].isEnabled()
    assert window.findChild(QToolButton,"pickingMenuButton") is not None
    assert window.actions["brush"].isEnabled()
    tool=window.plot.annotation_tool
    key=tool.key()
    mark=Mark("brush","#abcdef",((1.,.1),(2.,.2)))
    window.commit_marks(key,(),(mark,),"Draw brush stroke")
    assert tool.marks()==(mark,) and len(tool.items)==1
    window.plot.move(zoom=(2,2))
    assert tool.marks()==(mark,)
    window._history_step("undo")
    assert not tool.marks()
    window._history_step("redo")
    assert tool.marks()==(mark,)


def test_manual_picking_segment_commit_and_cancel(window,qtbot,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox, QToolButton
    window.open_demo()
    window.actions["show_picking_toolbar"].trigger()
    tool=window.plot.picking_tool
    window.actions["pick_manual"].trigger()
    for x,y in [(0,1.25),(6,1.75),(12,1.5)]:tool.select(x,y)
    assert len(tool.anchors)==3 and len(tool.pending)==13
    assert not window.session.active.catalog.get(1).picks
    qtbot.keyClick(window.plot,Qt.Key.Key_Escape)
    assert not window.session.active.catalog.get(1).picks
    window.actions["pick_manual"].trigger()
    for x,y in [(0,1.25),(6,1.75),(12,1.5)]:tool.select(x,y)
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    assert len(window.session.active.catalog.get(1).picks)==13
    assert tool.mode == "manual" and window.actions["pick_manual"].isChecked()
    window.actions["pick_manual"].trigger()
    assert tool.mode is None and not window.actions["pick_manual"].isChecked()
    window.actions["pick_manual"].trigger()
    committed = window.session.active.catalog
    tool.select(18, 1.75)
    buttons = {b.defaultAction().objectName(): b for b in window.picking_group.findChildren(QToolButton) if b.defaultAction()}
    buttons["pick_manualAction"].click()
    assert tool.anchors and buttons["pick_manualAction"].isChecked()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
    buttons["pick_cancelAction"].click()
    assert tool.anchors
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    buttons["pick_cancelAction"].click()
    assert not tool.anchors and tool.pending is None
    assert tool.mode == "manual" and window.session.active.catalog is committed
    tool.select(18, 1.75)
    buttons["pick_acceptAction"].click()
    assert len(window.session.active.catalog.get(1).picks) == 14
    assert tool.mode == "manual" and not tool.anchors
    window.actions["undo"].trigger()
    window.actions["undo"].trigger()
    assert not window.session.active.catalog.get(1).picks

def test_seismic_picking_context_and_overlay(window,qtbot):
    from PySide6.QtCore import Qt
    window.open_demo()
    window.channel_selector.setCurrentIndex(4)
    assert window.actions["pick_manual"].isEnabled()
    assert window.actions["pick_smart"].isEnabled()
    assert not window.actions["pick_auto"].isEnabled()
    tool=window.plot.picking_tool
    window.actions["pick_manual"].trigger()
    tool.select(0,1.25);tool.select(6,1.75);tool.select(12,1.5)
    assert tool.pending is not None
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    assert len(window.session.active.catalog.get(1).picks)==13
    assert 1 in tool.curves
    window.actions["undo"].trigger()
    assert not window.session.active.catalog.get(1).picks

def test_universal_seismic_display(window,qtbot):
    from dataclasses import replace
    import numpy as np
    window.open_demo()
    window.profiles.setCurrentRow(4)
    plot=window.plot
    assert plot.getAxis("right").isVisible()
    assert plot._palette=="SonarDZPRO Seismic"
    raw=plot.profile.amplitudes.copy()
    g=plot.display_geometry
    plot.set_seismic_display(replace(plot.seismic_display,water_velocity=1600.,reverse_polarity=True,distance_labels=True))
    assert plot.display_geometry==g
    assert plot.getAxis("right").tickStrings([100],1,100)==["80"]
    assert window.actions["measure_depth"].isEnabled()
    window.actions["measure_depth"].trigger()
    assert plot.measurement.select(0,1.).value_m==pytest.approx(.8)
    np.testing.assert_array_equal(raw,plot.profile.amplitudes)
    window.profiles.setCurrentRow(0)
    assert not plot.getAxis("right").isVisible()
    window.profiles.setCurrentRow(4)
    assert plot.seismic_display.water_velocity==1600.
    assert plot.seismic_display.reverse_polarity


def test_seismic_1d_filter_panel(window):
    import numpy as np
    window.open_demo()
    panel=window.processing_panel
    assert panel.filter_menu.isEnabled()  # RSD exposes native-sample smoothing
    window.profiles.setCurrentRow(4)
    assert panel.filter_menu.isEnabled()
    before=window.plot.frame.data.copy()
    panel.command(lambda s:s.add("Remove DC",()),"Add Remove DC layer")
    assert window.processing.count()==2
    stack=window.session.active.processing
    assert stack.layers[-1].operation=="Remove DC"
    raw=window.plot.profile.amplitudes
    frame=window.plot.frame
    expected=stack.evaluate(raw,fs=8000)[np.ix_(frame.sample_indices,frame.trace_indices)]
    np.testing.assert_allclose(frame.data,expected)
    window.actions["undo"].trigger()
    np.testing.assert_allclose(window.plot.frame.data,before)


def test_seismic_gain_panel(window):
    import numpy as np
    window.open_demo()
    panel=window.processing_panel
    assert panel.gain_menu.isEnabled()  # RSD exposes count-domain gain
    window.profiles.setCurrentRow(4)
    assert panel.gain_menu.isEnabled()
    assert not panel.paste_action.isEnabled()
    before=window.plot.frame.data.copy()
    panel.command(lambda s:s.add("AGC-Gain",(2,20)).add("X-distance decay(db)",(-3,)),"Add gain layers")
    stack=window.session.active.processing
    p=window.plot.profile;frame=window.plot.frame
    expected=stack.evaluate(p.amplitudes,p.valid_mask,fs=8000,distance=stack.distance(p))[np.ix_(frame.sample_indices,frame.trace_indices)]
    np.testing.assert_allclose(frame.data,expected)
    window.actions["undo"].trigger()
    np.testing.assert_allclose(window.plot.frame.data,before)


def test_bin_utm_dialog_and_cancel(window, tmp_path, monkeypatch):
    window.actions["advanced_import"].setChecked(True)
    import numpy as np
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
    path = tmp_path / "line.bin"
    path.write_bytes(np.arange(120, dtype="<f4").tobytes())
    csv = tmp_path / "line_UTM.csv"
    csv.write_text("".join(f"{632834+i},4369527,183,{i+1}\n" for i in range(10)))
    window.track_plot.set_provider("none")
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: ([str(path)], ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(csv), ""))
    monkeypatch.setattr(QInputDialog, "getInt", lambda *a: (12, True))
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *a: (8000., True))
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: ("", False))
    window.open_rsd()
    assert not window.session.entries
    monkeypatch.setattr(QInputDialog, "getItem", lambda *a: ("WGS 84 / UTM zone 18S", True))
    window.open_rsd()
    p = window.session.active.profile
    assert p.shape == (12, 10)
    assert p.coordinates.crs == "EPSG:32718"
    np.testing.assert_array_equal(p.coordinates.x, 632834 + np.arange(10))


@pytest.mark.parametrize("answer", ["Cancel", "No", "Yes"])
def test_dat_latlon_direction(window, tmp_path, monkeypatch, answer):
    window.actions["advanced_import"].setChecked(True)
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
    from test_bubbles_dat import make
    path, _ = make(tmp_path)
    csv = tmp_path / "track_LatLon.csv"
    csv.write_text("-50,-73,180,1\n-51,-74,181,2\n-52,-75,182,3\n")
    window.track_plot.set_provider("none")
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: ([str(path)], ""))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(csv), ""))
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *a: (8000., True))
    responses = iter([QMessageBox.StandardButton.Yes, getattr(QMessageBox.StandardButton, answer)])
    monkeypatch.setattr(QMessageBox, "question", lambda *a: next(responses))
    window.open_rsd()
    if answer == "Cancel":
        assert not window.session.entries
    else:
        c = window.session.active.profile.coordinates
        if answer == "No":
            assert c is None
        else:
            assert c.crs == "EPSG:4326" and c.x[0] == -73


def test_txt_wgs84_maps(window, tmp_path, monkeypatch, qtbot):
    from PySide6.QtCore import QSettings
    from test_bubbles_txt import make
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.qt_map import LargeMap
    from echodzpro.ui.qt_tiles import TileLayer
    from echodzpro.ui.basemap import visible_tiles
    import numpy as np

    def settings():
        return QSettings(str(tmp_path/"map.ini"), QSettings.Format.IniFormat)
    track = window.track_plot
    track.map_settings = settings()
    monkeypatch.setattr(TileLayer, "schedule", lambda self, *args: None)
    project = import_recording(make(tmp_path)).project
    profile = project.entries[0].profile
    window.attach_project(project)
    assert track.projected and track.tiles.enabled
    assert track.txt_button.isVisible()
    track.txt_button.click()
    assert not track.projected and not track.tiles.enabled
    track.txt_button.click()
    assert track.projected and track.tiles.enabled
    assert profile.coordinates.crs is None
    assert settings().value("txt/"+profile.source.sha256, False, type=bool)
    rect = track.getViewBox().sceneBoundingRect()
    keys = visible_tiles(track.getViewBox().viewRange(), rect.width(), rect.height())
    assert keys
    for key in keys:
        track.tiles.cache["satellite",key] = np.full((256,256,4), 255, dtype=np.uint8)
    track.tiles.failed.add(keys[0])
    track.tiles.update()
    assert track.retry_map.isVisible()
    track.retry_map.click()
    track.tiles.update()
    assert not track.retry_map.isVisible() and set(track.tiles.items) == set(keys)
    big = LargeMap(window)
    qtbot.addWidget(big)
    big.map.map_settings = settings()
    big.map.refresh_tracks()
    assert big.map.projected and big.map.txt_button.isChecked()
    big.map.txt_button.click()
    assert not track.projected and not big.map.projected
    assert not track.tiles.items and not track.tiles.enabled

@pytest.mark.parametrize("mode", ["manual", "smart"])
@pytest.mark.parametrize("channel", [0, 4])
def test_anchor_history_separate_from_project(window, qtbot, mode, channel):
    window.open_demo()
    window.channel_selector.setCurrentIndex(channel)
    window.actions["add"].trigger()
    entry = window.session.active
    before = entry.catalog
    tool = window.plot.picking_tool
    if tool.mode != mode:
        window.actions["pick_" + mode].trigger()
    tool.select(0, 1.25)
    tool.select(5, 1.5)
    expected = tuple(tool.pending or ())
    assert len(tool.anchors) == 2
    qtbot.keyClick(window.plot, Qt.Key.Key_Right)
    assert tuple(tool.pending or ()) == expected
    window.actions["undo"].trigger()
    assert len(tool.anchors) == 1
    window.actions["undo"].trigger()
    assert not tool.anchors and tool.pending is None
    assert not window.actions["undo"].isEnabled()
    assert window.session.active.catalog is before
    window.actions["redo"].trigger()
    window.actions["redo"].trigger()
    assert tuple(tool.pending or ()) == expected
    window.actions["undo"].trigger()
    tool.select(6, 1.75)
    assert not window.actions["redo"].isEnabled()
    qtbot.keyClick(window.plot, Qt.Key.Key_Escape)
    assert window.session.active.catalog is before
    assert not any(tool.anchor_history.values())
    window.actions["undo"].trigger()
    assert len(window.session.active.catalog.horizons) == len(before.horizons)-1

def test_individual_picking_gui(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    window.open_demo()
    path = str(tmp_path/"one.epick")
    window.actions["add"].trigger()
    count = len(window.session.active.catalog.horizons)
    def choose_destination(parent, title, suggestion, filters):
        assert suggestion == f"{window.session.active.path.stem}_{window.session.selected_horizon.label}.epick"
        assert filters.startswith("Active horizon")
        return path, "Active horizon (*.epick)"
    monkeypatch.setattr(QFileDialog,"getSaveFileName",choose_destination)
    monkeypatch.setattr(QFileDialog,"getOpenFileName",lambda *a:(path,""))
    window.save_picking()
    window.load_picking()
    catalog = window.session.active.catalog
    assert len(catalog.horizons) == count+1
    assert window.session.selected_horizon.id == catalog.active_id
    window.actions["undo"].trigger()
    assert len(window.session.active.catalog.horizons) == count
    window.actions["redo"].trigger()
    assert len(window.session.active.catalog.horizons) == count+1

def test_frozen_horizon_gui(window,qtbot,monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    import numpy as np
    from echodzpro.processing import Operation
    window.open_demo()
    panel=window.processing_panel
    assert not panel.horizon_menu.isEnabled()
    window.profiles.setCurrentRow(4)
    assert panel.horizon_menu.isEnabled()
    window.actions["pick_manual"].trigger()
    tool=window.plot.picking_tool
    tool.select(0,1.25)
    tool.select(8,1.25)
    qtbot.keyClick(window.plot, Qt.Key.Key_Return)
    data=window.plot.frame.data.copy()
    accept_filter(monkeypatch)
    panel.add(Operation.ABOVE)
    assert len(window.session.active.processing.layers)==1
    assert np.all(window.plot.frame.data[:8,:9]==0.)
    np.testing.assert_equal(window.plot.frame.data[:,9:],data[:,9:])
    window.actions["undo"].trigger()
    np.testing.assert_equal(window.plot.frame.data,data)
    window.actions["redo"].trigger()
    assert np.all(window.plot.frame.data[:8,:9]==0.)

def test_qc_spatial_undo(window,monkeypatch):
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from echodzpro.processing import Operation
    import numpy as np
    window.open_demo()
    panel=window.processing_panel
    assert not panel.spatial_menu.isEnabled() and not panel.qc_menu.isEnabled()
    window.profiles.setCurrentRow(4)
    original=window.plot.frame.data.copy()
    accept_filter(monkeypatch,1)
    monkeypatch.setattr(QMessageBox,"question",lambda *args:QMessageBox.StandardButton.Yes)
    panel.exclude("Exclude record")
    assert np.isnan(window.plot.frame.data[:,1]).all()
    panel.add(Operation.BACKGROUND)
    assert np.isnan(window.plot.frame.data[:,1]).all()
    assert not np.array_equal(original[:,0],window.plot.frame.data[:,0])
    window.actions["undo"].trigger()
    window.actions["undo"].trigger()
    np.testing.assert_equal(window.plot.frame.data,original)

@pytest.mark.parametrize("channel", [0,3,4])
@pytest.mark.parametrize("follow", [False,True])
def test_red_box_drag(window,qtbot,channel,follow):
    import numpy as np
    from PySide6.QtCore import QPointF
    window.open_demo()
    window.profiles.setCurrentRow(channel)
    m=window.track_plot
    m.set_provider("none")
    m.set_follow(follow)
    p=window.plot
    p.move(zoom=(4,4))
    if not follow:m.show_overview()
    qtbot.wait(80)
    axis=int(p.display_geometry.side)
    before=np.array(p.getViewBox().viewRange())
    b=m._last_box
    def scene(x,y):
        return m.mapFromScene(m.getViewBox().mapViewToScene(QPointF(x,y)))
    x=(b[0]+b[1])/2
    y=(b[2]+b[3])/2
    start=scene(x,y)
    track=m.active_track
    end=scene(x+track.x[76]-track.x[63], y+track.y[76]-track.y[63])
    target=m.viewport()
    qtbot.mousePress(target,Qt.MouseButton.LeftButton,pos=start)
    assert m._drag is not None
    initial=np.array(m.getViewBox().viewRange())
    qtbot.mouseMove(target,end)
    qtbot.wait(30)
    np.testing.assert_allclose(m.getViewBox().viewRange(),initial)
    qtbot.mouseRelease(target,Qt.MouseButton.LeftButton,pos=end)
    after=np.array(p.getViewBox().viewRange())
    assert m._drag is None and m.follow==follow
    assert after[axis,0]>before[axis,0]+5
    np.testing.assert_allclose(np.diff(after),np.diff(before))
    np.testing.assert_allclose(after[1-axis],before[1-axis])
    assert not window._dirty

def test_deconvolution_undo(window,monkeypatch):
    import numpy as np
    from PySide6.QtWidgets import QInputDialog
    from echodzpro.processing import Operation
    window.open_demo()
    panel=window.processing_panel
    assert panel.filter_menu.isEnabled()  # RSD exposes native-sample smoothing
    window.profiles.setCurrentRow(4)
    original=window.plot.frame.data.copy()
    accept_filter(monkeypatch)
    for op in (Operation.SPIKE,Operation.PREDICT):
        panel.add(op)
        assert not np.array_equal(original,window.plot.frame.data)
        window.actions["undo"].trigger()
        np.testing.assert_equal(window.plot.frame.data,original)

def test_migration_panel(window,monkeypatch):
    import numpy as np
    from echodzpro.ui import qt_migration
    from echodzpro.processing import Operation
    from PySide6.QtWidgets import QDialog
    window.open_demo()
    panel=window.processing_panel
    assert not panel.migration_menu.isEnabled()
    window.profiles.setCurrentRow(4)
    assert panel.migration_menu.isEnabled()
    original=window.plot.frame.data.copy()
    monkeypatch.setattr(qt_migration,"configure",lambda *_,**__: None)
    panel.add(Operation.KIRCHHOFF)
    assert not panel.history().current.layers
    values=(1480,2,100,0,0,45,1,.5)
    monkeypatch.setattr(QDialog,"exec",lambda dialog:0)
    qt_migration.show_scan(window,panel,Operation.KIRCHHOFF,values,56,[1460,1480])
    assert not panel.history().current.layers
    monkeypatch.setattr(qt_migration,"configure",lambda *_,**__: values)
    panel.add(Operation.KIRCHHOFF)
    assert panel.history().current.layers
    assert not np.array_equal(original,window.plot.frame.data)
    window.actions["undo"].trigger()
    np.testing.assert_equal(window.plot.frame.data,original)

def test_multiple_overlay_and_clear_annotations(window,monkeypatch):
    from echodzpro.picking import Pick
    from echodzpro.annotations import Mark
    from PySide6.QtWidgets import QInputDialog,QMessageBox
    window.open_demo()
    assert not window.actions["multiples"].isEnabled()
    window.profiles.setCurrentRow(4)
    p=window.session.active.profile
    history=window.session.project.history()
    history.apply("Bottom",lambda c:c.edit(1,[(p.key_at(j),Pick(1.5)) for j in range(10)]))
    window.refresh()
    monkeypatch.setattr(QInputDialog,"getItem",lambda *a:(a[3][0],True))
    monkeypatch.setattr(QInputDialog,"getDouble",lambda *a:(.5,True))
    window.actions["multiples"].trigger()
    assert len(window.multiples.items)==2 and not window._dirty
    assert len(window.multiples.items[0].getData()[0])>0
    tool=window.plot.annotation_tool
    marks=(Mark("poi","#112233",((2.,4.),),"A"),)
    window.commit_marks(tool.key(),(),marks,"POI")
    monkeypatch.setattr(QMessageBox,"question",lambda *_:QMessageBox.StandardButton.Cancel)
    window.actions["clear_annotations"].trigger()
    assert tool.marks()==marks
    monkeypatch.setattr(QMessageBox,"question",lambda *_:QMessageBox.StandardButton.Yes)
    window.actions["clear_annotations"].trigger()
    assert not tool.marks() and len(history.current.get(1).picks)==10
    window.actions["undo"].trigger()
    assert tool.marks()==marks
    window.profiles.setCurrentRow(0)
    assert not window.multiples.items and not window.actions["multiples"].isChecked()

def test_top_mute_frozen_undo(window,qtbot,monkeypatch):
    import numpy as np
    from PySide6.QtWidgets import QInputDialog
    from echodzpro.processing import Operation
    window.open_demo()
    window.profiles.setCurrentRow(4)
    tool=window.plot.picking_tool
    window.actions["pick_manual"].trigger()
    tool.select(0,2.)
    tool.select(8,2.)
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    original=window.plot.frame.data.copy()
    monkeypatch.setattr(QInputDialog,"getItem",lambda *a:(a[3][a[4]],True))
    accept_filter(monkeypatch,1)
    window.processing_panel.add(Operation.TOP)
    layer=window.session.active.processing.layers[-1]
    assert layer.value.shape=="exponential"
    assert not window.plot.frame.data[:9,:9].any()
    np.testing.assert_equal(window.plot.frame.data[:,9:],original[:,9:])
    window.actions["undo"].trigger()
    np.testing.assert_equal(window.plot.frame.data,original)


def test_seismic_export_dialog(window,tmp_path,monkeypatch):
    from PySide6.QtWidgets import QInputDialog,QFileDialog,QMessageBox
    window.open_demo()
    window.profiles.setCurrentRow(4)
    dest=tmp_path/"section.png"
    errors=[]
    monkeypatch.setattr(QInputDialog,"getItem",lambda *a:(a[3][0],True))
    monkeypatch.setattr(QFileDialog,"getSaveFileName",lambda *a:(str(dest),""))
    monkeypatch.setattr(QMessageBox,"warning",lambda *a:errors.append(a[-1]))
    window.actions["export"].trigger()
    assert not errors and dest.exists(),errors


def accept_filter(monkeypatch,value=None):
    from PySide6.QtWidgets import QDialog,QDialogButtonBox,QAbstractSpinBox
    original_exec=QDialog.exec
    def run(d):
        if d.findChild(QDialogButtonBox) is None:return original_exec(d)
        if value is not None:d.findChild(QAbstractSpinBox).setValue(value)
        d.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply).click()
        return d.result()
    monkeypatch.setattr(QDialog,"exec",run)


def test_processing_sheet(window,monkeypatch):
    from PySide6.QtWidgets import QDialog,QDialogButtonBox,QDoubleSpinBox,QSpinBox
    window.open_demo()
    window.profiles.setCurrentRow(4)
    menu=next(a.menu() for a in window.menuBar().actions() if a.text().replace("&", "")=="Processing")
    assert [a.text() for a in menu.actions()[:2]]==["1D Filter","2D Filter"]
    action=next(a for a in menu.actions()[0].menu().actions() if a.isVisible() and a.text()=="Butterworth Band-pass")
    def run(d):
        boxes=d.findChildren(QDoubleSpinBox)
        assert len(boxes)==2 and d.findChild(QSpinBox).value()==4
        apply=d.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply)
        boxes[0].setValue(boxes[1].value())
        apply.click()
        assert not d.result()
        boxes[0].setValue(boxes[1].value()/2)
        apply.click()
        return d.result()
    monkeypatch.setattr(QDialog,"exec",run)
    action.trigger()
    layer,=window.session.active.processing.layers
    assert layer.value[0]==layer.value[1]/2
    monkeypatch.setattr(QDialog,"exec",lambda d:0)
    action.trigger()
    assert len(window.session.active.processing.layers)==1


def test_filter_live_and_toolbar(window,monkeypatch):
    from PySide6.QtWidgets import QDialog,QDialogButtonBox,QDoubleSpinBox
    from echodzpro.processing import Operation
    window.open_demo()
    window.profiles.setCurrentRow(4)
    assert not window.picking_group.isVisible()
    window.actions["show_picking_toolbar"].trigger()
    assert window.picking_group.isVisible()
    def run(dialog):
        boxes=dialog.findChildren(QDoubleSpinBox)
        assert [b.text() for b in boxes]==["100","700","10"]
        apply=dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply)
        apply.click()
        first,=window.session.active.processing.layers
        boxes[1].setValue(680.5)
        apply.click()
        second,=window.session.active.processing.layers
        assert second.id==first.id and second.value==(100,680.5,10)
        return 0
    monkeypatch.setattr(QDialog,"exec",run)
    window.processing_panel.add(Operation.FFT_BP)
    window.actions["undo"].trigger()
    assert window.session.active.processing.layers[0].value==(100,700,10)


def test_reflector_two_stage(window,qtbot):
    from PySide6.QtWidgets import QToolButton
    window.open_demo()
    window.profiles.setCurrentRow(4)
    window.actions["show_picking_toolbar"].trigger()
    window.actions["add"].trigger()
    window.actions["pick_smart"].trigger()
    buttons = {b.defaultAction().objectName(): b for b in window.picking_group.findChildren(QToolButton) if b.defaultAction()}
    assert buttons["pick_smartAction"].isChecked() and not buttons["pick_manualAction"].isChecked()
    tool=window.plot.picking_tool
    tool.select(0,1.25)
    tool.select(20,1.5)
    before=window.session.active.catalog
    assert tool.pending is None
    buttons["pick_acceptAction"].click()
    qtbot.waitUntil(lambda: not tool.busy)
    assert tool.pending and any(not b.path().isEmpty() for b in tool.bands)
    assert window.session.active.catalog is before
    qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    assert window.session.active.catalog is not before
    assert not buttons["pick_smartAction"].isChecked()
    assert not any(b.isVisible() for b in tool.bands)


@pytest.mark.parametrize("interrupt", ["escape", "profile", "close"])
def test_smart_preview_cancel_keeps_project(window, qtbot, monkeypatch, interrupt):
    from threading import Event
    from PySide6.QtCore import QTimer
    import echodzpro.picking.unified as picking

    started, release = Event(), Event()
    def track(profile, anchors, config, stack, *, check):
        started.set()
        while not release.wait(.01):
            check()
        return picking.manual_segment(profile, anchors)
    monkeypatch.setattr(picking, "reflector_segment", track)

    window.open_demo()
    window.profiles.setCurrentRow(4)
    entry = window.session.active
    catalog = entry.catalog
    tool = window.plot.picking_tool
    tool.start("smart")
    tool.select(0, 1.25)
    tool.select(20, 1.5)
    qtbot.keyClick(window.plot, Qt.Key.Key_Return)
    worker = tool._smart_worker
    try:
        qtbot.waitUntil(started.is_set)
        assert tool.busy and window.picking_progress.isVisible()
        assert not window.actions["pick_accept"].isEnabled()
        fired = Event()
        QTimer.singleShot(0, fired.set)
        qtbot.waitUntil(fired.is_set)
        qtbot.keyClick(window.plot, Qt.Key.Key_Return)
        assert tool._smart_worker is worker and tool.pending is None
        if interrupt == "escape":
            qtbot.keyClick(window.plot, Qt.Key.Key_Escape)
        elif interrupt == "profile":
            window.profiles.setCurrentRow(0)
        else:
            window.close()
        qtbot.waitUntil(lambda: not tool.busy)
        assert not window.picking_progress.isVisible()
        assert tool.pending is None
        assert entry.catalog is catalog
    finally:
        release.set()


def test_horizon_toolbar(window, monkeypatch):
    from PySide6.QtGui import QColor
    from PySide6.QtWidgets import QColorDialog, QToolButton,QWidget
    window.open_demo()
    window.profiles.setCurrentRow(4)
    window.actions["show_picking_toolbar"].trigger()
    tools=window.findChild(QWidget,"pickingTools")
    direct=[b.defaultAction() for b in tools.findChildren(QToolButton) if b.defaultAction()]
    assert direct==[window.actions[key] for key in ("pick_manual", "pick_smart", "pick_accept", "pick_cancel")]
    assert window.actions["add"].text()=="Add Horizon"
    assert not window.horizon_color_button.icon().isNull()
    assert not any("color" in a.text().lower() for a in window.picking_settings_menu.actions())
    assert window.actions["pick_auto"] not in window.picking_settings_menu.actions()
    window.actions["lock"].trigger()
    assert "🔒" in window.horizon_selector.currentText()
    window.actions["lock"].trigger()
    assert "🔒" not in window.horizon_selector.currentText()
    monkeypatch.setattr(QColorDialog, "getColor", lambda *args: QColor("#437182"))
    window.horizon_color_button.click()
    assert window.session.selected_horizon.color == "#437182"
    assert not {"undo","redo","stretch_v","shrink_v"} & window.processing_panel.buttons.keys()
    c=window.session.active.catalog
    for _ in range(15):c=c.add()
    assert len(set(h.color for h in c.horizons))==len(c.horizons)
    with pytest.raises(ValueError):c.properties(2,color=c.get(1).color.lower())


def test_rsd_menu_visibility_tracks_active_profile(window):
    window.open_demo()
    keys = ("compare_rsd", "individual_sidevu", "sidevu_overview")
    assert all(window.actions[key].isVisible() for key in keys)
    window.profiles.setCurrentRow(4)
    assert all(not window.actions[key].isVisible() for key in keys)
    view = next(a.menu() for a in window.menuBar().actions() if a.text().replace("&", "") == "View")
    assert not {"Profiles", "Recording inspection", "Horizon details"} & {a.text() for a in view.actions()}
    assert window.actions["background"] in view.actions()
    settings = next(a.menu() for a in window.menuBar().actions() if a.text().replace("&", "") == "Settings")
    assert window.actions["background"] not in settings.actions()


@pytest.mark.parametrize("channel",[0,3,4])
def test_screen_wheel_and_sidebar(window,qtbot,channel):
    import numpy as np
    from PySide6.QtCore import QPoint,QPointF
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication,QWidget
    window.open_demo()
    window.profiles.setCurrentRow(channel)
    plot=window.plot
    QApplication.processEvents()
    button=window.findChild(QWidget,"paletteButton")
    assert button.mapTo(window,QPoint()).y()==plot.mapTo(window,QPoint()).y()
    if channel==4:
        assert "v=1500 m/s" in plot.getAxis("right").labelText
    view=plot.viewport()
    pos=view.rect().center()
    for axis,mod in enumerate([Qt.ControlModifier,Qt.ShiftModifier]):
        plot.reset_view()
        before=np.asarray(plot.getViewBox().viewRange())
        for step in [120,-120]:
            delta=QPoint(step,0) if axis else QPoint(0,step)
            event=QWheelEvent(QPointF(pos),QPointF(view.mapToGlobal(pos)),QPoint(),delta,
                              Qt.NoButton,mod,Qt.NoScrollPhase,False)
            QApplication.sendEvent(view,event)
            after=np.asarray(plot.getViewBox().viewRange())
            np.testing.assert_allclose(after[1-axis],before[1-axis],atol=1e-8)
            assert np.ptp(after[axis])==pytest.approx(np.ptp(before[axis])*(.8 if step>0 else 1))


def test_layer_selection_colors(window,qtbot):
    from PySide6.QtWidgets import QToolButton
    window.open_demo()
    panel=window.processing_panel
    panel.command(lambda s:s.add("Gain",2).add("Offset",3))
    widget=panel.widget
    item=widget.item(1)
    qtbot.mouseClick(widget.viewport(),Qt.LeftButton,pos=widget.visualItemRect(item).center())
    row=widget.itemWidget(item)
    assert item.isSelected() and "#b7dcff" in row.styleSheet()
    lock=row.findChild(QToolButton,"lockedLayerButton")
    assert "#8ce0b9" not in lock.styleSheet() and lock.toolTip().startswith('Unlocked')
    lock.click()
    row=widget.itemWidget(widget.item(1))
    lock=row.findChild(QToolButton,"lockedLayerButton")
    assert lock.toolTip().startswith('Locked')
    image=lock.icon().pixmap(24,24).toImage()
    colors=[image.pixelColor(x,y) for y in range(image.height()) for x in range(image.width())]
    assert any(c.alpha()>100 and c.red()>150 and c.red()>c.green()*1.5 for c in colors)
    lock.click()
    row=widget.itemWidget(widget.item(1))
    assert row.findChild(QToolButton,"lockedLayerButton").toolTip().startswith('Unlocked')
    from PySide6.QtGui import QIcon
    original=widget.itemWidget(widget.item(widget.count()-1)).findChild(QToolButton,'lockedLayerButton')
    img=original.icon().pixmap(24,24,QIcon.Mode.Disabled).toImage()
    assert not original.isEnabled()
    assert any((c:=img.pixelColor(x,y)).alpha()>100 and c.red()>150 and c.red()>c.green()*1.5
               for y in range(img.height()) for x in range(img.width()))
    row.findChild(QToolButton,"visibleLayerButton").click()
    row=widget.itemWidget(widget.item(1))
    assert "#ffad78" in row.findChild(QToolButton,"visibleLayerButton").styleSheet()


def test_frequency_spectrum_view_action(window, qtbot):
    window.open_demo()
    assert not window.actions["frequency_spectrum"].isEnabled()
    window.profiles.setCurrentRow(4)
    assert window.actions["frequency_spectrum"].isEnabled()
    window.actions["frequency_spectrum"].trigger()
    dialog = window._spectrum_dialog
    assert dialog.isVisible()
    dialog.close()
