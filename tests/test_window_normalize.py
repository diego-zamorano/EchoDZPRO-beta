import json
import os
import hashlib
from pathlib import Path
import numpy as np
import pytest
from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.gains import apply, WINDOW_NORMALIZE
from echodzpro.processing import Operation, Stack


def synthetic():
    data=np.array([[1.,10.,0.,np.nan],[2.,20.,0.,np.nan],[1000.,10.,5.,4.],[1000.,10.,5.,4.]],dtype=np.float32)
    valid=np.isfinite(data)
    return Profile(source=SourceIdentity('a'*64,'bubbles:txt'),modality='Seismics',amplitudes=data,
                   valid_mask=valid,record_ids=np.arange(1,5),amplitude_unit='counts',
                   sample_axes=[Axis('two_way_time',np.arange(100.,104.),'ms')])


def test_window_rms_scales_whole_trace_and_keeps_missing_and_zero_support():
    p=synthetic();before=p.amplitudes.copy()
    stack=Stack().add(Operation.WINDOW_NORMALIZE,(100.,101.,10.,20.))
    stack.validate_profile(p)
    stack=Stack.load(json.loads(json.dumps(stack.dump())))
    result=stack.evaluate(p.amplitudes,p.valid_mask,fs=1000,profile=p,records=p.record_ids)
    expected=np.sqrt(2.5)
    np.testing.assert_allclose(result[:2,0],[10/expected,20/expected],rtol=1e-6)
    np.testing.assert_allclose(result[:2,1],[10/expected,20/expected],rtol=1e-6)
    assert result[2,0]>result[2,1] and result[2,2]==5 and result[2,3]==4
    assert np.isnan(result[:2,3]).all()
    np.testing.assert_array_equal(p.amplitudes,before)
    blocked=np.concatenate([stack.evaluate(p.amplitudes[:,i:i+1],p.valid_mask[:,i:i+1],fs=1000,
                                          profile=p,records=p.record_ids[i:i+1]) for i in range(4)],axis=1)
    np.testing.assert_array_equal(result,blocked)


def test_gain_cap_and_window_validation():
    p=synthetic()
    out=apply(WINDOW_NORMALIZE,(100,101,1000,2),1000,p.amplitudes,time_ms=np.arange(100.,104.))
    np.testing.assert_array_equal(out[:2,0],[2,4])
    with pytest.raises(ValueError):apply(WINDOW_NORMALIZE,(101,100,1000,2),1000,p.amplitudes,time_ms=np.arange(100.,104.))
    with pytest.raises(ValueError,match='window'):Stack().add(Operation.WINDOW_NORMALIZE,(0,10,1000,2)).validate_profile(p)
    with pytest.raises(ValueError,match='time axis'):apply(WINDOW_NORMALIZE,(100,101,1000,2),1000,p.amplitudes)


def test_gui_add_and_edit_window_normalization(tmp_path,qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog,QDialogButtonBox,QDoubleSpinBox
    from echodzpro.projects import Project,Entry
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    p=synthetic();window=MainWindow();qtbot.addWidget(window)
    window.attach_project(Project([Entry.create('one',tmp_path/'profile.txt',p)]))
    menu=window.processing_panel.gain_menu
    assert any(a.data()==str(Operation.WINDOW_NORMALIZE) and a.isEnabled() for a in menu.actions())
    calls=[]
    def exercise(dialog):
        boxes=dialog.findChildren(QDoubleSpinBox)
        assert [b.value() for b in boxes[:4]]==[100.,103.,1000.,20.]
        if calls:boxes[3].setValue(10.)
        calls.append(1)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Apply).click()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog,'exec',exercise)
    window.processing_panel.add(Operation.WINDOW_NORMALIZE)
    assert window.session.active.processing.layers[0].value==(100.,103.,1000.,20.)
    window.processing_panel.widget.setCurrentRow(0)
    window.processing_panel.edit()
    assert len(window.session.active.processing.layers)==1
    assert window.session.active.processing.layers[0].value==(100.,103.,1000.,10.)
    window._dirty=False


@pytest.mark.skipif(not os.getenv('ECHODZPRO_BALANCE_SGY'),reason='Real SEG-Y not configured')
def test_real_merged_profile_window_balancing(tmp_path):
    from echodzpro.readers.seismic_extended import read_extended
    from echodzpro.picking.files import load_picking
    from echodzpro.horizon_layers import Frozen
    path=Path(os.environ['ECHODZPRO_BALANCE_SGY']);pick=path.parent/'Picking'/(path.stem+'_P1.epick')
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest();p=read_extended(path,cache_directory=tmp_path);c=load_picking(p,pick)
    h=next(h for h in c.horizons if h.picks)
    chain=(Stack().add(Operation.FFT_BP,(100,700,10))
           .add(Operation.ABOVE,Frozen.capture_fixed(p,50,10,shape='linear'))
           .add(Operation.ABOVE,Frozen.capture(c,[h.id],10,shape='cosine'))
           .add(Operation.EXP,(6,20)))
    balanced=chain.add(Operation.WINDOW_NORMALIZE,(0,400,1000,20));balanced.validate_profile(p)
    rms=[]
    for a,b in ((3000,4000),(5800,6100)):
        ix=np.linspace(a,b-1,48).astype(int)
        out=balanced.evaluate(p.amplitudes[:,ix],p.valid_mask[:,ix],fs=8000,records=p.record_ids[ix],profile=p)
        values=out[:3201];r=np.sqrt(np.nanmean(values**2,axis=0));rms.append(float(np.nanmedian(r)))
    assert rms[1]/rms[0] > .8 and rms[1]/rms[0] < 1.2
    assert before==digest()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_BALANCE_SGY'),reason='Real SEG-Y not configured')
def test_real_profile_ve_works_with_navigation_gaps(tmp_path,qtbot):
    from echodzpro.readers.seismic_extended import read_extended
    from echodzpro.ui.qt_viewer import ProfilePlot
    path=Path(os.environ['ECHODZPRO_BALANCE_SGY'])
    p=read_extended(path,cache_directory=tmp_path)
    plot=ProfilePlot();qtbot.addWidget(plot,before_close_func=lambda p:p.stop())
    plot.resize(900,500);plot.show();qtbot.waitExposed(plot);plot.set_profile(p)
    plot._set_range(((2900,6200),(0,400)))
    ratio=plot._ratio_for(plot.getViewBox().viewRange())
    assert ratio is not None and plot.ratio_label.accessibleName().startswith('V.E ≈')
    result=plot._set_ratio_target(1.,ratio)
    assert result==pytest.approx(1.,rel=.02)
