import numpy as np
import pytest

from echodzpro.domain import Axis, Modality, NativeCoordinates, Profile, SourceIdentity
from echodzpro.ui.aspect_ratio import profile_ratio, paired_distance
from echodzpro.ui.radar_display import RadarDisplay
from echodzpro.ui.seismic_display import SeismicDisplay
from echodzpro.ui.viewer import DisplayAxis, Geometry


TRACE = DisplayAxis(21, 0., 1., "Trace number")
TRACK = np.arange(TRACE.count) * 2.
PIXELS = (400, 300)


def test_paired_sidevu_distance_uses_each_displayed_row_without_filling_gaps():
    from types import SimpleNamespace
    port=NativeCoordinates([0.,2.,4.],[0.,0.,0.],x_unit='m',y_unit='m')
    star=NativeCoordinates([1.,3.,5.],[0.,0.,0.],x_unit='m',y_unit='m')
    rows=np.array([[0,-1],[-1,0],[1,-1],[-1,1],[2,-1],[-1,2]])
    pair=SimpleNamespace(profiles=[SimpleNamespace(coordinates=port),SimpleNamespace(coordinates=star)], rows=rows)
    np.testing.assert_allclose(paired_distance(pair),np.arange(6.))
    missing=NativeCoordinates([1.,np.nan,5.],[0.,0.,0.],x_unit='m',y_unit='m')
    pair.profiles[1]=SimpleNamespace(coordinates=missing)
    assert paired_distance(pair) is None


