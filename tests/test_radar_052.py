"""Independent signals and optional comparison with the frozen MATLAB catalog."""
import os
from pathlib import Path

import numpy as np
import pytest
from scipy.io import loadmat
from echodzpro import radar_filters as rf
from echodzpro.processing import Stack,Operation


def test_reference_all_operations():
    path = os.getenv("ECHODZPRO_RADAR_REFERENCE")
    if not path:
        pytest.skip("Requires local reference052/all.mat")
    mat = loadmat(path)
    assert mat["y"].shape == (1024,7,15)
    assert len(rf.LEGACY_OPERATIONS)==15
    for k,op in enumerate(rf.LEGACY_OPERATIONS):
        recipe = Stack().add(op,rf.defaults(op,80e6,1024))
        output = recipe.evaluate(mat["a"],fs=80e6,records=mat["ids"].ravel())
        np.testing.assert_array_equal(output,mat["y"][:,:,k],err_msg=op)


@pytest.mark.parametrize("radar_operation", rf.SHARED_FILTERS)
def test_shared_radar_filters_match_seismic_calculation(radar_operation):
    from echodzpro import filters1d
    fields = rf.PARAMS[radar_operation]
    fs = 80e6
    original = np.random.default_rng(626).normal(size=(512, 5))
    original[241:254, 1] = np.nan
    original[:12, 4] = np.nan
    values = rf.defaults(radar_operation, fs, len(original))
    name, _ = rf.SHARED_FILTERS[radar_operation]
    seismic_values = tuple(value * (1e6 if "(MHz)" in field else 1e-6 if "(ns)" in field else 1.)
                           for value, field in zip(values, fields, strict=True))
    expected = filters1d.apply(name, seismic_values, fs, original)
    stack = Stack().add(radar_operation, values)
    restored = Stack.load(stack.dump())
    actual = restored.evaluate(original, fs=fs)
    np.testing.assert_array_equal(actual, expected)
    assert np.isnan(actual[np.isnan(original)]).all()
    assert np.isfinite(actual).any()


def test_shared_radar_gains_match_calibration_and_preserve_nodata():
    from echodzpro import gains
    fs = 80e6
    data = np.linspace(-10, 20, 400).reshape(200, 2)
    data[55, 1] = np.nan
    result = rf.apply(rf.SHARED_AGC, (200, 20), fs, data)
    np.testing.assert_array_equal(result, gains.apply("AGC-Gain", (.0002, 20), fs, data))
    result = rf.apply(rf.SHARED_GAIN, (1.5, 120, 35), fs, data)
    np.testing.assert_array_equal(result, gains.apply("Gain function", (1.5, .00012, 35), fs, data))
    result = rf.apply(rf.SHARED_NORMALIZE, (18, 2), fs, data)
    np.testing.assert_array_equal(result, gains.apply("Trace normalize", (18, 2), fs, data))
    result = rf.apply(rf.SHARED_DISTANCE, (6, 32718), fs, data, distance=np.array([0., 400.]))
    expected = gains.apply(gains.HORIZONTAL, (6,), fs, data, distance=np.array([0., 400.]))
    np.testing.assert_array_equal(result, expected)
    result = rf.apply(rf.ENERGY_DECAY, (8, 12), fs, data)
    time_us = np.arange(len(data)) / 80.
    expected = data.astype("f4") * (10. ** (np.minimum(8*time_us, 12) / 20.)).astype("f4")[:, None]
    np.testing.assert_array_equal(result, expected)
    with pytest.raises(ValueError, match="gain rate"):
        rf.apply(rf.ENERGY_DECAY, (101, 20), fs, data)


@pytest.mark.parametrize("operation", rf.SHARED_SPATIAL)
def test_shared_radar_spatial_uses_shared_operator_without_crossing_gaps(operation):
    from echodzpro import spatial

    fs = 80e6
    a = np.random.default_rng(14).normal(size=(32, 10))
    a[:, 3] = np.nan
    a[20, 7] = np.nan
    records = [1, 2, 3, 4, 5, 6, 7, 8, 20, 21]
    values = rf.defaults(operation, fs, len(a))
    name = rf.SHARED_SPATIAL[operation]
    shared = tuple(value * (1e-6 if "(ns)" in field else 1.)
                   for value, field in zip(values, rf.PARAMS[operation], strict=True))
    expected = a.copy()
    for columns in (slice(0, 3), slice(4, 7), slice(8, 10)):
        expected[:, columns] = spatial.apply(name, shared, fs, a[:, columns])
    recipe = Stack().add(operation, values)
    actual = Stack.load(recipe.dump()).evaluate(a, fs=fs, records=records)
    np.testing.assert_array_equal(actual, expected)


