from dataclasses import replace
import numpy as np
import pytest
from echodzpro.domain import Axis, Modality, Profile, SourceIdentity
from echodzpro.processing import Stack, Operation
from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.spectrum import analyse


def profile(radar=False, mask=None):
    n=2048; fs=80e6 if radar else 8000.; freq=10e6 if radar else 500.
    t=np.arange(n)/fs
    a=np.tile(np.sin(2*np.pi*freq*t)[:,None],(1,3)).astype('f4')
    return Profile(source=SourceIdentity('a'*64,'gpr:txt' if radar else 'bubbles:txt'),
        modality=Modality.GPR if radar else Modality.SEISMICS, amplitudes=a,
        record_ids=np.arange(3), amplitude_unit='counts', valid_mask=mask,
        sample_axes=[Axis('two_way_time',t*(1e9 if radar else 1e3),'ns' if radar else 'ms')])

@pytest.mark.parametrize('radar,peak',[(False,500.),(True,10.)])
def test_frequency_units_psd_and_no_mutation(radar,peak):
    p=profile(radar); before=p.amplitudes.copy(); r=analyse(p)
    assert r.unit==('MHz' if radar else 'Hz')
    assert r.frequency[np.argmax(r.power)]==pytest.approx(peak,rel=1e-8)
    assert np.sum(r.power)*(r.frequency[1]-r.frequency[0])*(1e6 if radar else 1)==pytest.approx(.5,rel=.01)
    np.testing.assert_array_equal(p.amplitudes,before)


def test_mask_selection_and_gain():
    mask=np.ones((2048,3),dtype=bool); mask[100,0]=False
    p=profile(mask=mask)
    r=analyse(p); assert r.windows==2 and r.rejected==1
    r2=analyse(p,samples=(0,1024),traces=(1,3))
    assert r2.traces==2 and r2.windows==2
    stack=Stack().add(Operation.GAIN,2.)
    r3=analyse(p,stack,samples=(0,1024),traces=(1,3))
    np.testing.assert_allclose(r3.power,4*r2.power)


def test_reject_unsupported_insufficient_or_cancelled():
    p=profile()
    with pytest.raises(ValueError,match='8 native'): analyse(p,samples=(0,7))
    token=CancellationToken(); token.cancel()
    with pytest.raises(Cancelled): analyse(p,token=token)
    q=Profile(source=SourceIdentity('b'*64,'rsd:traditional'),modality=Modality.TRADITIONAL,
        amplitudes=np.ones((64,2)),record_ids=np.arange(2),amplitude_unit='counts',
        sample_axes=[Axis('depth',np.arange(64),'m')])
    with pytest.raises(ValueError,match='RSD'): analyse(q)

def test_spectrum_dialog_roi_and_worker(qtbot):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QMainWindow
    from echodzpro.ui.qt_spectrum import SpectrumDialog
    from echodzpro.ui.qt_viewer import ProfilePlot
    from echodzpro.ui.viewer import geometry
    p=profile(); window=QMainWindow(); qtbot.addWidget(window)
    plot=ProfilePlot(); plot.display_geometry=geometry(p)
    window.setCentralWidget(plot); window.plot=plot
    window.session=SimpleNamespace(active=SimpleNamespace(profile=p,processing=Stack()))
    window.show()
    plot.getViewBox().setRange(xRange=(0,2), yRange=(0,255.875), padding=0)
    dlg=SpectrumDialog(window); qtbot.addWidget(dlg); dlg.show()
    dlg.scope.setCurrentIndex(2)
    from PySide6.QtCore import QPointF, Qt
    vb=plot.getViewBox()
    start=plot.mapFromScene(vb.mapViewToScene(QPointF(.1,20)))
    end=plot.mapFromScene(vb.mapViewToScene(QPointF(1.9,220)))
    qtbot.mousePress(plot.viewport(),Qt.MouseButton.LeftButton,pos=start)
    qtbot.mouseMove(plot.viewport(),end)
    qtbot.mouseRelease(plot.viewport(),Qt.MouseButton.LeftButton,pos=end)
    assert dlg.roi is not None
    assert len(dlg.roi.getHandles())==4
    qtbot.waitUntil(lambda:dlg.worker is None and dlg.last_result is not None,timeout=15000)
    assert 'valid windows' in dlg.info.text()
    assert dlg.graph.listDataItems()
    old=dlg.last_result
    assert dlg.last_context['scope']=='Selection'
    assert dlg.last_context['data']=='Visible processing'
    assert dlg.last_context['source_sha256']==p.source.sha256
    dlg.roi.setSize([1.0,100.0])
    assert dlg.last_result is None and dlg.last_context is None
    qtbot.waitUntil(lambda:dlg.worker is None and dlg.last_result is not None and dlg.last_result is not old,timeout=15000)
    dlg.close()

