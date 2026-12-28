"""Opt-in real seismic consistency check; not a geological validation."""
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

from echodzpro.filters1d import sample_rate
from echodzpro.picking.unified import SeismicDetection, seismic_smart
from echodzpro.processing import Stack
from echodzpro.readers.bubbles_txt import read_bubbles_txt
from echodzpro.ui.qt_picking import SmartPreviewWorker
from echodzpro.ui.qt_viewer import ProfilePlot
from test_qt_main import window


def test_real_filtered_seismic_worker(qtbot):
    name = os.environ.get('ECHODZPRO_TEST_TXT')
    if not name:
        pytest.skip('Real Bubbles TXT not configured')
    path = Path(name)
    def digest():
        with path.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest()
    before = digest()
    p = read_bubbles_txt(path).profile
    stack = Stack().add('FFT Band-pass', (100, 700, 20))
    cols = np.arange(41)
    filtered = stack.evaluate(p.amplitudes[:, cols], p.valid_mask[:, cols],
                              fs=sample_rate(p), records=p.record_ids[cols], profile=p)
    d = p.sample_axes[0].values
    search = np.flatnonzero((d >= 50) & (d <= 100))
    anchors = [(j, int(search[np.nanargmax(filtered[search, j])])) for j in (0,20,40)]
    config = SeismicDetection(polarity='Positive', corridor_ms=10)
    expected = seismic_smart(p, anchors, config=config,
                             read_columns=lambda indices: filtered[:, indices])
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(p, processing=stack)
    worker = SmartPreviewWorker(plot, anchors, None, config, None, None)
    try:
        worker.run()
        assert worker.error is None and worker.result is not None
        assert [key for key, _ in worker.result] == [key for key, _ in expected]
        actual = [pick.value if pick else np.nan for _, pick in worker.result]
        reference = [pick.value if pick else np.nan for _, pick in expected]
        np.testing.assert_allclose(actual, reference, rtol=0, atol=1e-12, equal_nan=True)
        for j, i in anchors:
            assert actual[j] == d[i]
        assert digest() == before
    finally:
        worker.deleteLater()


def test_real_long_filtered_reflector_preview_and_commit(qtbot):
    """Five anchors span this real profile; synthetic anchors are not field validation."""
    name=os.environ.get('ECHODZPRO_TEST_DICKSON_LONG')
    if not name:pytest.skip('Long Dickson profile not configured')
    path=Path(name)
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest();p=read_bubbles_txt(path).profile
    assert p.shape[1]>=6497
    stack=Stack().add('FFT Band-pass',(100,700,20))
    plot=ProfilePlot();qtbot.addWidget(plot);plot.set_profile(p,processing=stack)
    tool=plot.picking_tool;tool.read_context=lambda:('test',1);commits=[];errors=[]
    tool.commit=lambda updates,label,expected:commits.append((updates,label,expected))
    tool.smart_failed=errors.append;tool.start('smart')
    anchors=[(j,600) for j in (0,1624,3248,4872,6496)]
    for j,i in anchors:tool.select(float(plot.display_geometry.x.trace_coordinate(j)),float(p.sample_axes[0].values[i]))
    assert tool.anchors==anchors
    assert tool.accept()
    qtbot.waitUntil(lambda:not tool.busy,timeout=240000)
    assert not errors and tool.pending is not None
    assert len(tool.pending)==6497
    for j,i in anchors:assert tool.pending[j][1].value==pytest.approx(p.sample_axes[0].values[i])
    assert tool.accept() and len(commits)==1
    assert len(commits[0][0])>0 and digest()==before


@pytest.mark.parametrize('preview_with', ['enter','green_tick'])
def test_real_long_filtered_main_window_enter_and_green_tick(window,qtbot,monkeypatch,preview_with):
    from dataclasses import replace
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.projects import Entry,Project
    from echodzpro.ui.qt_tiles import TileLayer
    name=os.environ.get('ECHODZPRO_TEST_DICKSON_LONG')
    if not name:pytest.skip('Long Dickson profile not configured')
    path=Path(name);p=read_bubbles_txt(path).profile
    stack=Stack().add('FFT Band-pass',(100,700,20))
    entry=replace(Entry.create('dickson',path,p),processing=stack)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,message:warnings.append(message))
    window.attach_project(Project([entry]));window.actions['pick_smart'].trigger()
    tool=window.plot.picking_tool
    anchors=[(j,600) for j in (0,1624,3248,4872,6496)]
    for j,i in anchors:
        tool.select(float(window.plot.display_geometry.x.trace_coordinate(j)),float(p.sample_axes[0].values[i]))
    assert tool.anchors==anchors
    if preview_with=='enter':qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    else:window.actions['pick_accept'].trigger()
    qtbot.waitUntil(lambda:not tool.busy,timeout=240000)
    assert not warnings and tool.pending is not None
    if preview_with=='enter':window.actions['pick_accept'].trigger()
    else:qtbot.keyClick(window.plot,Qt.Key.Key_Return)
    assert len(window.session.active.catalog.get(1).picks)>1000
    assert not warnings


def test_real_long_reflector_against_manual_example():
    from echodzpro.picking.files import load_picking
    from echodzpro.picking.unified import reflector_segment
    data=os.environ.get('ECHODZPRO_TEST_DICKSON_LONG')
    picking=os.environ.get('ECHODZPRO_TEST_DICKSON_MANUAL')
    if not data or not picking:pytest.skip('Long Dickson and manual example not configured')
    p=read_bubbles_txt(data).profile
    reference=load_picking(p,picking).project(1)[0]
    ids=[0,1624,3248,4872,6495]
    anchors=[(j,round(reference[j]/.125)) for j in ids]
    config=SeismicDetection(polarity='Reflector',contrast=.30,corridor_ms=5.)
    result=reflector_segment(p,anchors,config,Stack().add('FFT Band-pass',(100,700,20)))
    values=np.array([pick.value if pick else np.nan for _,pick in result])
    error=abs(values-reference[:len(values)])
    assert np.isfinite(error).sum()>6400
    assert np.nanmedian(error)<.7 and np.nanquantile(error,.9)<4.5 and np.nanquantile(error,.99)<9.5