@pytest.mark.parametrize("mode", ["GPR", "Airborne radar"])
def test_radar_distance_uses_calibrated_origin_in_blocks_and_rejects_gps_gap(mode):
    from echodzpro.domain import Axis, Modality, NativeCoordinates, Profile, SourceIdentity

    fs = 80e6
    a = np.ones((32, 4), dtype="f4")
    def profile(x):
        return Profile(source=SourceIdentity("a" * 64, "radar:test"), modality=Modality(mode),
                       amplitudes=a, record_ids=np.arange(1, 5), amplitude_unit="count",
                       sample_axes=(Axis("two_way_time", np.arange(32) * 12.5, "ns"),),
                       coordinates=NativeCoordinates(x, np.zeros(4), x_unit="m", y_unit="m"))

    measured = profile([0., 15., 80., 100.])
    stack = Stack().add(rf.SHARED_DISTANCE, (6., 32718.))
    stack.validate_profile(measured)
    expected = (10 ** (6. * np.asarray([0., 15., 80., 100.]) / 2000.)).astype("f4")
    full = stack.evaluate(a, fs=fs, profile=measured)
    np.testing.assert_array_equal(full[0], expected)
    block = stack.evaluate(a[:, 2:], fs=fs, distance=stack.distance(measured)[2:])
    np.testing.assert_array_equal(block, full[:, 2:])
    with pytest.raises(ValueError, match="every trace"):
        stack.validate_profile(profile([0., np.nan, 80., 100.]))

def test_dc_dewow_even_and_missing():
    x = np.array([1.,2.,3.,4.,5.,np.nan,10.,20.])[:,None]
    y = rf.apply(rf.DEWOW,(50,),80e6,x)
    np.testing.assert_allclose(y[:,0],[-.5,0,.5,.5,1,np.nan,0,5])
    y = rf.apply(rf.DC,(),80e6,x)
    np.testing.assert_allclose(y[:,0],[-2,-1,0,1,2,np.nan,-5,5])


@pytest.mark.parametrize("op", [rf.BAND,rf.BUTTER])
def test_passband(op):
    t=np.arange(8192)[:,None]/80
    x=np.sin(2*np.pi*t*[.5,10,32])
    y=rf.apply(op,rf.defaults(op,80e6,len(x)),80e6,x)
    gain=np.linalg.norm(y[500:-500],axis=0)/np.linalg.norm(x[500:-500],axis=0)
    assert gain[0]<.01 and gain[1]==pytest.approx(1,abs=.01) and gain[2]<.16
    assert np.argmax(np.correlate(x[500:1000,1],y[500:1000,1],"full"))==499


def test_segments_and_partial_qc():
    a=np.array([[2,4,100,200,1,2,4],[4,6,100,200,1,2,4]],float)
    a[:,4]=np.nan
    ids=[1,2,8,9,10,11,12]
    y=rf.apply(rf.MIX,(5,),80e6,a,records=ids)
    np.testing.assert_array_equal(y[0],[3,3,150,150,np.nan,3,3])
    y=rf.apply(rf.BACKGROUND,(),80e6,a,records=ids)
    np.testing.assert_array_equal(y[0],[-1,1,-50,50,np.nan,-1,1])
    a=np.arange(32.,dtype=float).reshape(16,2)
    a[-1,0]=np.nan
    stack=Stack().add(rf.SPIKE,(50,1)).add(rf.PARTIAL,())
    y=stack.evaluate(a,fs=80e6)
    assert np.isnan(y[:,0]).all() and np.isfinite(y[3:,1]).all()
    assert np.isnan(y[:3,1]).all()


@pytest.mark.parametrize("op,p",[(rf.MIX,(2,)),(rf.DEWOW,(10,)),(rf.BAND,(3,40,1)),
                                 (rf.BAND,(3,20,4)),(rf.BUTTER,(3,20,1.2)),
                                 (rf.AGC,(200,.5)),(rf.SPIKE,(12.5,1)),(rf.EXP,(0,))])
def test_invalid(op,p):
    with pytest.raises(ValueError):
        rf.validate(op,p,80e6,1024)


