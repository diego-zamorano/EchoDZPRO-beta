"""Simultaneous import of four independent Bubbles TXT tracks."""
import numpy as np
import pytest
import pyqtgraph as pg
from PySide6.QtCore import QSettings, Qt
from echodzpro.readers.rsd_project import import_many
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_map import LargeMap
from echodzpro.ui.qt_tiles import TileLayer
from PySide6.QtWidgets import QToolTip, QMessageBox
from PySide6.QtGui import QMouseEvent
from PySide6.QtCore import QEvent, QPointF
from test_bubbles_txt import line


@pytest.mark.parametrize("known",[0,1,4])
def test_four_txt_tracks(qtbot,tmp_path,monkeypatch,known):
    paths=[]
    for i in range(4):
        path=tmp_path/f"profile-{i}.txt"
        path.write_bytes(b"SAMPLERATE 8000\n"+b"".join(
            line(lat=f"S50{40+i:02d}.{j:04d}",lon=f"W07306.{1000+j:04d}",
                 utc=f"1200{j:02d}") for j in range(24)))
        paths.append(path)
    project=import_many(paths,mixed=True).project
    settings=QSettings(str(tmp_path/"map.ini"),QSettings.Format.IniFormat)
    for e in project.entries[known:]:
        settings.setValue("txt/"+e.profile.source.sha256,False)
    for e in project.entries[:known]:
        settings.setValue("txt/"+e.profile.source.sha256,True)
    monkeypatch.setattr(TileLayer,"schedule",lambda *args:None)
    w=MainWindow()
    qtbot.addWidget(w)
    w.show()
    m=w.track_plot
    m.map_settings=settings
    w.attach_project(project)
    qtbot.wait(120)
    def verify(view):
        assert len(view._tracks)==4
        assert len(view._profile_tracks)==4
        bounds=view.getViewBox().viewRange()
        for _,t in view._tracks:
            for arr,(lo,hi) in zip((t.x,t.y),bounds):
                assert lo<=np.nanmin(arr)<=np.nanmax(arr)<=hi
        assert w.session.active.id==project.entries[0].id
        assert all(e.profile.coordinates.crs is None for e in project.entries)
    if known==1:
        assert len(m._tracks)==1
    else:
        verify(m)
    assert m.projected==bool(known)
    assert m.tiles.enabled==bool(known)
    assert m.txt_button.isChecked()==(known==4)
    if known<4:m.txt_button.click()
    qtbot.wait(80)
    verify(m)
    assert m.projected and all(settings.value("txt/"+e.profile.source.sha256,type=bool)
                               for e in project.entries)
    overview=np.ptp(m.getViewBox().viewRange()[1])
    w.plot.move(zoom=(4,1))
    qtbot.wait(120)
    assert np.ptp(m.getViewBox().viewRange()[1])<overview
    w.plot.reset_view()
    qtbot.wait(80)
    verify(m)
    big=LargeMap(w)
    qtbot.addWidget(big)
    big.map.map_settings=settings
    big.map.refresh_tracks()
    big.show()
    qtbot.wait(100)
    verify(big.map)
    big.map.txt_button.click()
    qtbot.wait(100)
    assert not m.projected and not big.map.projected
    verify(m)
    verify(big.map)
    assert not w._dirty


def test_hover_other_track_shows_filename(qtbot, tmp_path, monkeypatch):
    paths = []
    for i in range(2):
        path = tmp_path / f"hover-{i}.txt"
        path.write_bytes(b"SAMPLERATE 8000\n" + b"".join(
            line(lat=f"S50{40+i:02d}.{j:04d}", lon=f"W07306.{1000+j:04d}",
                 utc=f"1200{j:02d}") for j in range(24)))
        paths.append(path)
    project = import_many(paths, mixed=True).project
    monkeypatch.setattr(TileLayer, "schedule", lambda *args: None)
    shown = []
    monkeypatch.setattr(QToolTip, "showText", lambda point, text, *args: shown.append(text))
    w = MainWindow()
    qtbot.addWidget(w)
    w.show()
    w.attach_project(project)
    m = w.track_plot
    m.show_overview()
    qtbot.wait(100)
    track = next(t for ident, t in m._tracks if ident == project.entries[1].id)
    point = m.getViewBox().mapViewToScene(pg.Point(track.x[10], track.y[10]))
    m._hover_position = m.mapFromScene(point)
    m._show_track_tooltip()
    assert shown == [paths[1].name]
    assert w.session.active.id == project.entries[0].id
    local = QPointF(m.mapFromScene(point))
    event = QMouseEvent(QEvent.Type.MouseMove, local, local, Qt.MouseButton.NoButton,
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
    m.mouseMoveEvent(event)
    assert m.viewport().cursor().shape() == Qt.CursorShape.PointingHandCursor
    prompts = []
    def reject(*args):
        prompts.append(args[2])
        return QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox, "question", reject)
    m._navigate_click(point)
    assert paths[1].name in prompts[-1]
    assert w.session.active.id == project.entries[0].id
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    m._navigate_click(point)
    assert w.session.active.id == project.entries[1].id
