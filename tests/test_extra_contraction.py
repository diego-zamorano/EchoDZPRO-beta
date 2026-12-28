import numpy as np
import pytest

from echodzpro.domain import Axis, Modality, Profile, SourceIdentity
from echodzpro.ui.qt_viewer import ProfilePlot


@pytest.mark.parametrize('modality', [Modality.SEISMICS, Modality.SIDEVU])
def test_extra_contraction_axes_and_exaggeration(qtbot, modality):
    p=Profile(source=SourceIdentity('a'*64,'test'),modality=modality,
              amplitudes=np.arange(61*21,dtype=np.float32).reshape(61,21),record_ids=np.arange(21),
              amplitude_unit='counts',sample_axes=[Axis('slant_range' if modality is Modality.SIDEVU else 'two_way_time',
              np.arange(61.),'m' if modality is Modality.SIDEVU else 'ms')],
              trace_axes=[Axis('distance',np.arange(21)*2.,'m')])
    before=p.amplitudes.copy()
    plot=ProfilePlot();qtbot.addWidget(plot,before_close_func=lambda p:p.stop())
    plot.resize(700,420);plot.show();plot.set_profile(p);qtbot.waitExposed(plot)
    plot.reset_view()
    initial=np.asarray(plot.getViewBox().viewRange(),float)
    ratio=plot._ratio_for(initial)
    assert ratio is not None and plot.ratio_label.accessibleName().startswith('V.E')
    plot.shrink_screen_axis(0)
    np.testing.assert_allclose(plot.getViewBox().viewRange(),initial)
    plot.shrink_screen_axis(0)
    x=np.asarray(plot.getViewBox().viewRange(),float)
    assert x[0,1]-x[0,0] == pytest.approx((initial[0,1]-initial[0,0])*1.25)
    assert x[0,0] < plot.display_geometry.bounds[0][0] and x[0,1] > plot.display_geometry.bounds[0][1]
    assert plot._ratio_for(x) == pytest.approx(ratio*1.25,rel=1e-6)
    plot.shrink_screen_axis(1)
    np.testing.assert_allclose(plot.getViewBox().viewRange(),x)
    plot.shrink_screen_axis(1)
    xy=np.asarray(plot.getViewBox().viewRange(),float)
    assert xy[1,1]-xy[1,0] == pytest.approx((initial[1,1]-initial[1,0])*1.25)
    assert plot._ratio_for(xy) == pytest.approx(ratio,rel=1e-6)
    np.testing.assert_array_equal(p.amplitudes,before)
    saved=tuple(map(tuple,xy))
    other=Profile(source=SourceIdentity('c'*64,'test'),modality=modality,
                  amplitudes=p.amplitudes,record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,
                  sample_axes=p.sample_axes,trace_axes=p.trace_axes)
    plot.set_profile(other)
    native_saved=((saved[0][0]*2,saved[0][1]*2),saved[1]) if modality is Modality.SEISMICS else saved
    plot.set_profile(p,viewport=native_saved)
    np.testing.assert_allclose(plot.getViewBox().viewRange(),saved)
    plot.reset_view()
    np.testing.assert_allclose(plot.getViewBox().viewRange(),initial)
    assert plot._margin_zoom == [False,False]


def test_shrink_buttons_red_at_boundary(qtbot):
    from echodzpro.ui.main import MainWindow
    w=MainWindow(); qtbot.addWidget(w); w.open_demo()
    w.actions['reset_view'].trigger()
    assert '#d76666' in w._shrink_buttons[0].styleSheet()
    initial=w.plot.getViewBox().viewRange()[0]
    w.actions['shrink_h'].trigger()
    assert w.plot.getViewBox().viewRange()[0]==pytest.approx(initial)
    w.actions['shrink_h'].trigger()
    expanded=w.plot.getViewBox().viewRange()[0]
    assert expanded[1]-expanded[0] > initial[1]-initial[0]
    assert '#d76666' in w._shrink_buttons[0].styleSheet()
    w.actions['stretch_h'].trigger(); w.actions['stretch_h'].trigger()
    assert w._shrink_buttons[0].styleSheet()==''


def test_axis_conversion_preserves_proportional_empty_margins():
    from echodzpro.ui.viewer import DisplayAxis,DistanceAxis
    trace=DisplayAxis(4,0.,1.,'Trace number')
    distance=DistanceAxis(np.array([0.,1.,3.,6.]))
    old=(-1.5,4.5)
    converted=ProfilePlot._convert_visible_x(old,trace,distance)
    restored=ProfilePlot._convert_visible_x(converted,distance,trace)
    np.testing.assert_allclose(restored,old)


@pytest.mark.parametrize('background, expected', [('k',(0,0,0)),('w',(255,255,255))])
def test_extra_margins_follow_plot_background(qtbot, background, expected):
    from PySide6.QtCore import QPointF
    p=Profile(source=SourceIdentity('b'*64,'test'),modality=Modality.SEISMICS,
              amplitudes=np.ones((61,21)),record_ids=np.arange(21),amplitude_unit='counts',
              sample_axes=[Axis('two_way_time',np.arange(61.),'ms')],
              trace_axes=[Axis('distance',np.arange(21)*2.,'m')])
    plot=ProfilePlot(); qtbot.addWidget(plot,before_close_func=lambda p:p.stop())
    plot.resize(700,420);plot.setBackground(background);plot.show();plot.set_profile(p);qtbot.waitExposed(plot)
    plot.reset_view();plot.shrink_screen_axis(0);plot.shrink_screen_axis(0)
    (left,_), (bottom,top)=plot.getViewBox().viewRange()
    data_left=plot.display_geometry.bounds[0][0]
    point=QPointF((left+data_left)/2,(bottom+top)/2)
    xy=plot.mapFromScene(plot.getViewBox().mapViewToScene(point))
    qtbot.wait(100)
    color=plot.viewport().grab().toImage().pixelColor(xy)
    assert (color.red(),color.green(),color.blue()) == expected


def test_real_sidevu_extra_contraction(qtbot, tmp_path):
    import hashlib,os
    from pathlib import Path
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.ui.paired import PairView
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name: pytest.skip('Real RSD not configured')
    path=Path(name)
    def digest():
        with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest()
    project=import_rsd(path,cache_directory=tmp_path).project
    port=next(e.profile for e in project.entries if e.profile.source.stream=='rsd:11:2')
    star=next(e.profile for e in project.entries if e.profile.source.stream=='rsd:13:3')
    pair=PairView.create(port,star)
    plot=ProfilePlot();qtbot.addWidget(plot,before_close_func=lambda p:p.stop())
    plot.resize(700,420);plot.show();plot.set_profile(port,pair=pair,processing=(None,None));qtbot.waitExposed(plot)
    from echodzpro.distances import cumulative_distance
    plot._distance_source=(port,'EPSG:4326')
    plot.update_track_distance(*cumulative_distance(port,'EPSG:4326'))
    plot.reset_view(); base=np.asarray(plot.getViewBox().viewRange())
    r=plot._ratio_for(base); assert r is not None
    plot.shrink_screen_axis(0);plot.shrink_screen_axis(0)
    new=np.asarray(plot.getViewBox().viewRange())
    assert new[0,1]-new[0,0] == pytest.approx((base[0,1]-base[0,0])*1.25)
    assert plot._ratio_for(new) == pytest.approx(r*1.25,rel=1e-6)
    assert digest()==before
