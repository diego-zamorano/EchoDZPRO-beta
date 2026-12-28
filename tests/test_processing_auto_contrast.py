import numpy as np

from test_qt_main import window


def test_contrast_tracks_filter_and_stays_stable_on_pan(window, qtbot):
    window.open_demo()
    plot = window.plot
    before = np.asarray(plot._levels)
    window.processing_panel.command(lambda stack: stack.add("Gain", 2))
    np.testing.assert_allclose(plot._levels, before * 2)
    levels = plot._levels
    plot.move(zoom=(2, 2))
    qtbot.wait(100)
    plot.move(pan=(0.1, 0))
    qtbot.wait(100)
    assert plot._levels == levels
    window.palette_control.auto.setChecked(False)
    window.processing_panel.command(lambda stack: stack.add("Gain", 2))
    assert plot._levels == levels