def test_surface_relative_selection_is_not_misinterpreted(qtbot):
    from types import SimpleNamespace
    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QMainWindow
    from echodzpro.ui.qt_spectrum import SpectrumDialog
    from echodzpro.ui.qt_viewer import ProfilePlot
    from echodzpro.ui.viewer import geometry
    p=profile(); window=QMainWindow(); qtbot.addWidget(window)
    plot=ProfilePlot(); plot.display_geometry=geometry(p)
    window.setCentralWidget(plot); window.plot=plot
    window.session=SimpleNamespace(active=SimpleNamespace(profile=p,processing=Stack()))
    d=SpectrumDialog(window); qtbot.addWidget(d); d.scope.setCurrentIndex(2)
    d._stop_drawing(); d._set_selection(QPointF(.1,20),QPointF(1.9,200))
    plot._surface_view=object()
    with pytest.raises(ValueError,match='surface-relative'):d._bounds()
    plot._surface_view=None; d.close()

def test_moving_roi_cancels_stale_calculation(qtbot,monkeypatch):
    import time
    from types import SimpleNamespace
    from PySide6.QtCore import QPointF
    from PySide6.QtWidgets import QMainWindow
    import echodzpro.ui.qt_spectrum as gui
    from echodzpro.ui.qt_viewer import ProfilePlot
    from echodzpro.ui.viewer import geometry
    original=gui.analyse
    def slow(profile,stack,*,samples,traces,trace_mask,token,progress):
        for _ in range(15):
            time.sleep(.01); token.check()
        return original(profile,stack,samples=samples,traces=traces,trace_mask=trace_mask,token=token,progress=progress)
    monkeypatch.setattr(gui,'analyse',slow)
    p=profile(); window=QMainWindow(); qtbot.addWidget(window)
    plot=ProfilePlot(); plot.display_geometry=geometry(p)
    window.setCentralWidget(plot); window.plot=plot
    window.session=SimpleNamespace(active=SimpleNamespace(profile=p,processing=Stack()))
    d=gui.SpectrumDialog(window); qtbot.addWidget(d); d.show(); d.scope.setCurrentIndex(2)
    d._stop_drawing(); d._set_selection(QPointF(.1,20),QPointF(1.9,220))
    qtbot.waitUntil(lambda:d.worker is not None and d.worker.isRunning(),timeout=5000)
    d.roi.setSize([1.,100.])
    qtbot.waitUntil(lambda:d.worker is None and d.last_result is not None,timeout=10000)
    assert d.last_context['samples']==d._bounds()[0]
    assert d.last_context['traces']==d._bounds()[1]
    d.close(); window.close()


def test_distance_axis_bounds_and_mask(qtbot):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QMainWindow
    from echodzpro.ui.qt_spectrum import SpectrumDialog
    from echodzpro.ui.qt_viewer import ProfilePlot
    from echodzpro.ui.viewer import geometry, DistanceAxis
    p=profile(); window=QMainWindow(); qtbot.addWidget(window)
    plot=ProfilePlot(); plot.display_geometry=replace(geometry(p),x=DistanceAxis([0.,np.nan,100.]))
    window.setCentralWidget(plot); window.plot=plot
    window.session=SimpleNamespace(active=SimpleNamespace(profile=p,processing=Stack()))
    window.show(); plot.getViewBox().setRange(xRange=(-1,101),yRange=(0,255.875),padding=0)
    dlg=SpectrumDialog(window); qtbot.addWidget(dlg); dlg.show(); dlg.scope.setCurrentIndex(1)
    dlg.calculate(); qtbot.waitUntil(lambda:dlg.worker is None,timeout=15000)
    assert dlg.info.text().startswith('2 traces;')
    dlg.close()

