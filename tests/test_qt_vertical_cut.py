import numpy as np
import pytest
from echodzpro.domain import Axis,Modality,Profile,SourceIdentity
from echodzpro.ui.qt_vertical_cut import VerticalCutDialog


def profile(unit='ms',modality=Modality.SEISMICS,values=None):
    if values is None:values=np.arange(4001)*.125
    values=np.asarray(values,dtype=float)
    source='gpr:txt' if modality is Modality.GPR else 'bubbles:txt'
    return Profile(source=SourceIdentity('a'*64,source),modality=modality,
       amplitudes=np.zeros((len(values),2),dtype='f4'),record_ids=np.arange(2),amplitude_unit='counts',
       sample_axes=[Axis('two_way_time',values,unit)])


def test_seismic_default_400_ms_includes_exact_boundary(qtbot):
    p=profile();d=VerticalCutDialog(None,p);qtbot.addWidget(d)
    assert d.start.value()==0 and d.end.value()==400
    assert '3,201' in d.actual.text()
    d._apply();assert d.settings['start_index']==0 and d.settings['stop_index']==3201
    assert d.settings['actual_end']==400 and d.settings['unit']=='ms'


def test_non_grid_boundary_and_nonzero_instrument_origin(qtbot):
    p=profile(values=100+np.arange(1001)*.125);d=VerticalCutDialog(None,p);qtbot.addWidget(d)
    d.start.setValue(101.01);d.end.setValue(105.01);d._apply()
    assert d.settings['start_index']==9 and d.settings['actual_start']==101.125
    assert d.settings['stop_index']==41 and d.settings['actual_end']==105


def test_radar_ns_and_original_native_unit(qtbot):
    p=profile(unit='us',modality=Modality.GPR,values=1+np.arange(101)*.0125)
    d=VerticalCutDialog(None,p);qtbot.addWidget(d)
    assert d.display_unit=='ns' and d.start.value()==pytest.approx(1000)
    d.start.setValue(1025);d.end.setValue(1100);d._apply()
    assert d.settings['unit']=='us' and d.settings['start']==pytest.approx(1.025)
    assert d.settings['actual_start']==pytest.approx(1.025)
    assert d.settings['actual_end']==pytest.approx(1.1)


def test_invalid_cut_cannot_apply(qtbot):
    p=profile();d=VerticalCutDialog(None,p);qtbot.addWidget(d)
    d.start.setValue(40);d.end.setValue(40)
    assert not d.apply_button.isEnabled() and 'two sample' in d.error.text()
    d.end.setValue(39);assert not d.apply_button.isEnabled() and 'later' in d.error.text()
    assert d.settings is None


def test_rejects_nonuniform_time_and_rsd():
    with pytest.raises(ValueError,match='uniformly increasing'):
        VerticalCutDialog(None,profile(values=[0,1,3]))
    p=Profile(source=SourceIdentity('b'*64,'rsd:traditional'),modality=Modality.TRADITIONAL,
      amplitudes=np.zeros((3,2),dtype='f4'),record_ids=np.arange(2),amplitude_unit='counts',
      sample_axes=[Axis('depth',[0.,1.,2.],'m')])
    with pytest.raises(ValueError,match='seismic or radar'):VerticalCutDialog(None,p)
