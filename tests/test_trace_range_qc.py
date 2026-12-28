import numpy as np
import pytest
import os
from echodzpro.domain import Axis, Modality, Profile, SourceIdentity
from echodzpro.processing import Operation, Stack
from echodzpro.trace_qc import Selection
from echodzpro.trace_range import TraceRange
from echodzpro.spatial import grid


def profile():
    data=np.broadcast_to(np.sin(np.arange(64)*.28)[:,None],(64,30)).copy().astype('f4')
    data[20:40,7]=0;data[20:40,19]=0
    mask=np.ones(data.shape,bool);mask[4:7,4]=False
    return Profile(source=SourceIdentity('b'*64,'bubbles:txt'),modality=Modality.SEISMICS,
        amplitudes=data,valid_mask=mask,record_ids=np.arange(100,130),amplitude_unit='counts',
        sample_axes=[Axis('two_way_time',np.arange(64.),'ms')])


@pytest.mark.parametrize('op,params',[
    (Operation.RMS_MUTE,(3.,2.,20.,3.)),
    (Operation.RMS_REPAIR,(3.,2.,20.,3.,1.,.8)),
    (Operation.DROPOUT_MASK,(3.,)),
    (Operation.DROPOUT_REPAIR,(3.,.8)),
])
def test_qc_limited_range_keeps_context_and_protected_mask_local(op,params):
    p=profile();original=p.amplitudes.copy();r=TraceRange.capture(p,6,11)
    local=Stack().add(op,params,trace_range=r).add(Operation.OFFSET,5.)
    full=Stack().add(op,params).add(Operation.OFFSET,5.)
    baseline=Stack().add(Operation.OFFSET,5.)
    for stack in (local,full,baseline):stack.validate_profile(p)
    args=dict(fs=1000.,records=p.record_ids,profile=p)
    actual=local.evaluate(p.amplitudes,p.valid_mask,**args)
    reference=full.evaluate(p.amplitudes,p.valid_mask,**args)
    untouched=baseline.evaluate(p.amplitudes,p.valid_mask,**args)
    np.testing.assert_allclose(actual[:,5:11],reference[:,5:11],equal_nan=True)
    np.testing.assert_allclose(actual[:,np.r_[0:5,11:30]],untouched[:,np.r_[0:5,11:30]],equal_nan=True)
    # Full-profile and viewport block rendering must agree, including the halo.
    row=np.arange(64);col=np.array([3,7,8,19,25])
    np.testing.assert_allclose(grid(local,p,row,col),actual[np.ix_(row,col)],equal_nan=True)
    np.testing.assert_array_equal(p.amplitudes,original)
    assert Stack.load(local.dump()).layers[0].trace_range==r
    if op is Operation.RMS_MUTE:
        assert np.count_nonzero(actual[20:40,7]==0)>0
        assert np.all(actual[20:40,19]==5)


def test_qc_selection_is_restricted_before_confirmation_and_bound_to_source():
    p=profile();r=TraceRange.capture(p,6,11)
    selection=Selection.select(p,'Weak RMS',1.0,trace_range=r)
    assert selection.records==tuple(range(105,111))
    stack=Stack().add(Operation.EXCLUDE,selection,trace_range=r)
    stack.validate_profile(p)
    actual=stack.evaluate(p.amplitudes,p.valid_mask,fs=1000.,records=p.record_ids,profile=p)
    assert np.isnan(actual[:,5:11]).all()
    np.testing.assert_array_equal(actual[:,11:],p.amplitudes[:,11:])
    with pytest.raises(ValueError,match='outside'):
        Selection.select(p,'Exclude record',0.,0,trace_range=r)
    with pytest.raises(ValueError,match='source profile'):
        stack.evaluate(p.amplitudes,p.valid_mask,fs=1000.,records=p.record_ids)


