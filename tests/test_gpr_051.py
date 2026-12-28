import os
from pathlib import Path

import numpy as np
import pytest
from echodzpro.ui.radar_display import RadarDisplay


def test_depth_independent_geometry():
    # 3 m horizontal half-offset and 4 m depth give 10 m total path.
    config = RadarDisplay(30,.2,6)
    np.testing.assert_allclose(config.depth([20,30,59,60,80]),[np.nan,np.nan,np.nan,0,4])
    assert "Depth unavailable" in config.cursor(59)
    assert "TWT 50 ns" in config.cursor(80)
    assert RadarDisplay(0,.168).depth(348) == pytest.approx(29.232)
    assert RadarDisplay(0,.06).depth(348) == pytest.approx(10.44)
    assert np.isnan(RadarDisplay(12,.1).depth(0))
    assert "Depth" not in RadarDisplay().cursor(120)
    with pytest.raises(ValueError):
        RadarDisplay().depth(10)


@pytest.mark.parametrize("values",[(None,.168,1),(0,-1,0),(0,.31,0),(0,.1,-1),
                                   (np.nan,.1,0),(0,None,10),(0,np.inf,0)])
def test_invalid_settings(values):
    with pytest.raises(ValueError):
        RadarDisplay(*values)


def test_gpr_axes_and_map(qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog,QDialogButtonBox,QLineEdit
    from PySide6.QtCore import QPointF
    from echodzpro.ui.main import MainWindow
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.projects.storage import fingerprint
    if not os.getenv("ECHODZPRO_GPR_TXT"):
        pytest.skip("Requires Cipreses A1")
    path = Path(os.environ["ECHODZPRO_GPR_TXT"])
    project = import_recording(path,dat_options=dict(samples=1024,dt_ns=12.5,gps_crs="EPSG:4326")).project
    w = MainWindow()
    qtbot.addWidget(w,before_close_func=lambda widget:setattr(widget,"_dirty",False))
    w.track_plot.set_provider("none")
    w.show()
    qtbot.waitExposed(w)
    w.attach_project(project)
    plot = w.plot
    src = plot.profile
    initial = fingerprint(src)
    left,right,bottom = (plot.getAxis(axis) for axis in ("left","right","bottom"))
    assert right.isVisible() and "Instrument" in left.labelText
    assert "Ice equivalent" in right.labelText and "0.168 m/ns" in right.labelText
    assert right.tickStrings([100],1,1)==["8.4"]
    assert "Trace position" in bottom.labelText
    w.actions["distance_axis"].trigger()
    assert plot.distance_axis and bottom.labelText == "Distance (m)"
    assert w.track_plot.projected and len(w.track_plot.active_track.x)==1002
    assert w.actions["gpr_display"].isEnabled() and not w.actions["seismic_display"].isEnabled()
    before = plot.getViewBox().viewRange()
    def accept(dialog):
        edits = dialog.findChildren(QLineEdit)
        for edit,value in zip(edits,("30","0,2","6"),strict=True):
            edit.setText(value)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()
        return dialog.result()
    monkeypatch.setattr(QDialog,"exec",accept)
    w.actions["gpr_display"].trigger()
    assert right.isVisible() and "0.2 m/ns" in right.labelText
    assert right.tickStrings([59,80],1,1)==["","4"]
    assert left.tickStrings([80],1,1)==["50"]
    np.testing.assert_allclose(plot.getViewBox().viewRange(),before)
    plot.move(zoom=(4,2))
    qtbot.wait(100)
    assert w.track_plot._last_box is not None
    track = w.track_plot.active_track
    w.track_plot.show_overview()
    qtbot.wait(50)
    point = w.track_plot.getViewBox().mapViewToScene(QPointF(track.x[750],track.y[750]))
    old = np.array(plot.getViewBox().viewRange())
    w.track_plot._navigate_click(point)
    moved = np.array(plot.getViewBox().viewRange())
    np.testing.assert_allclose(moved[1],old[1])
    np.testing.assert_allclose(np.diff(moved[0]),np.diff(old[0]))
    assert np.mean(moved[0]) == pytest.approx(float(plot.display_geometry.x.coordinate(750)),abs=1.)
    w.actions["trace_axis"].trigger()
    plot.set_profile(None)
    assert left.mapper is None and not right.isVisible()
    plot.set_profile(src)
    assert plot.radar_display == RadarDisplay(30,.2,6)
    g=plot.display_geometry
    point=plot.getViewBox().mapViewToScene(QPointF(g.x.origin+20*g.x.step,125))
    plot._cursor(point)
    assert "TWT 95 ns" in plot.value_notice.text()
    assert "Trace 21" in plot.value_notice.text()
    plot.set_radar_display(RadarDisplay(velocity=None, distance=False))
    assert not right.isVisible() and "Trace position" in bottom.labelText
    assert fingerprint(src)==initial
    csv = np.loadtxt(path.with_suffix(".csv"),delimiter=",")
    planar = np.linalg.norm(np.diff(csv[:,:2],axis=0),axis=1).sum()
    assert planar == pytest.approx(722.3,abs=.01)
    assert plot._distance[-1] == pytest.approx(692.665,abs=.001)
