"""The worker must track the selected processing layer, not raw amplitudes."""
import numpy as np
import pytest
from threading import Event

from echodzpro.picking.unified import SeismicDetection
from echodzpro.processing import Stack
from echodzpro.ui.qt_picking import SmartPreviewWorker
from echodzpro.ui.qt_viewer import ProfilePlot
from test_unified_picking import profile


@pytest.mark.parametrize('polarity', ['Auto', 'Positive', 'Negative', 'Absolute'])
def test_seismic_worker_reads_processed_layer(qtbot, monkeypatch, polarity):
    import echodzpro.picking.unified as unified
    p, _ = profile(gaps=True)
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    stack = Stack().add('Gain', 2)
    plot.set_profile(p, processing=stack)
    observed = {}

    def capture(profile, anchors, *, config, check, read_columns):
        cols = np.array([0, 65, 100])
        result = read_columns(cols)
        observed['result'] = result
        observed['anchors'] = anchors
        check()
        return ()

    monkeypatch.setattr(unified, 'seismic_smart', capture)
    anchors = [(0,80), (100,80)]
    worker = SmartPreviewWorker(plot, anchors, None,
                                SeismicDetection(polarity=polarity), None, None)
    worker.run()
    assert worker.error is None
    assert observed['anchors'] == tuple(anchors)
    np.testing.assert_allclose(observed['result'][:,0], 2*p.amplitudes[:,0], equal_nan=True)
    assert np.isnan(observed['result'][:,1]).all()
    np.testing.assert_allclose(observed['result'][:,2], 2*p.amplitudes[:,100], equal_nan=True)
    worker.deleteLater()


def test_cancelled_seismic_worker_does_not_publish(qtbot):
    p, _ = profile()
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(p, processing=Stack().add('Gain', 2))
    worker = SmartPreviewWorker(plot, [(0,80),(100,80)], None,
                                SeismicDetection(polarity='Positive'), None, None)
    worker.token.cancel()
    worker.run()
    assert worker.result is None and worker.error is None
    worker.deleteLater()


def test_cancel_during_processed_smart_does_not_publish(qtbot, monkeypatch):
    """Cancellation while the worker reads a layer must not publish a result."""
    import echodzpro.ui.viewer as viewer
    p, _ = profile()
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(p, processing=Stack().add('Gain', 2))
    entered, resume = Event(), Event()
    original_grid = viewer.sample_grid

    def controlled_grid(*args, **kwargs):
        entered.set()
        if not resume.wait(10):
            raise RuntimeError('test did not release the grid reader')
        return original_grid(*args, **kwargs)

    monkeypatch.setattr(viewer, 'sample_grid', controlled_grid)
    worker = SmartPreviewWorker(plot, [(0,80),(100,80)], None,
                                SeismicDetection(polarity='Positive'), None, None)
    try:
        worker.start()
        assert entered.wait(10), 'worker did not start reading the processed layer'
        worker.token.cancel()
        resume.set()
        assert worker.wait(10000), 'worker did not stop after cancellation'
        assert worker.result is None and worker.error is None
    finally:
        resume.set()
        worker.wait(10000)
        worker.deleteLater()


def test_positive_smart_follows_real_inverted_layer(qtbot):
    from echodzpro.picking.unified import seismic_smart
    p, _ = profile(sign=-1, gaps=True)
    anchors = [(0,80), (50,88), (100,80)]
    config = SeismicDetection(polarity='Positive')
    # The native anchor peaks are negative; only the inverted layer has
    # positive contrast at all anchors.
    with pytest.raises(ValueError, match='contrast'):
        seismic_smart(p, anchors, config=config)
    plot = ProfilePlot()
    qtbot.addWidget(plot)
    plot.set_profile(p, processing=Stack().add('Gain', -1))
    worker = SmartPreviewWorker(plot, anchors, None, config, None, None)
    worker.run()
    assert worker.error is None and worker.result is not None
    picks = dict(worker.result)
    for j, i in anchors:
        assert picks[p.key_at(j)].value == p.sample_axes[0].values[i]
    assert all(picks[p.key_at(j)] is None for j in range(65,68))
    assert sum(v is not None for _, v in worker.result) > 85
    worker.deleteLater()


def test_long_reflector_is_partitioned_only_at_user_anchors(monkeypatch):
    from echodzpro.domain import Profile,Axis,SourceIdentity
    from echodzpro.picking import unified
    ns,nt=32,6500
    p=Profile(source=SourceIdentity('e'*64,'test:long'),modality='Seismics',
        amplitudes=np.ones((ns,nt),np.float32),record_ids=np.arange(nt),amplitude_unit='counts',
        sample_axes=[Axis('two_way_time',np.arange(ns,dtype=float),'ms')])
    anchors=[(0,10),(1624,11),(3248,12),(4872,13),(6496,14)]
    stack=Stack().add('FFT Band-pass',(100,700,20));calls=[]
    def block(profile,group,config,used_stack,*,check):
        calls.append((tuple(group),used_stack))
        return unified.manual_segment(profile,group)
    monkeypatch.setattr(unified,'_reflector_block',block)
    result=unified.reflector_segment(p,anchors,SeismicDetection(polarity='Reflector'),stack)
    assert [group for group,_ in calls]==[tuple(anchors[:3]),tuple(anchors[2:])]
    assert all(s is stack for _,s in calls)
    assert len(result)==6497 and len({key for key,_ in result})==6497
    for j,i in anchors:assert result[j][1].value==i
    with pytest.raises(ValueError,match='intermediate anchor'):
        unified.reflector_segment(p,[(0,10),(6496,14)],SeismicDetection(polarity='Reflector'),stack)
