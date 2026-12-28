from io import BytesIO
from types import SimpleNamespace
from xml.etree import ElementTree
from zipfile import ZipFile
import os

import pytest
import shapefile
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QFileDialog, QInputDialog

from echodzpro.annotations import Mark
from test_qt_main import window


def test_unified_waypoint_preview_export_and_selective_clear(window, monkeypatch, tmp_path):
    window.track_plot.set_provider("none")
    window.open_demo()
    tool = window.plot.annotation_tool
    assert "poi" not in window.actions
    x = float(window.plot.display_geometry.x.coordinate(2))
    y = float(window.plot.display_geometry.y.coordinate(4))
    monkeypatch.setattr(tool, "xy", lambda event: (x, y))

    def name_waypoint(*args):
        assert len(tool.items) == 2  # line and cross are visible before naming
        return "Survey point", True

    monkeypatch.setattr(QInputDialog, "getText", name_waypoint)
    window.actions["waypoint"].trigger()
    assert window.actions["waypoint"].isChecked()
    event = SimpleNamespace(button=lambda: Qt.MouseButton.LeftButton,
                            position=lambda: QPoint())
    assert tool.press(event)
    mark, = tool.marks()
    assert mark.kind == "waypoint" and mark.label == "Survey point"
    assert len(tool.items) == 3
    assert len(window.track_plot._mark_items) == 2
    dot, label = window.track_plot._mark_items
    assert dot.points()[0].symbol() == "o"
    assert label.textItem.x() >= dot.points()[0].size() / 2
    assert label.border.style() == Qt.PenStyle.NoPen

    monkeypatch.setattr(QColorDialog, "getColor", lambda *args: QColor("#2a97aa"))
    tool.choose_waypoint_color()
    assert tool.marks()[0].color == "#2a97aa"

    monkeypatch.setattr(window.track_plot, "source_reference", lambda p: "EPSG:3857")
    monkeypatch.setattr(QInputDialog, "getItem", lambda *args: ("All waypoints in current file", True))
    for suffix, option in ((".kmz", "KMZ (*.kmz)"), (".gpx", "GPX (*.gpx)"),
                           (".zip", "Shapefile ZIP (*.zip)")):
        destination = tmp_path / ("waypoints" + suffix)
        monkeypatch.setattr(QFileDialog, "getSaveFileName",
                            lambda *args: (str(destination), option))
        tool.export_waypoints()
    destination = tmp_path / "waypoints.kmz"
    with ZipFile(destination) as archive:
        root = ElementTree.fromstring(archive.read("doc.kml"))
    placemark = root.find(".//{*}Placemark")
    assert placemark.findtext("{*}name") == "Survey point"
    coordinates = tuple(map(float, placemark.findtext(".//{*}coordinates").split(",")[:2]))
    gpx = ElementTree.parse(tmp_path / "waypoints.gpx").find("{*}wpt")
    assert gpx.findtext("{*}name") == "Survey point"
    assert tuple(float(gpx.attrib[key]) for key in ("lon", "lat")) == coordinates
    with ZipFile(tmp_path / "waypoints.zip") as archive:
        with shapefile.Reader(**{ext: BytesIO(archive.read("waypoints." + ext))
                                 for ext in ("shp", "shx", "dbf")}) as opened:
            assert opened.record(0)["name"] == "Survey point"
            assert opened.shape(0).points[0] == pytest.approx(coordinates)

    marks = tool.marks()
    brush = Mark("brush", "#998844", ((x, y),))
    legacy = Mark("poi", "#884499", ((x, y),), "Old POI")
    window.commit_marks(tool.key(), marks, marks + (legacy, brush), "Add test marks")
    monkeypatch.setattr(QInputDialog, "getItem", lambda *args: ("Waypoints", True))
    window.actions["clear_annotations"].trigger()
    assert tool.marks() == (brush,)
    window.actions["undo"].trigger()
    assert tool.marks() == marks + (legacy, brush)

    window.actions["brush"].trigger()
    assert tool.mode == "brush" and window.actions["brush"].isChecked()
    window.actions["brush"].trigger()
    assert tool.mode is None and not window.actions["brush"].isChecked()
    window.actions["annotation_erase"].trigger()
    assert window.plot.cursor().shape() == Qt.CursorShape.BitmapCursor