def test_rms_mute_range_keeps_masks_local_across_render_block_boundaries():
    data=np.broadcast_to(np.sin(np.arange(64)*.28)[:,None],(64,600)).copy().astype('f4')
    for col in (255,300,512):data[20:40,col]=0
    p=Profile(source=SourceIdentity('c'*64,'bubbles:txt'),modality=Modality.SEISMICS,
        amplitudes=data,record_ids=np.arange(600),amplitude_unit='counts',
        sample_axes=[Axis('two_way_time',np.arange(64.),'ms')])
    stack=Stack().add(Operation.RMS_MUTE,(3.,2.,20.,3.),trace_range=TraceRange.capture(p,240,320)).add(Operation.OFFSET,5.)
    stack.validate_profile(p)
    full=stack.evaluate(p.amplitudes,p.valid_mask,fs=1000.,records=p.record_ids,profile=p)
    rows=np.arange(64);cols=np.arange(600)
    np.testing.assert_allclose(grid(stack,p,rows,cols),full,equal_nan=True)
    assert np.any(full[20:40,255]==0) and np.any(full[20:40,300]==0)
    assert np.all(full[20:40,512]==5)


def test_qc_range_dialog_publishes_restricted_layer_and_undoes(qtbot,tmp_path,monkeypatch):
    from types import SimpleNamespace
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.projects import Project
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    from echodzpro.ui.qt_filter_trace_range import TraceRangeSelection
    import echodzpro.ui.qt_processing as ui
    import echodzpro.ui.qt_export as export
    from test_merge_026 import file
    entry=file(tmp_path,'source.txt',1,30)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();qtbot.addWidget(w,before_close_func=lambda x:setattr(x,'_dirty',False))
    w.attach_project(Project([entry]));w.show()
    captured={}
    def fake_parameters(*args,**kwargs):captured['publish']=kwargs['on_apply']
    monkeypatch.setattr(ui,'parameters',fake_parameters)
    class JobDialog:
        def __init__(self,fn,parent):
            self.fn=fn;self.worker=SimpleNamespace(token=SimpleNamespace(check=lambda:None))
            self.label=SimpleNamespace(setText=lambda *args:None)
        def setWindowTitle(self,*args):pass
        def execute(self):return self.fn(self.worker.token,lambda *args:None)
        def deleteLater(self):pass
    monkeypatch.setattr(export,'ExportDialog',JobDialog)
    messages=[]
    monkeypatch.setattr(QMessageBox,'question',lambda *args:messages.append(args[2]) or QMessageBox.StandardButton.Yes)
    w.processing_panel.exclude('Weak RMS')
    selected=TraceRangeSelection.capture(w.session.active,2,3)
    captured['publish']((1e12,),selected)
    layer=w.session.active.processing.layers[0]
    assert layer.operation is Operation.EXCLUDE and (layer.trace_range.first,layer.trace_range.last)==(2,3)
    assert layer.value.records==tuple(map(int,entry.profile.record_ids[1:3]))
    assert 'Mask 2 original traces' in messages[-1]
    w._history_step('undo');assert not w.session.active.processing.layers
    w._history_step('redo');assert w.session.active.processing.layers[0].trace_range is not None


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real Todos los Santos data not configured')
def test_real_bubbles_rms_qc_range_matches_full_filter_without_changing_source(tmp_path):
    from pathlib import Path
    import hashlib
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    path=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])/'bp_trz_2024-01-19_10-37-00.txt'
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
    before=digest();p=read_bubbles_txt(path,cache_directory=tmp_path).profile
    params=(1.,2.,10.,1.)
    limited=Stack().add(Operation.RMS_MUTE,params,trace_range=TraceRange.capture(p,31,40)).add(Operation.OFFSET,2.)
    full=Stack().add(Operation.RMS_MUTE,params).add(Operation.OFFSET,2.)
    baseline=Stack().add(Operation.OFFSET,2.)
    for stack in (limited,full,baseline):stack.validate_profile(p)
    rows=np.arange(0,p.shape[0],17);cols=np.arange(20,50)
    actual=grid(limited,p,rows,cols)
    filtered=grid(full,p,rows,cols);unchanged=grid(baseline,p,rows,cols)
    within=(cols>=30)&(cols<40)
    np.testing.assert_allclose(actual[:,within],filtered[:,within],equal_nan=True)
    np.testing.assert_allclose(actual[:,~within],unchanged[:,~within],equal_nan=True)
    assert digest()==before
