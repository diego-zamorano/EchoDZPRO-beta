import json
import numpy as np
import pytest
from echodzpro.processing import Stack,LayerHistory
from echodzpro.ui.viewer import render_frame,geometry
from echodzpro.trace_qc import Selection
from test_picking import profile


@pytest.mark.parametrize("method,value,example,ids",[
    ("Weak RMS",10,None,[9]),
    ("High RMS",12,None,[70]),
    ("Clipping",18,None,[44,70]),
    ("Similar waveform",.99,1,[9,12,44,70]),
    ("Exclude record",0,2,[44]),
])
def test_select(method,value,example,ids):
    p=profile()
    raw=p.amplitudes.copy()
    sel=Selection.select(p,method,value,example)
    assert sel.records==tuple(ids)
    h=LayerHistory()
    s=h.apply(lambda stack:stack.add("Exclude traces",sel))
    assert Stack.load(json.loads(json.dumps(s.dump())))==s
    s.validate_profile(p)
    mask=np.isin(p.record_ids,ids)
    out=render_frame(p,geometry(p),processing=s).data
    assert np.isnan(out[:,mask]).all()
    np.testing.assert_equal(out[:,~mask],raw[:,~mask])
    np.testing.assert_equal(h.undo().evaluate(p.amplitudes),raw)
    assert h.redo()==s
    np.testing.assert_array_equal(p.amplitudes,raw)
    with pytest.raises(ValueError):Stack().paste(s)


def test_qc_reject_empty_and_no_contrast():
    p=profile(amplitudes=np.ones((5,4)))
    with pytest.raises(ValueError):Selection.select(p,"Similar waveform",.9,0)
    with pytest.raises(ValueError):Selection.select(p,"Clipping",3)
    with pytest.raises(ValueError):Selection.select(p,"Exclude record",0,-1)