def test_waypoints_from_multiple_profiles_remain_visible_and_export_by_scope(window, monkeypatch, tmp_path):
    window.track_plot.set_provider('none')
    window.open_demo()
    monkeypatch.setattr(window.track_plot,'source_reference',lambda p:'EPSG:3857')
    tool=window.plot.annotation_tool
    first_key=tool.key()
    a=Mark('waypoint','#ff3030',((2.,1.),),'First')
    b=Mark('waypoint','#ff3030',((3.,1.),),'Last in first')
    window.commit_marks(first_key,(),(a,b),'Add waypoint')
    window.profiles.setCurrentRow(4)
    second_key=tool.key()
    c=Mark('waypoint','#ff3030',((4.,1.),),'Second file')
    window.commit_marks(second_key,(),(c,),'Add waypoint')
    window.track_plot.refresh_tracks()
    dots=[x for x in window.track_plot._mark_items if hasattr(x,'points')]
    assert len(dots)==3
    colors=[dot.points()[0].brush().color().name() for dot in dots]
    assert colors.count('#ff3030')==1 and len(set(colors))==2
    window.open_large_map()
    large=window._large_map.map
    monkeypatch.setattr(large,'source_reference',lambda p:'EPSG:3857')
    large.refresh_tracks()
    assert len([x for x in large._mark_items if hasattr(x,'points')])==3
    window.profiles.setCurrentRow(0)
    assert len([x for x in window.track_plot._mark_items if hasattr(x,'points')])==3
    for scope,expected in (('Last waypoint added in this session',['Second file']),
                           ('All waypoints in current file',['First','Last in first']),
                           ('All waypoints in project',['First','Last in first','Second file'])):
        monkeypatch.setattr(QInputDialog,'getItem',lambda *args,s=scope:(s,True))
        dest=tmp_path/(scope.replace(' ','_')+'.kmz')
        monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,p=dest:(str(p),'KMZ (*.kmz)'))
        tool.export_waypoints()
        with ZipFile(dest) as archive:root=ElementTree.fromstring(archive.read('doc.kml'))
        placemarks=root.findall('.//{*}Placemark')
        assert [p.findtext('{*}name') for p in placemarks]==expected
        assert all(p.find('.//{*}Data[@name="SourceFile"]/{*}value').text for p in placemarks)
    from echodzpro.ui.waypoint_context import waypoints
    window._history_step('undo')
    assert waypoints(window,'last')[0][2].label=='Last in first'
    window._history_step('redo')
    assert waypoints(window,'last')[0][2].label=='Second file'
    window._large_map.close()


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_RSD'),reason='Real RSD not configured')
def test_real_paired_sidevu_waypoint_resolves_after_switch(window,tmp_path):
    from pathlib import Path
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.ui.waypoint_context import locate,waypoints
    window.track_plot.set_provider('none')
    project=import_rsd(Path(os.environ['ECHODZPRO_TEST_RSD']),cache_directory=tmp_path).project
    window.attach_project(project)
    entries=window.session.entries
    port=next(e for e in entries if e.profile.source.stream=='rsd:11:2')
    star=next(e for e in entries if e.profile.source.stream=='rsd:13:3')
    pair=window._get_pair((port,star))
    row=next(i for i,(a,b) in enumerate(pair.rows) if a>=0 and port.profile.coordinates.horizontal_valid[a])
    mark=Mark('waypoint','#ff3030',((float(pair.geometry.x.bounds[0]*.5),float(row)),),'RSD point')
    project.set_marks(port.id,True,(mark,))
    entry,paired,record=next(x for x in waypoints(window) if x[2] is mark)
    profile,trace,_=locate(window,entry,paired,record)
    assert profile is port.profile and trace==pair.rows[row,0]
    window.refresh()
    assert len([x for x in window.track_plot._mark_items if hasattr(x,'points')])==1
