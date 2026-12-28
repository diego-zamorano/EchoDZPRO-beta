import numpy as np
import pytest

from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.projects import Entry, Project
from echodzpro.ui.map_model import center_range, trace_at_cursor
from echodzpro.ui.viewer import DistanceAxis, native_value


def test_repeated_fixes_preserve_known_positions():
    axis = DistanceAxis([0., 0., 8., 8., 20., 20., 20.])
    np.testing.assert_array_equal(axis.coordinate(np.arange(7)), [0, 4, 8, 14, 20, 20, 20])
    assert axis.position(20.) == 4
    assert axis.window(axis.bounds) == (0, 7)
    np.testing.assert_equal(axis.trace_coordinate(np.arange(7)), [0, 4, 8, 14, 20, np.nan, np.nan])


def test_reduced_pixels_leave_even_subpixel_gps_gap_blank():
    axis = DistanceAxis([0., 1., np.nan, 1.001, 10.])
    columns, bounds, blank = axis.raster(axis.bounds, (0, 5), 4)
    assert 2 not in columns
    edges = np.linspace(*bounds, len(columns) + 1)
    np.testing.assert_array_equal(blank, (edges[:-1] < 1.00075) & (edges[1:] > 1.00025))
    assert blank.any() and (~blank).any()


def test_settings_menu_warps_section_without_changing_native_records(qtbot):
    from echodzpro.ui.main import MainWindow

    profile = Profile(source=SourceIdentity("b" * 64, "test:seismic"), modality="Seismics",
                      amplitudes=np.tile(np.arange(5, dtype=np.float32), (12, 1)),
                      record_ids=[17, 31, 52, 96, 121], amplitude_unit="counts",
                      sample_axes=[Axis("two_way_time", np.arange(12.), "ms")],
                      trace_axes=[Axis("distance", [0, 0, 4, 24, 24], "m")])
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.show()
    window.attach_project(Project([Entry.create("test", "seismic.txt", profile)]), demo=True)
    settings = next(a.menu() for a in window.menuBar().actions() if a.text() == "&Settings")
    view = next(a.menu() for a in window.menuBar().actions() if a.text() == "&View")
    assert window._horizontal_axis_menu.menuAction() in settings.actions()
    assert window._horizontal_axis_menu.menuAction() not in view.actions()
    assert all(window.actions[key] not in view.actions()
               for key in ("individual_sidevu", "sidevu_overview", "recorded_bottom"))
    plot = window.plot
    window.actions["distance_axis"].trigger()
    g = plot.display_geometry
    assert plot.distance_axis and window.actions["distance_axis"].isChecked()
    np.testing.assert_array_equal(g.x.coordinate([0, 1, 2, 3, 4]), [0, 2, 4, 24, 24])
    assert native_value(profile, g, 4., 1.)[:3] == (2, 1, 2)
    assert trace_at_cursor(g, 24., 1., None, profile)[1] == 3
    assert np.count_nonzero(plot.frame.trace_indices == 2) > 3 * np.count_nonzero(plot.frame.trace_indices == 1)
    ranges = center_range(g, ((0., 2.), (0., 2.)), 2)
    assert np.mean(ranges[0]) == pytest.approx(4.)
    assert plot.canonical_annotation((4., 1.)) == (2., 1.)
    assert plot.displayed_annotation((2., 1.)) == (4., 1.)
    window.actions["add"].trigger()
    if plot.picking_tool.mode != "manual":
        window.actions["pick_manual"].trigger()
    picking = plot.picking_tool
    picking.select(2., 3.)
    picking.select(24., 7.)
    assert picking.anchors == [(1, 3), (3, 7)]
    window.actions["trace_axis"].trigger()
    assert not plot.distance_axis and window.actions["trace_axis"].isChecked()
    assert picking.anchors == [(1, 3), (3, 7)]
    assert picking.accept()
    picks = window.session.selected_horizon.picks
    assert set(picks) == {profile.key_at(j) for j in (1, 2, 3)}
    assert plot.getViewBox().viewRange()[0] == pytest.approx([-.5, 4.5])
    assert native_value(profile, plot.display_geometry, 4., 1.)[:3] == (4, 1, 4)


