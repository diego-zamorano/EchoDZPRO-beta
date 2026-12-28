import numpy as np
import pytest
from types import SimpleNamespace
from PySide6.QtWidgets import QMainWindow
from echodzpro.processing import Stack, Operation
from echodzpro.domain import Axis, Modality, Profile, SourceIdentity
from echodzpro.ui.qt_viewer import ProfilePlot
from echodzpro.ui.qt_wiggle import trace_samples, WiggleDialog


def profile(modality=Modality.SEISMICS):
    sonar=modality in (Modality.TRADITIONAL,Modality.SIDEVU)
    x=np.arange(64*3,dtype='f4').reshape(64,3)
    mask=np.ones_like(x,dtype=bool);mask[10:12,1]=False
    return Profile(source=SourceIdentity('a'*64,'rsd:sidevu:starboard' if modality is Modality.SIDEVU else ('rsd:traditional' if sonar else 'bubbles:txt')),
      modality=modality,amplitudes=x,record_ids=np.arange(3),amplitude_unit='counts',valid_mask=mask,
      sample_axes=[Axis('depth' if sonar else 'two_way_time',np.arange(64,dtype=float),'m' if sonar else 'ms')])

@pytest.mark.parametrize('modality',[Modality.SEISMICS,Modality.TRADITIONAL,Modality.SIDEVU])
def test_trace_processed_and_masked(modality):
    p=profile(modality); stack=Stack().add(Operation.GAIN,2.)
    a,y,label=trace_samples(p,stack,1)
    assert len(y)==64 and np.isnan(a[10:12]).all()
    np.testing.assert_allclose(a[:10],p.amplitudes[:10,1]*2)


def test_wiggle_number_and_hover(qtbot):
    p=profile(); entry=SimpleNamespace(profile=p,processing=Stack().add(Operation.GAIN,2.))
    window=QMainWindow(); qtbot.addWidget(window); plot=ProfilePlot(); window.plot=plot
    window.setCentralWidget(plot); window.session=SimpleNamespace(active=entry,entries=[entry]); window.show()
    dlg=WiggleDialog(window); qtbot.addWidget(dlg); dlg.show()
    qtbot.waitUntil(lambda: dlg.worker is None and bool(dlg.graph.listDataItems()),timeout=10000)
    dlg.trace.setValue(2)
    qtbot.waitUntil(lambda:'Trace 2 |' in dlg.info.text(),timeout=10000)
    x,y=dlg.graph.listDataItems()[0].getData(); assert np.isnan(x[10:12]).all()
    dlg.follow.setChecked(True); plot.trace_hovered.emit((p,2))
    qtbot.waitUntil(lambda:'Trace 3 |' in dlg.info.text(),timeout=10000)
    dlg.close(); window.close()

def test_wiggle_cursor_and_viewport_range(qtbot):
    from echodzpro.ui.viewer import geometry
    p=profile(); entry=SimpleNamespace(profile=p,processing=Stack())
    window=QMainWindow(); qtbot.addWidget(window); plot=ProfilePlot(); window.plot=plot
    plot.profile=p; plot.display_geometry=geometry(p)
    window.setCentralWidget(plot); window.session=SimpleNamespace(active=entry,entries=[entry]); window.show()
    plot.getViewBox().setRange(xRange=(0,2),yRange=(10,30),padding=0)
    dlg=WiggleDialog(window); qtbot.addWidget(dlg); dlg.show()
    qtbot.waitUntil(lambda: dlg.worker is None and bool(dlg.graph.listDataItems()),timeout=10000)
    pt=plot.getViewBox().mapViewToScene(pg_point(1,20))
    dlg._cursor_from_scene((pt,))
    assert dlg.marker.isVisible() and dlg.marker.value()==pytest.approx(20)
    dlg.range_mode.setCurrentIndex(1)
    assert dlg.graph.getViewBox().viewRange()[1]==pytest.approx([10,30])
    plot.getViewBox().setYRange(15,25,padding=0)
    assert dlg.graph.getViewBox().viewRange()[1]==pytest.approx([15,25])
    dlg._set_marker(None); assert not dlg.marker.isVisible()
    dlg.range_mode.setCurrentIndex(0)
    assert dlg.graph.getViewBox().autoRangeEnabled()[1]
    dlg.close(); window.close()

