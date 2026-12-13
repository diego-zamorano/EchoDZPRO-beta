import numpy as np
import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QFileDialog,QInputDialog,QMessageBox
from echodzpro.ui import qt_filter_form
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer
from echodzpro.ui.qt_map import LargeMap
from echodzpro.ui.qt_export import _crs
from echodzpro.readers.rsd_project import import_recording
from test_bubbles_txt import make


@pytest.fixture
def window(qtbot,monkeypatch,tmp_path):
    monkeypatch.setattr(TileLayer,"schedule",lambda *a:None)
    w = MainWindow()
    w.track_plot.map_settings = QSettings(str(tmp_path/"map.ini"),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda widget:setattr(widget,"_dirty",False))
    w.show()
    def unexpected(*args):
        raise AssertionError(str(args[1:]))
    for cls,name in [(QMessageBox,"question"),(QMessageBox,"warning"),(QInputDialog,"getText"),
                     (QInputDialog,"getDouble"),(QInputDialog,"getInt")]:
        monkeypatch.setattr(cls,name,unexpected)
    return w


def select(window,monkeypatch,substring):
    def choose(parent,title,prompt,choices,*args):
        return next(choice for choice in choices if substring in choice),True
    monkeypatch.setattr(QInputDialog,"getItem",choose)
    window.actions["coordinate_reference"].trigger()


def test_geographic(window,tmp_path,monkeypatch):
    path = make(tmp_path)
    window.attach_project(import_recording(path).project)
    p = window.plot.profile
    assert p.coordinates.crs is None and window.track_plot.tiles.enabled
    assert _crs(window,p)=="EPSG:4326"
    select(window,monkeypatch,"EPSG:4674")
    assert _crs(window,p)=="EPSG:4674"
    select(window,monkeypatch,"Unknown")
    assert not window.track_plot.tiles.enabled
    assert window.track_plot.source_reference(p) is None
    window.attach_project(import_recording(path).project)
    assert not window.track_plot.tiles.enabled


def test_utm(window,tmp_path,monkeypatch,qtbot):
    path = tmp_path/"line.bin"
    path.write_bytes(np.arange(120,dtype="<f4").tobytes())
    (tmp_path/"line_UTM.csv").write_text("".join(f"{632834+i},4369527,183,{i+1}\n" for i in range(10)))
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *a:([str(path)],""))
    def confirm(parent,title,fields,note):
        assert len(fields)==2 and fields[1][1]==12
        return 8000.,12
    monkeypatch.setattr(qt_filter_form,"parameters",confirm)
    window.open_rsd()
    p = window.plot.profile
    assert p.coordinates.crs is None and not window.track_plot.tiles.enabled
    select(window,monkeypatch,"EPSG:32718")
    assert window.track_plot.tiles.enabled and _crs(window,p)=="EPSG:32718"
    large = LargeMap(window)
    qtbot.addWidget(large)
    large.map.refresh_tracks()
    assert large.map.tiles.enabled
    assert p.coordinates.crs is None
    np.testing.assert_array_equal(p.coordinates.x,632834+np.arange(10))


def test_supplied_bin_defaults(window,monkeypatch):
    from pathlib import Path
    import os
    from echodzpro.ui.coordinate_settings import raw_settings
    from echodzpro.ui.basemap import projected_track
    from echodzpro.georeference import native_track
    if not os.getenv("ECHODZPRO_REFLEX_DIRECTORY") or not os.getenv("ECHODZPRO_TEST_TXT"):
        pytest.skip("Requires both BP field folders")
    monkeypatch.setattr(qt_filter_form,"parameters",lambda parent,title,fields,note:tuple(row[1] for row in fields))
    paths = list(Path(os.environ["ECHODZPRO_REFLEX_DIRECTORY"]).glob("*.bin"))
    assert paths
    for path in paths:
        opt = raw_settings(window,path,None)
        assert opt["samples_per_trace"]==3920 and opt["csv_path"].endswith("_LatLon.csv")
    path = next(Path(os.environ["ECHODZPRO_TEST_TXT"]).parent.glob("*.bin"))
    opt = raw_settings(window,path,None)
    assert opt["samples_per_trace"]==7920 and opt["csv_path"].endswith("_UTM.csv")
    project = import_recording(path,dat_options=opt).project
    profile = project.entries[0].profile
    assert profile.coordinates.crs is None
    crs=window.track_plot.source_reference(profile)
    assert crs=="EPSG:32718"
    track=projected_track(native_track(profile),profile,project,crs=crs)
    assert np.isfinite(track.x).all() and len(track.x)==8287


@pytest.mark.parametrize("processed",[False,True])
def test_fast_reflex_uses_embedded(window,tmp_path,monkeypatch,processed):
    from test_seismic_extended import reflex
    from echodzpro.readers.seismic_extended import read_extended
    path,_=reflex(tmp_path,True,processed)
    original=read_extended(path,csv_path="")
    path.with_suffix(".csv").write_text("unverified external file")
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *a:([str(path)],""))
    window.open_rsd()
    p=window.plot.profile
    np.testing.assert_array_equal(p.amplitudes,original.amplitudes)
    np.testing.assert_array_equal(p.record_ids,original.record_ids)
    if original.coordinates is None:
        assert p.coordinates is None
    else:
        np.testing.assert_array_equal(p.coordinates.x,original.coordinates.x)
        np.testing.assert_array_equal(p.coordinates.y,original.coordinates.y)
