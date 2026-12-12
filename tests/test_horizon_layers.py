import json
import numpy as np
import pytest
from echodzpro.horizon_layers import Frozen
from echodzpro.picking import PickingCatalog, Pick, Provenance
from echodzpro.processing import Stack
from echodzpro.ui.viewer import render_frame, geometry
from echodzpro.projects.cut import subset
from test_picking import profile


def catalog():
    p = profile()
    c = PickingCatalog(p).add("Second")
    for hid, values in [(1,[1, 3, 2]),(2,[3, 1, 2])]:
        c=c.edit(hid,[(p.key_at(i),Pick(v,Provenance.MANUAL)) for i,v in enumerate(values)])
    return c


@pytest.mark.parametrize("name,ids,mask",[
    ("Mute Above",[1],[0,1,1,1,1]),
    ("Mute Below",[1],[1,1,0,0,0]),
    ("Mute Between",[1,2],[0,1,1,1,0]),
    ("Reflection Band",[1],[0,0,0,1,1])])
def test_mute(name,ids,mask):
    c=catalog()
    p=c.profile
    snap=Frozen.capture(c,ids,width=1)
    s=Stack().add(name,snap)
    restored=Stack.load(json.loads(json.dumps(s.dump(),allow_nan=False)))
    assert restored == s
    s.validate_profile(p)
    raw=p.amplitudes.copy()
    out=render_frame(p,geometry(p),processing=restored).data
    np.testing.assert_array_equal(out[:,0],raw[:,0]*mask)
    np.testing.assert_array_equal(out[:,3],raw[:,3])
    if len(ids)==2:
        np.testing.assert_array_equal(out[:,1],raw[:,1])
    q=subset(p,[12,44],s)
    np.testing.assert_array_equal(q.amplitudes,out[:,1:3])
    np.testing.assert_array_equal(raw,p.amplitudes)
    with pytest.raises(ValueError):Stack().paste(s)
    with pytest.raises(ValueError):s.validate_profile(profile(record_ids=[9,12,44,99]))


def test_taper_and_flatten():
    c=catalog()
    p=c.profile
    f=Frozen.capture(c,[1],taper=2)
    a=f.apply("Mute Above",np.ones(p.shape),p.record_ids)
    np.testing.assert_allclose(a[:,1],[0,0,.5,1,1])
    x=f.flatten(p,[0,3],np.arange(5))
    np.testing.assert_array_equal(x[:-1,0],p.amplitudes[1:,0])
    assert np.isnan(x[-1,0]) and np.isnan(x[:,1]).all()
    with pytest.raises(ValueError):Frozen.capture(c,[1,1])
    with pytest.raises(ValueError):Frozen.capture(PickingCatalog(p),[1])