def test_wiggle_fits_width_after_resize_and_visible_zoom(qtbot):
    from echodzpro.ui.viewer import geometry
    p=profile(); entry=SimpleNamespace(profile=p,processing=Stack())
    window=QMainWindow(); qtbot.addWidget(window); plot=ProfilePlot(); window.plot=plot
    plot.profile=p; plot.display_geometry=geometry(p)
    window.setCentralWidget(plot); window.session=SimpleNamespace(active=entry,entries=[entry]); window.show()
    plot.getViewBox().setRange(xRange=(0,2),yRange=(20,30),padding=0)
    dlg=WiggleDialog(window); qtbot.addWidget(dlg); dlg.show()
    qtbot.waitUntil(lambda: dlg.worker is None and bool(dlg.graph.listDataItems()),timeout=10000)
    x,y=dlg.graph.listDataItems()[0].getData(); before_x=x.copy(); before_y=y.copy()
    assert dlg.graph.getViewBox().viewRange()[0][0] < 0
    dlg.range_mode.setCurrentIndex(1)
    xr=dlg.graph.getViewBox().viewRange()[0]
    assert xr[0] < 60 and xr[1] > 90
    assert xr[1]-xr[0] < 40
    dlg.graph.setXRange(-1000,1000,padding=0)
    dlg.resize(700,650); qtbot.waitUntil(lambda: dlg.graph.getViewBox().viewRange()[0][1] < 100)
    assert dlg.graph.getViewBox().viewRange()[1]==pytest.approx([20,30])
    np.testing.assert_allclose(x,before_x,equal_nan=True)
    np.testing.assert_allclose(y,before_y,equal_nan=True)
    dlg.range_mode.setCurrentIndex(0)
    assert dlg.graph.getViewBox().viewRange()[0][1] > 180
    dlg.close(); window.close()

def pg_point(x,y):
    from PySide6.QtCore import QPointF
    return QPointF(x,y)

def test_wiggle_sidevu_matches_sample_axis_zoom(qtbot):
    from echodzpro.ui.viewer import geometry
    p=profile(Modality.SIDEVU); entry=SimpleNamespace(profile=p,processing=Stack())
    window=QMainWindow(); qtbot.addWidget(window); plot=ProfilePlot(); window.plot=plot
    plot.profile=p; plot.display_geometry=geometry(p)
    window.setCentralWidget(plot); window.session=SimpleNamespace(active=entry,entries=[entry]); window.show()
    plot.getViewBox().setRange(xRange=(10,30),yRange=(0,2),padding=0)
    dlg=WiggleDialog(window); qtbot.addWidget(dlg); dlg.show()
    qtbot.waitUntil(lambda: dlg.worker is None and bool(dlg.graph.listDataItems()),timeout=10000)
    dlg.range_mode.setCurrentIndex(1)
    assert dlg.graph.getViewBox().viewRange()[1]==pytest.approx([10,30])
    pt=plot.getViewBox().mapViewToScene(pg_point(20,1))
    dlg._cursor_from_scene((pt,)); assert dlg.marker.value()==pytest.approx(20)
    dlg.close(); window.close()

def test_wiggle_surface_time_is_converted_to_instrument_time(qtbot):
    from echodzpro.ui.viewer import geometry
    p=profile(); entry=SimpleNamespace(profile=p,processing=Stack())
    window=QMainWindow(); qtbot.addWidget(window); plot=ProfilePlot(); window.plot=plot
    plot.profile=p; plot.display_geometry=geometry(p)
    window.setCentralWidget(plot); window.session=SimpleNamespace(active=entry,entries=[entry]); window.show()
    dlg=WiggleDialog(window); qtbot.addWidget(dlg); dlg.show()
    qtbot.waitUntil(lambda: dlg.worker is None and bool(dlg.graph.listDataItems()),timeout=10000)
    plot._surface_view=SimpleNamespace(relative_time=lambda trace,time:time-7)
    assert dlg._sample_coordinate(13,0)==20
    plot._surface_view=None
    dlg.close(); window.close()


def test_real_seismic_wiggle_fft(tmp_path):
    import os
    from pathlib import Path
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.filters1d import sample_rate
    path=os.getenv('ECHODZPRO_BALANCE_SGY')
    if not path: pytest.skip('Real seismic profile not configured')
    p=import_recording(Path(path),cache_directory=tmp_path).project.entries[0].profile
    stack=Stack().add(Operation.FFT_BP,(100,700,10))
    j=100
    values,y,label=trace_samples(p,stack,j)
    expected=stack.evaluate(p.amplitudes[:,j:j+1],p.valid_mask[:,j:j+1],fs=sample_rate(p),records=p.record_ids[j:j+1],profile=p)[:,0]
    np.testing.assert_allclose(values,expected,equal_nan=True)
    assert np.isfinite(values).any() and 'ms' in label
    invalid=np.flatnonzero(~p.valid_mask.any(axis=0))
    if len(invalid):
        gap,_,_=trace_samples(p,stack,int(invalid[0])); assert np.isnan(gap).all()