@pytest.mark.parametrize(("modality", "sample_kind", "sample_unit"), [
    ("Seismics", "two_way_time", "ms"),
    ("GPR", "two_way_time", "ns"),
    ("Airborne radar", "two_way_time", "ns"),
    ("Traditional", "depth", "m"),
    ("ClearVu", "depth", "m"),
])
def test_gps_gap_is_blank_in_horizontal_sections(qtbot, modality, sample_kind, sample_unit):
    from echodzpro.ui.qt_viewer import ProfilePlot

    profile = Profile(source=SourceIdentity("c" * 64, "test"), modality=modality,
                      amplitudes=np.ones((16, 5)), record_ids=[17, 31, 52, 96, 121],
                      amplitude_unit="counts", sample_axes=[Axis(sample_kind, np.arange(16.), sample_unit)],
                      coordinates=NativeCoordinates([0., 10., np.nan, 40., 50.], np.zeros(5),
                                                    x_unit="m", y_unit="m"))
    plot = ProfilePlot()
    qtbot.addWidget(plot, before_close_func=lambda widget: widget.stop())
    plot.show()
    plot.set_profile(profile)
    assert plot._distance is None
    assert plot.can_use_distance_axis
    plot.set_distance_axis(True)
    g = plot.display_geometry
    assert plot.distance_axis and "lower bounds" in plot.getAxis("bottom").labelText
    assert np.all(np.isnan(plot.frame.data[:, plot.frame.trace_indices == 2]))
    assert native_value(profile, g, 25., 3.) is None
    assert trace_at_cursor(g, 25., 3., None, profile) is None
    if modality == "Airborne radar":
        from echodzpro.airborne_surface import SurfaceReference
        plot.set_airborne_surface_reference(
            SurfaceReference([profile.key_at(i) for i in range(5)], np.ones(5)))
        assert plot.airborne_surface_active and plot.distance_axis
        assert plot._surface_view.trace_at(25., 3., plot.frame) is None
        assert np.all(np.isnan(plot.frame.data[:, plot.frame.trace_indices == -1]))
        plot.set_airborne_surface_reference(None)
        assert not plot.airborne_surface_active and plot.distance_axis
    plot.set_distance_axis(False)
    assert native_value(profile, plot.display_geometry, 2., 3.)[:2] == (2, 3)


def test_missing_terminal_fix_cannot_define_extent():
    from echodzpro.distances import display_distance_with_gaps
    profile = Profile(source=SourceIdentity("d" * 64, "test"), modality="Seismics",
                      amplitudes=np.ones((2, 3)), record_ids=[1, 2, 3], amplitude_unit="counts",
                      sample_axes=[Axis("two_way_time", [0, 1], "ms")],
                      coordinates=NativeCoordinates([0., 1., np.nan], np.zeros(3),
                                                    x_unit="m", y_unit="m"))
    distance, note = display_distance_with_gaps(profile)
    assert distance is None
    assert "either end" in note


@pytest.mark.parametrize(("modality", "kind", "unit"), [
    ("Seismics", "two_way_time", "ms"),
    ("GPR", "two_way_time", "ns"),
    ("Airborne radar", "two_way_time", "ns"),
    ("Traditional", "depth", "m"),
    ("ClearVu", "depth", "m"),
])
def test_vertical_exaggeration_tracks_axis_conversion(qtbot, modality, kind, unit):
    from echodzpro.ui.qt_viewer import ProfilePlot

    profile = Profile(source=SourceIdentity("e" * 64, "test:axis"), modality=modality,
                      amplitudes=np.ones((51, 11)), record_ids=np.arange(11),
                      amplitude_unit="counts", sample_axes=[Axis(kind, np.arange(51.), unit)],
                      trace_axes=[Axis("distance", np.arange(11.) * 3., "m")])
    plot = ProfilePlot()
    qtbot.addWidget(plot, before_close_func=lambda p: p.stop())
    plot.resize(700, 420)
    plot.show()
    plot.set_profile(profile)
    qtbot.waitExposed(plot)
    plot._set_range(((2., 8.), (5., 40.)))
    before = plot._ratio_for(plot.getViewBox().viewRange())
    assert before is not None
    plot.set_distance_axis(True)
    assert plot.distance_axis
    assert plot._ratio_for(plot.getViewBox().viewRange()) == pytest.approx(before, rel=.01)
    plot._set_ratio_target(1., plot._ratio_for(plot.getViewBox().viewRange()))
    assert plot._ratio_for(plot.getViewBox().viewRange()) == pytest.approx(1., abs=.02)
    plot.set_distance_axis(False)
    assert plot._ratio_for(plot.getViewBox().viewRange()) == pytest.approx(1., abs=.02)


def test_completed_ab_measurement_survives_axis_conversion(qtbot):
    from echodzpro.ui.main import MainWindow

    profile = Profile(source=SourceIdentity("f" * 64, "test:seismic"), modality="Seismics",
                      amplitudes=np.ones((51, 11)), record_ids=np.arange(11),
                      amplitude_unit="counts", sample_axes=[Axis("two_way_time", np.arange(51.), "ms")],
                      trace_axes=[Axis("distance", np.arange(11.) * 3., "m")])
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, "_dirty", False))
    window.show()
    window.attach_project(Project([Entry.create("test", "line.txt", profile)]), demo=True)
    window.actions["measure_ab"].trigger()
    tool = window.plot.measurement
    tool.select(2., 5.)
    assert tool.select(7., 15.) is not None
    record = tool._current()[0]
    value = record["result"].value_m
    before = tuple(record["points"])
    window.actions["distance_axis"].trigger()
    assert record["result"].value_m == value
    assert tuple(record["points"]) == before
    np.testing.assert_allclose(record["line"].getData()[0], [6., 21.])
    window.actions["trace_axis"].trigger()
    np.testing.assert_allclose(record["line"].getData()[0], [2., 7.])
