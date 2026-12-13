"""ProfilePlot integration for airborne surface-relative display."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pyqtgraph")
pytest.importorskip("pytestqt")

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QLabel

from echodzpro.airborne_surface import SurfaceReference
from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.ui.qt_viewer import ProfilePlot


def _profile(digest="1", samples=4):
    values = np.arange(samples * 3).reshape(samples, 3)
    mask = np.ones_like(values, dtype=bool)
    mask[1, 0] = False
    return Profile(
        source=SourceIdentity(digest * 64, "air:ad1"), modality="Airborne radar",
        amplitudes=values, valid_mask=mask, record_ids=[20, 30, 40],
        amplitude_unit="counts",
        sample_axes=[Axis("two_way_time", 100. + 10 * np.arange(samples), "ns")],
    )


def _reference(profile, picks=(110., np.nan, 116.)):
    return SurfaceReference([profile.key_at(j) for j in range(3)], picks)


@pytest.fixture
def plot(qtbot):
    widget = ProfilePlot()
    widget.value_notice = QLabel(widget)
    widget.notice = QLabel(widget)
    qtbot.addWidget(widget, before_close_func=lambda p: p.stop())
    widget.resize(640, 420)
    widget.show()
    qtbot.waitUntil(widget.isVisible)
    return widget


def _hover(plot, x, y):
    box = plot.getViewBox()
    plot._cursor(box.mapViewToScene(QPointF(x, y)))
    return plot.value_notice.text()


def test_surface_axes_masked_cursor_and_instrument_zoom_restoration(plot):
    profile = _profile()
    plot.set_profile(profile, viewport=((-0.25, 2.25), (100., 118.)))
    original = plot.instrument_viewport()
    amplitudes = profile.amplitudes.tobytes()
    hovered = []
    plot.trace_hovered.connect(hovered.append)
    reference = _reference(profile)
    plot.set_airborne_surface_reference(reference)

    assert plot.airborne_surface_active
    assert "Surface-relative TWT" in plot.getAxis("left").labelText
    assert "Surface-relative display" in plot.notice.text()
    assert "Instrument time 120 ns" in _hover(plot, 0., 10.)
    assert "Surface-relative TWT 10 ns" in plot.value_notice.text()
    assert hovered[-1] == (profile, 0)
    assert _hover(plot, 0., 0.) == ""
    assert _hover(plot, 1., 0.) == ""
    assert hovered[-1] == (profile, 1)
    assert np.isnan(plot.image.image[:, 1]).all()

    plot.move(zoom=(1.5, 2.))
    relative = plot.getViewBox().viewRange()
    plot.set_airborne_surface_reference(reference)
    assert plot.getViewBox().viewRange() == relative
    plot.set_airborne_surface_reference(None)
    assert not plot.airborne_surface_active
    assert plot.instrument_viewport() == original
    assert plot.getAxis("left").labelText == "TWT (ns)"
    assert "Surface-relative display" not in plot.notice.text()
    assert amplitudes == profile.amplitudes.tobytes()


def test_surface_reduced_cursor_then_detail_and_new_profile(plot, qtbot):
    profile = _profile(samples=1200)
    plot.set_profile(profile)
    plot.set_airborne_surface_reference(_reference(profile, (110., 110., 116.)))
    overview = plot.frame
    assert overview.reduced
    x, y, width, height = overview.rect
    j, row = 2, 92
    raw = overview.data[row, j]
    msg = _hover(plot, x + (j + .5) * width / overview.data.shape[1],
                 y + (row + .5) * height / overview.data.shape[0])
    assert f"Raw: {raw:g}" in msg

    plot._set_range(((-.5, 2.5), (50., 110.)))
    qtbot.waitUntil(lambda: not plot.frame.reduced)
    assert "Instrument time 220 ns" in _hover(plot, 2., 100.)
    plot._set_range(((-.5, 2.5), (500., 600.)))
    assert plot.frame.reduced
    qtbot.waitUntil(lambda: not plot.frame.reduced)
    assert "Instrument time 620 ns" in _hover(plot, 2., 500.)

    other = _profile(digest="2")
    plot.set_profile(other)
    assert not plot.airborne_surface_active
    assert "Instrument time 120 ns" in _hover(plot, 2., 120.)
    with pytest.raises(ValueError, match="belong"):
        plot.set_airborne_surface_reference(_reference(profile))
    assert not plot.airborne_surface_active
    assert plot.profile is other


def test_empty_reduced_preview_distinguishes_available_surface_picks(plot, qtbot):
    traces = 4096
    profile = Profile(
        source=SourceIdentity("1" * 64, "air:ad1"), modality="Airborne radar",
        amplitudes=np.ones((4, traces)), record_ids=np.arange(1, traces + 1),
        amplitude_unit="counts",
        sample_axes=[Axis("two_way_time", [0., 2., 4., 6.], "ns")],
    )
    keys = [profile.key_at(j) for j in range(traces)]
    missing = np.full(traces, np.nan)
    plot.set_profile(profile)
    plot.set_airborne_surface_reference(SurfaceReference(keys, missing))
    assert plot.frame.reduced and np.isnan(plot.frame.data).all()
    assert "No surface picks in this profile" in plot.notice.text()

    picks = missing.copy()
    picks[0] = 2.
    plot.set_airborne_surface_reference(SurfaceReference(keys, picks))
    assert plot.frame.reduced and np.isnan(plot.frame.data).all()
    assert "Surface picks exist, but this preview shows no valid samples" in plot.notice.text()
    plot._set_range(((-.5, .5), plot.display_geometry.y.bounds))
    qtbot.waitUntil(lambda: not plot.frame.reduced)
    assert np.isfinite(plot.frame.data).all()
    assert "no valid samples" not in plot.notice.text()


@pytest.mark.parametrize("active", [False, True])
def test_surface_toggle_rolls_back_after_paint_failure(plot, monkeypatch, active):
    profile = _profile()
    plot.set_profile(profile, viewport=((-0.25, 2.25), (100., 128.)))
    reference = _reference(profile)
    if active:
        plot.set_airborne_surface_reference(reference)
        plot.move(zoom=(1., 1.4))
        plot._render()
    plot._timer.start()
    viewport = plot.getViewBox().viewRange()
    instrument = plot.instrument_viewport()
    geometry = plot.display_geometry
    frame, overview = plot.frame, plot._overview
    image, transform = plot.image.image.copy(), plot.image.transform()
    label, notice = plot.getAxis("left").labelText, plot.notice.text()
    cursor = _hover(plot, 2., 10. if active else 120.)
    original_paint = plot._paint

    def fail_after_paint(candidate):
        original_paint(candidate)
        raise RuntimeError("injected paint failure")

    with monkeypatch.context() as failure:
        failure.setattr(plot, "_paint", fail_after_paint)
        with pytest.raises(RuntimeError, match="injected paint failure"):
            plot.set_airborne_surface_reference(None if active else reference)

    assert plot.airborne_surface_active is active
    assert plot.getViewBox().viewRange() == viewport
    assert plot.instrument_viewport() == instrument
    assert plot.display_geometry is geometry
    assert plot.frame is frame
    assert plot._overview is overview
    assert plot.image.transform() == transform
    np.testing.assert_array_equal(plot.image.image, image)
    assert plot.getAxis("left").labelText == label
    assert plot.notice.text() == notice
    assert plot.value_notice.text() == cursor
    assert plot._timer.isActive()
    plot.set_airborne_surface_reference(None if active else reference)
    assert plot.airborne_surface_active is not active