def test_cipreses_stack(qtbot,monkeypatch,tmp_path):
    from PySide6.QtWidgets import QDialog,QDialogButtonBox,QDoubleSpinBox,QLabel
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.viewer import sample_grid
    from echodzpro.projects import save_project
    from echodzpro.projects.storage import fingerprint
    from echodzpro.readers.rsd_project import import_recording,reopen_rsd
    if not os.getenv("ECHODZPRO_GPR_TXT"):
        pytest.skip("Requires original Cipreses A1")
    path=Path(os.environ["ECHODZPRO_GPR_TXT"])
    project=import_recording(path,dat_options=dict(samples=1024,dt_ns=12.5,gps_crs="EPSG:4326")).project
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda widget:setattr(widget,"_dirty",False))
    w.track_plot.set_provider("none")
    w.show()
    qtbot.waitExposed(w)
    w.attach_project(project)
    panel=w.processing_panel
    profile=w.plot.profile
    original=fingerprint(profile)
    assert w.plot._palette=="Grayscale" and w.plot._palette_inverse
    assert w.plot._levels[0] == -w.plot._levels[1] < 0
    np.testing.assert_array_equal(w.plot.image.lut[0],[255,255,255])
    np.testing.assert_array_equal(w.plot.image.lut[-1],[0,0,0])
    np.testing.assert_array_equal(w.plot.image.lut[127],[128,128,128])
    assert {act.data() for act in panel.radar_actions if act.isVisible()} == rf.PARAMS.keys() - rf.SUPERSEDED
    assert not any(act.isVisible() for act in panel.seismic_actions)
    with pytest.raises(ValueError):
        Stack().add(Operation.FFT_BP,(100,700,10)).validate_profile(profile)
    def adjust(dialog):
        boxes=dialog.findChildren(QDoubleSpinBox)
        assert [b.text() for b in boxes]==["200"]
        assert "ns" in " ".join(l.text() for l in dialog.findChildren(QLabel))
        apply=dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply)
        apply.click()
        first,=panel.history().current.layers
        boxes[0].setValue(212.5)
        apply.click()
        last,=panel.history().current.layers
        assert first.id==last.id and last.value==(212.5,)
        return 0
    monkeypatch.setattr(QDialog,"exec",adjust)
    next(a for a in panel.radar_actions if a.data()==Operation.RADAR_SHARED_DEWOW).trigger()
    w.actions["undo"].trigger()
    assert panel.history().current.layers[0].value==(200,)
    panel.add(Operation.RADAR_BACKGROUND)
    stack=panel.history().current
    assert len(stack.layers)==2
    assert w.plot._palette=='Grayscale' and w.plot._palette_inverse
    si=np.array([0,300,700,1023])
    ti=np.array([50,325,630,1000])
    result=sample_grid(profile,w.plot.display_geometry,si,ti,stack)
    expected=stack.evaluate(profile.amplitudes,profile.valid_mask,fs=80e6,records=profile.record_ids)
    np.testing.assert_array_equal(result,expected[np.ix_(si,ti)])
    assert np.isnan(result[-1,1:]).all()
    # Test tracking on the actual processed grid, without assuming a geological label.
    from echodzpro.ui.radar_display import RadarDisplay
    from echodzpro.picking.unified import radar_smart
    tool = w.plot.picking_tool
    tool.start("smart")
    g = w.plot.display_geometry
    anchors = [(j, int(np.argmax(abs(expected[40:180,j])))+40) for j in (50,75)]
    for j,i in anchors:
        tool.select(g.x.origin + j*g.x.step, i*12.5)
    tool.accept()
    qtbot.waitUntil(lambda: not tool.busy)
    assert tool.pending == radar_smart(profile,anchors,read_columns=lambda cols:expected[:,cols])
    assert sum(pick is not None for _,pick in tool.pending) > 2
    tool.accept()
    values = w.session.active.catalog.project(1)[0]
    w.plot.set_radar_display(RadarDisplay(30,.2,6))
    np.testing.assert_array_equal(tool.curves[1].getData()[1],values)
    out=save_project(project,tmp_path/"radar.echo")
    restored=reopen_rsd(out,mixed=True).project.entries[0]
    np.testing.assert_array_equal(restored.catalog.project(1)[0],values)
    assert restored.processing==stack and fingerprint(restored.profile)==original
    assert fingerprint(profile)==original


def test_worker_cancel_atomic(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QProgressDialog
    from echodzpro.ui.main import MainWindow
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.qt_export import ExportWorker
    from threading import Event
    source=tmp_path/"demo.txt"
    source.write_bytes((b"TRAZA T120000.00 S0000.000 W00000.000 Z0 0x"+b"00000001"*64+b"\n")*12)
    project=import_recording(source,dat_options=dict(samples=64,dt_ns=12.5)).project
    w=MainWindow()
    qtbot.addWidget(w,before_close_func=lambda widget:setattr(widget,"_dirty",False))
    w.track_plot.set_provider("none")
    w.attach_project(project)
    panel=w.processing_panel
    original=panel.history().current
    cursor=w.history.cursor
    entered=Event()
    released=Event()
    actual=rf.apply
    def waiting(*args,**kwargs):
        entered.set()
        assert released.wait(5)
        return actual(*args,**kwargs)
    monkeypatch.setattr(rf,"apply",waiting)
    def stop():
        if not entered.is_set():
            QTimer.singleShot(5,stop)
            return
        w.findChild(QProgressDialog).canceled.emit()
        released.set()
    QTimer.singleShot(5,stop)
    panel.add(Operation.RADAR_DC)
    assert released.is_set() and panel.history().current is original
    assert w.history.cursor==cursor and not w._dirty
    assert "cancelled" in w.statusBar().currentMessage()
    assert all(not t.isRunning() for t in w.findChildren(ExportWorker))


def test_radar_stack_overflow():
    stack=Stack()
    for _ in range(7):
        stack=stack.add(rf.MANUAL,(1e6,))
    with pytest.raises(ValueError,match="overflow"):
        stack.evaluate(np.ones((128,3)),fs=80e6)