def test_close_cancels_worker_without_destroying_window(qtbot,monkeypatch):
    import time
    from types import SimpleNamespace
    from PySide6.QtWidgets import QMainWindow
    import echodzpro.ui.qt_spectrum as gui
    from echodzpro.ui.qt_viewer import ProfilePlot
    from echodzpro.ui.viewer import geometry
    def slow(profile,stack,*,samples,traces,trace_mask,token,progress):
        for _ in range(100):
            time.sleep(.01); token.check()
        raise AssertionError('Cancellation did not happen')
    monkeypatch.setattr(gui,'analyse',slow)
    p=profile(); window=QMainWindow(); qtbot.addWidget(window)
    plot=ProfilePlot(); plot.display_geometry=geometry(p)
    window.setCentralWidget(plot); window.plot=plot
    window.session=SimpleNamespace(active=SimpleNamespace(profile=p,processing=Stack()))
    window.show(); dlg=gui.SpectrumDialog(window); qtbot.addWidget(dlg); dlg.show()
    dlg.calculate(); qtbot.waitUntil(lambda:dlg.worker is not None and dlg.worker.isRunning())
    window.close(); assert window.isVisible()
    qtbot.waitUntil(lambda:dlg.worker is None,timeout=5000)
    assert dlg.info.text()=='Cancelled.'
    dlg.close(); window.close()

def test_spectrum_reflects_visible_filter_and_original_stays_unchanged():
    p=profile(); baseline=analyse(p)
    lowpass=Stack().add(Operation.FFT_BP,(100.,250.,10.))
    filtered=analyse(p,lowpass)
    assert filtered.power.max() < baseline.power.max()*1e-3
    again=analyse(p)
    np.testing.assert_array_equal(baseline.power,again.power)

def test_single_trace_and_log_scale(qtbot):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QMainWindow
    from echodzpro.ui.qt_spectrum import SpectrumDialog
    from echodzpro.ui.qt_viewer import ProfilePlot
    from echodzpro.ui.viewer import geometry
    p=profile(); window=QMainWindow(); qtbot.addWidget(window)
    plot=ProfilePlot(); plot.display_geometry=geometry(p)
    window.setCentralWidget(plot); window.plot=plot
    window.session=SimpleNamespace(active=SimpleNamespace(profile=p,processing=Stack()))
    dialog=SpectrumDialog(window); qtbot.addWidget(dialog)
    dialog.scope.setCurrentIndex(3); dialog.trace_number.setValue(2)
    assert dialog._bounds()==((0,2048),(1,2))
    dialog.log_scale.setChecked(True)
    assert dialog.graph.plotItem.ctrl.logYCheck.isChecked()
    dialog.calculate(); qtbot.waitUntil(lambda:dialog.worker is None,timeout=15000)
    assert dialog.info.text().startswith('1 traces;')
    dialog.close()

def test_processing_change_invalidates_spectrum_and_export(qtbot):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QMainWindow
    from echodzpro.ui.qt_spectrum import SpectrumDialog
    from echodzpro.ui.qt_viewer import ProfilePlot
    from echodzpro.ui.viewer import geometry
    p=profile(); entry=SimpleNamespace(profile=p,processing=Stack())
    window=QMainWindow(); qtbot.addWidget(window);plot=ProfilePlot();plot.display_geometry=geometry(p)
    window.setCentralWidget(plot);window.plot=plot;window.session=SimpleNamespace(active=entry)
    window.show();dialog=SpectrumDialog(window);qtbot.addWidget(dialog);dialog.show()
    dialog.calculate();qtbot.waitUntil(lambda:dialog.worker is None and dialog.last_result is not None,timeout=10000)
    assert dialog.controls.export.isEnabled()
    entry.processing=Stack().add(Operation.GAIN,2.)
    dialog._sync_context()
    assert dialog.last_result is None and not dialog.controls.export.isEnabled()
    assert 'processing changed' in dialog.info.text()
    dialog.close();window.close()
