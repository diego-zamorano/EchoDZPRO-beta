import numpy as np
import pytest

from echodzpro.picking.rsd import Detection, smart_anchors
from echodzpro.readers.io import Cancelled
from test_rsd_picking import synthetic


def test_sonar_smart_uses_processed_columns_and_preserves_source():
    p=synthetic(variable=False)
    before=p.amplitudes.tobytes()
    original=smart_anchors(p,[(0,20),(6,24)],config=Detection(corridor_m=1))
    block=p.amplitudes.astype(float).copy()
    block[22:26,2]=np.nan
    block[20:30,1]=10
    block[27,1]=1000
    seen=[]
    def read(cols):
        seen.extend(cols.tolist())
        return block[:,cols]
    processed=smart_anchors(p,[(0,20),(6,24)],config=Detection(corridor_m=1),read_columns=read)
    assert seen==list(range(7))
    assert processed[0][1] == original[0][1] and processed[-1][1] == original[-1][1]
    assert original[1][1] is not None and processed[1][1] is not None
    assert original[1][1].value != processed[1][1].value
    assert processed[2][1] is None and p.amplitudes.tobytes()==before


def test_sonar_smart_processed_rejects_missing_anchor_shape_and_cancellation():
    p=synthetic(variable=False);anchors=[(0,20),(6,24)]
    def invalid(cols):
        a=p.amplitudes[:,cols].astype(float);a[20,0]=np.nan;return a
    with pytest.raises(ValueError,match='anchors.*visible'):
        smart_anchors(p,anchors,read_columns=invalid)
    with pytest.raises(ValueError,match='sample grid'):
        smart_anchors(p,anchors,read_columns=lambda cols:np.zeros((1,len(cols))))
    def cancel():raise Cancelled('cancelled')
    with pytest.raises(Cancelled):
        smart_anchors(p,anchors,read_columns=lambda cols:p.amplitudes[:,cols],check=cancel)


@pytest.mark.parametrize('raw3', [False, True])
@pytest.mark.parametrize('operation', ['mean', 'offset'])
def test_worker_reads_filtered_native_sonar_samples(qtbot, raw3, operation):
    from echodzpro.domain import Profile
    from echodzpro.processing import Stack, Operation
    from echodzpro.picking.unified import SeismicDetection
    from echodzpro.ui.qt_picking import SmartPreviewWorker
    from echodzpro.ui.qt_viewer import ProfilePlot
    from echodzpro.ui.sidevu import RAW3, display_counts

    original=synthetic(variable=True)
    if raw3:
        # Pack 16-bit display words into the provisional 3-byte storage layout.
        raw=np.zeros(original.shape,dtype=np.uint32)
        for j in range(original.shape[1]):
            payload=bytearray(original.shape[0]*3)
            payload[:original.shape[0]*2]=original.amplitudes[:,j].astype('<u2').tobytes()
            q=np.frombuffer(payload,dtype=np.uint8).reshape(-1,3).astype(np.uint32)
            raw[:,j]=q[:,0] | q[:,1]<<8 | q[:,2]<<16
        p=Profile(source=original.source,modality=original.modality,amplitudes=raw,
                  record_ids=original.record_ids,amplitude_unit=RAW3,
                  sample_axes=original.sample_axes,ping_depth=original.ping_depth,
                  valid_mask=original.valid_mask)
    else:
        p=original
    stack=(Stack().add(Operation.SONAR_MEAN,(3,)) if operation=='mean'
           else Stack().add('Offset',5))
    before=p.amplitudes.tobytes(); cols=np.arange(p.shape[1])
    native=display_counts(p,np.arange(p.shape[0])[:,None],cols)
    filtered=stack.evaluate(native,p.valid_mask)
    expected=smart_anchors(p,[(0,20),(6,24)],config=Detection(corridor_m=.6),
                           read_columns=lambda selected:filtered[:,selected])
    plot=ProfilePlot();qtbot.addWidget(plot);plot.set_profile(p,processing=stack)
    worker=SmartPreviewWorker(plot,[(0,20),(6,24)],None,SeismicDetection(),None,Detection(corridor_m=.6))
    worker.run()
    assert worker.error is None and worker.result == expected
    assert worker.result[2][1] is None
    assert worker.result[0][1].value == pytest.approx(2.)
    assert worker.result[-1][1].value == pytest.approx(2.4)
    assert p.amplitudes.tobytes()==before