def test_sidevu_pair_ratio_and_click_to_set(qtbot, monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QInputDialog, QMessageBox
    from echodzpro.domain.profile import PingDepth
    from echodzpro.ui.paired import PairView
    from echodzpro.ui.qt_viewer import ProfilePlot
    count=21
    coords=NativeCoordinates(np.arange(count)*2.,np.zeros(count),x_unit='m',y_unit='m')
    depth=PingDepth(np.zeros(count),np.full(count,20.),np.full(count,41),np.ones(count))
    def channel(stream):
        return Profile(source=SourceIdentity('a'*64,stream),modality=Modality.SIDEVU,
            amplitudes=np.ones((41,count),dtype=np.float32),record_ids=np.arange(count),
            amplitude_unit='counts',coordinates=coords,ping_depth=depth,
            trace_axes=[Axis('acquisition_time',np.arange(count)*100.,'ms')])
    port,star=channel('rsd:11:2'),channel('rsd:13:3')
    pair=PairView.create(port,star)
    plot=ProfilePlot(); qtbot.addWidget(plot,before_close_func=lambda p:p.stop()); plot.resize(700,420); plot.show()
    plot.set_profile(port,pair=pair,processing=(None,None)); qtbot.waitExposed(plot)
    assert plot.ratio_label.isVisible() and 'N/A' not in plot.ratio_label.accessibleName()
    assert 'slant range' in plot.ratio_label.accessibleDescription()
    assert float(plot.ratio_label.accessibleName().split()[-1].rstrip('×')) == pytest.approx(2.,abs=.02)
    monkeypatch.setattr(QInputDialog,'getDouble',lambda *a:(1.,True))
    monkeypatch.setattr(QMessageBox,'information',lambda *a:None)
    qtbot.mouseClick(plot.ratio_label,Qt.LeftButton)
    assert float(plot.ratio_label.accessibleName().split()[-1].rstrip('×')) == pytest.approx(1.,abs=.02)


def test_metric_section_exaggeration_and_zoom():
    g = Geometry(TRACE, DisplayAxis(31, 0., 1., "Depth (m)"), False)
    assert profile_ratio(Modality.TRADITIONAL, g, ((0, 20), (0, 30)), PIXELS, TRACK) == 1
    assert profile_ratio(Modality.TRADITIONAL, g, ((0, 20), (0, 15)), PIXELS, TRACK) == 2
    assert profile_ratio(Modality.TRADITIONAL, g, ((0, 10), (0, 30)), PIXELS, TRACK) == .5
    assert profile_ratio(Modality.TRADITIONAL, g, ((0, 20), (0, 30)), PIXELS, None) is None
    slant = Geometry(DisplayAxis(41, 0., 1., "Slant range (m)"), TRACE, True)
    assert profile_ratio(Modality.SIDEVU, slant, ((0, 40), (0, 20)), PIXELS, TRACK) == .75
    assert profile_ratio(Modality.SIDEVU, slant, ((0, 40), (0, 20)), PIXELS, None) is None
    assert profile_ratio(Modality.SIDEVU, slant, ((0, 40), (0, 10)), PIXELS, TRACK) == 1.5
    assert profile_ratio(Modality.SIDEVU, slant, ((0, 20), (0, 20)), PIXELS, TRACK) == .375


def test_irregular_trace_spacing_exaggeration_matches_distance_view():
    from echodzpro.ui.viewer import DistanceAxis
    distances = np.array([0., 1., 4., 10., 15.])
    y = DisplayAxis(11, 0., 1., "Depth (m)")
    trace = Geometry(DisplayAxis(5, 0., 1., "Trace number"), y, False)
    metres = Geometry(DistanceAxis(distances), y, False)
    trace_ratio = profile_ratio(Modality.TRADITIONAL, trace, ((1., 3.), (0., 10.)),
                                PIXELS, distances)
    metric_ratio = profile_ratio(Modality.TRADITIONAL, metres, ((1., 10.), (0., 10.)),
                                 PIXELS, distances)
    assert trace_ratio == pytest.approx(.675)
    assert metric_ratio == pytest.approx(.675)


def test_ratio_with_gps_gaps_uses_adjacent_measured_segments_only():
    g=Geometry(TRACE,DisplayAxis(31,0.,1.,'Depth (m)'),False)
    distance=TRACK.copy();distance[5:8]=np.nan
    assert profile_ratio(Modality.TRADITIONAL,g,((0,20),(0,30)),PIXELS,distance)==pytest.approx(1.)
    assert profile_ratio(Modality.TRADITIONAL,g,((5,7),(0,30)),PIXELS,distance) is None
    invalid=distance.copy();invalid[10]=invalid[9]-1
    assert profile_ratio(Modality.TRADITIONAL,g,((0,20),(0,30)),PIXELS,invalid) is None


def test_ratio_indicator_labels_gps_gap_estimate(qtbot):
    from echodzpro.ui.qt_viewer import ProfilePlot
    xy=np.arange(21,dtype=float)*2.;xy[5:8]=np.nan
    profile=Profile(source=SourceIdentity('a'*64,'test'),modality=Modality.SEISMICS,
                    amplitudes=np.ones((61,21),dtype=np.float32),record_ids=np.arange(21),
                    amplitude_unit='counts',sample_axes=[Axis('two_way_time',np.arange(61.),'ms')],
                    coordinates=NativeCoordinates(xy,np.where(np.isfinite(xy),0.,np.nan),x_unit='m',y_unit='m'))
    plot=ProfilePlot();qtbot.addWidget(plot,before_close_func=lambda p:p.stop())
    plot.resize(700,420);plot.show();qtbot.waitExposed(plot);plot.set_profile(profile)
    plot._set_range(((0,20),(0,60)))
    assert plot._ratio_for(plot.getViewBox().viewRange()) is not None
    assert plot.ratio_label.accessibleName().startswith('V.E ≈')
    assert 'missing GPS is not reconstructed' in plot.ratio_label.toolTip()


def test_calibrated_time_and_unknown_depth():
    seismic = Geometry(TRACE, DisplayAxis(41, 0., 1., "TWT (ms)"), False)
    viewport = ((0, 20), (0, 40))
    assert profile_ratio(Modality.SEISMICS, seismic, viewport, PIXELS, TRACK,
                         seismic=SeismicDisplay(water_velocity=1500)) == 1
    config = SeismicDisplay(water_velocity=1500, sediment_velocity=4500, bottom_id=1)
    assert profile_ratio(Modality.SEISMICS, seismic, viewport, PIXELS, TRACK,
                         seismic=config, bottom=np.full(TRACE.count, 20.)) == .5
    assert profile_ratio(Modality.SEISMICS, seismic, viewport, PIXELS, TRACK, seismic=config) is None
    radar = Geometry(TRACE, DisplayAxis(601, 0., 1., "TWT (ns)"), False)
    viewport = ((0, 20), (0, 600))
    calibrated = RadarDisplay(zero_ns=0, velocity=.1)
    assert profile_ratio(Modality.GPR, radar, viewport, PIXELS, TRACK, radar=calibrated) == 1
    assert profile_ratio(Modality.GPR, radar, viewport, PIXELS, TRACK,
                         radar=RadarDisplay()) == pytest.approx(1 / 1.68)
    assert profile_ratio(Modality.AIRBORNE, radar, viewport, PIXELS, TRACK,
                         radar=RadarDisplay(velocity=.1)) == 1
    assert profile_ratio(Modality.GPR, radar, viewport, PIXELS, TRACK,
                         radar=RadarDisplay(velocity=None)) is None
    assert profile_ratio(Modality.AIRBORNE, radar, viewport, PIXELS, TRACK) is None


def test_ratio_indicator_tracks_screen_zoom(qtbot, monkeypatch):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QToolTip, QInputDialog, QMessageBox
    from echodzpro.ui.qt_viewer import ProfilePlot

    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.resize(700, 420)
    plot.show()
    profile = Profile(source=SourceIdentity("a" * 64, "test"), modality=Modality.SEISMICS,
                      amplitudes=np.ones((61, 21), dtype=np.float32), record_ids=np.arange(21),
                      amplitude_unit="counts", sample_axes=[Axis("two_way_time", np.arange(61.), "ms")],
                      trace_axes=[Axis("distance", TRACK, "m")])
    plot.set_profile(profile)
    qtbot.waitExposed(plot)
    plot._set_range(((0, 40), (0, 60)))
    label = plot.ratio_label
    assert label.isVisible()

    def shown():
        return float(label.accessibleName().split()[-1].rstrip("×"))

    initial = shown()
    plot.move(zoom=(1., 2.))
    assert shown() == pytest.approx(initial * 2, abs=.015)
    plot.set_seismic_display(SeismicDisplay(water_velocity=3000))
    assert shown() == pytest.approx(initial, abs=.01)
    assert label.x() > plot.width() // 2 and label.y() > plot.height() // 2
    monkeypatch.setattr(QInputDialog, "getDouble", lambda *args: (1., True))
    monkeypatch.setattr(QMessageBox, "information", lambda *args: None)
    qtbot.mouseClick(label, Qt.MouseButton.LeftButton)
    assert shown() == pytest.approx(1., abs=.02)

    side = Profile(source=SourceIdentity("b" * 64, "test"), modality=Modality.SIDEVU,
                   amplitudes=np.ones((61, 21), dtype=np.float32), record_ids=np.arange(21),
                   amplitude_unit="counts", sample_axes=[Axis("slant_range", np.arange(61.), "m")],
                   trace_axes=[Axis("distance", TRACK, "m")])
    plot.set_profile(side)
    assert label.isVisible() and label.accessibleName().startswith("V.E") and label.accessibleName() != "V.E N/A"
    assert not label.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    position = label.geometry().center()
    shown_tooltips = []
    monkeypatch.setattr(QToolTip, "showText", lambda _point, text, _widget: shown_tooltips.append(text))
    assert plot.viewportEvent(QHelpEvent(QEvent.Type.ToolTip, position, plot.viewport().mapToGlobal(position)))
    assert "slant range" in shown_tooltips[0]


@pytest.mark.parametrize("mode", [Modality.TRADITIONAL, Modality.CLEARVU])
def test_rsd_initial_ratio_and_saved_view(qtbot, mode):
    from echodzpro.ui.qt_viewer import ProfilePlot
    plot = ProfilePlot(); qtbot.addWidget(plot, before_close_func=lambda p: p.stop())
    plot.resize(700,420); plot.show(); qtbot.waitExposed(plot)
    profile = Profile(source=SourceIdentity("d" * 64, "rsd:test"), modality=mode,
        amplitudes=np.ones((61,21), dtype=np.float32), record_ids=np.arange(21),
        amplitude_unit="counts", sample_axes=[Axis("depth", np.arange(61.), "m")],
        trace_axes=[Axis("distance", TRACK, "m")])
    plot.set_profile(profile)
    assert plot._ratio_for(plot.getViewBox().viewRange()) == pytest.approx(2.,abs=.02)
    saved = ((0., 40.), (0., 60.))  # native distance coordinates
    plot.set_profile(profile, viewport=saved)
    np.testing.assert_allclose(plot.getViewBox().viewRange(), ((0., 20.), (0., 60.)))
