import numpy as np
from PySide6.QtCore import QSettings, Qt
from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.projects import Entry, Project
from echodzpro.ui.main import MainWindow
from echodzpro.ui.map_model import TRACK_TYPES, TRACK_SECONDARY
from echodzpro.ui.qt_tiles import TileLayer


def mixed_project(tmp_path):
    entries=[]
    for i,(modality,stream) in enumerate((('Seismics','bubbles:txt'),('Traditional','rsd:1:1'),
                                         ('GPR','gpr:txt'),('Airborne radar','air:reflex:99'))):
        profile=Profile(source=SourceIdentity(str(i+1)*64,stream),modality=modality,
                        amplitudes=np.ones((5,4)),record_ids=np.arange(4),amplitude_unit='raw',
                        sample_axes=[Axis('depth',np.arange(5),'m') if i==1 else
                                     Axis('two_way_time',np.arange(5), 'ms' if i==0 else 'ns')],
                        coordinates=NativeCoordinates(-73+np.arange(4)*.001+i*.02,
                                                      -50+np.arange(4)*.001,
                                                      x_unit='deg',y_unit='deg',crs='EPSG:4326'))
        entries.append(Entry.create(str(i),tmp_path/f'{i}.dat',profile))
    return Project(entries)


def test_mixed_map_types_and_modeless_cursor(qtbot,tmp_path,monkeypatch):
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    project=mixed_project(tmp_path)
    w=MainWindow()
    w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda x:setattr(x,'_dirty',False))
    w.show(); w.attach_project(project); qtbot.wait(100)
    m=w.track_plot
    assert len(m._tracks)==4 and m.projected
    assert all(kind in m.legend.text() for kind in ('RSD','Seismics','GPR','Airborne radar'))
    assert len(set(TRACK_TYPES[k] for k in ('RSD','Seismics','GPR','Airborne radar')))==4
    bounds=m.getViewBox().viewRange()
    for _,track in m._tracks:
        assert bounds[0][0]<=track.x.min()<=track.x.max()<=bounds[0][1]
        assert bounds[1][0]<=track.y.min()<=track.y.max()<=bounds[1][1]
    m.expand_button.click(); qtbot.wait(50)
    large=w._large_map
    assert large is not None and large.isVisible() and not large.isModal()
    assert large.windowModality() == Qt.WindowModality.NonModal
    assert large.windowFlags() & Qt.WindowType.Tool
    assert w.isEnabled() and w.plot.isEnabled()
    assert len(large.map._tracks)==4
    for map_widget in (m, large.map):
        widths = [item.opts['pen'].widthF() for item in map_widget.listDataItems()
                  if item.opts.get('pen') is not None]
        assert 3.5 in widths and widths.count(3.0) >= 3
    before=w.plot.getViewBox().viewRange()
    w.actions['stretch_h'].trigger()
    qtbot.wait(20)
    assert w.plot.getViewBox().viewRange() != before
    assert large.isVisible() and w.isEnabled()
    w.plot.trace_hovered.emit((project.entries[0].profile,2))
    small_xy=m.cross.getData(); large_xy=large.map.cross.getData()
    np.testing.assert_array_equal(small_xy[0],large_xy[0])
    np.testing.assert_array_equal(small_xy[1],large_xy[1])
    assert len(large_xy[0])==1
    large.close(); qtbot.wait(20)
    assert w._large_map is None


def test_active_and_other_seismic_tracks_have_distinct_colors(qtbot, tmp_path, monkeypatch):
    monkeypatch.setattr(TileLayer, 'schedule', lambda *args: None)
    project = mixed_project(tmp_path)
    first = project.entries[0].profile
    second = Profile(source=SourceIdentity('a'*64, 'bubbles:txt'), modality='Seismics',
                     amplitudes=np.ones((5,4)), record_ids=np.arange(4), amplitude_unit='raw',
                     sample_axes=[Axis('two_way_time',np.arange(5),'ms')],
                     coordinates=NativeCoordinates(-73.1+np.arange(4)*.001,
                                                   -50+np.arange(4)*.001,
                                                   x_unit='deg', y_unit='deg', crs='EPSG:4326'))
    project = Project((*project.entries, Entry.create('second', tmp_path/'second.txt', second)))
    w = MainWindow()
    w.track_plot.map_settings = QSettings(str(tmp_path/'map.ini'), QSettings.Format.IniFormat)
    qtbot.addWidget(w, before_close_func=lambda x: setattr(x, '_dirty', False))
    w.show(); w.attach_project(project); qtbot.wait(100)
    w.track_plot.expand_button.click(); qtbot.wait(50)

    def track_colors(widget):
        return [item.opts['pen'].color().name() for item in widget.listDataItems()
                if item.opts.get('pen') is not None]

    def color_for(widget, profile):
        track = widget._profile_tracks[profile.source]
        return [item.opts['pen'].color().name() for item in widget.listDataItems()
                if item.opts.get('pen') is not None and item.opts['pen'].widthF() in (3, 3.5)
                and np.array_equal(item.getData()[0], track.x)
                and np.array_equal(item.getData()[1], track.y)]

    for widget in (w.track_plot, w._large_map.map):
        colors = track_colors(widget)
        assert TRACK_TYPES['Seismics'] in colors
        assert TRACK_SECONDARY['Seismics'] in colors
        assert color_for(widget, first) == [TRACK_TYPES['Seismics']]
        assert color_for(widget, second) == [TRACK_SECONDARY['Seismics']]
    w.file_selector.setCurrentIndex(w.file_selector.findData(second.source.sha256))
    qtbot.wait(100)
    for widget in (w.track_plot, w._large_map.map):
        colors = track_colors(widget)
        assert TRACK_TYPES['Seismics'] in colors
        assert TRACK_SECONDARY['Seismics'] in colors
        assert widget.active_track is widget._profile_tracks[second.source]
        assert color_for(widget, first) == [TRACK_SECONDARY['Seismics']]
        assert color_for(widget, second) == [TRACK_TYPES['Seismics']]
