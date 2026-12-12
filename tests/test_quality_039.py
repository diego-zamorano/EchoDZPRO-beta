import json
import os
import numpy as np
import pytest
from scipy.io import loadmat

from echodzpro.dropout import detect
from echodzpro.horizon_layers import TOP, Frozen
from echodzpro.picking import PickingCatalog, Pick
from echodzpro.processing import Stack
from echodzpro import spatial
from test_horizon_layers import catalog


def test_top_mute_destination_only():
    c=catalog()
    p=c.profile
    src=Stack().add(TOP,Frozen.capture(c,[1],2.,shape="linear"))
    with pytest.raises(ValueError):Stack().paste(src)
    dst=Stack().paste(src,destination=c,bottom_id=2)
    assert dst.layers[0].value.ids==(2,)
    assert dst.layers[0].value.rows!=src.layers[0].value.rows
    y=dst.evaluate(np.ones(p.shape),fs=1000,records=p.record_ids)
    np.testing.assert_equal(y[:,0],[0,0,.5,1,1])
    np.testing.assert_equal(y[:,3],1)
    pending=Stack().paste(src,destination=PickingCatalog(p),bottom_id=1)
    assert not pending.layers[0].visible and pending.layers[0].value.waiting
    assert Stack.load(json.loads(json.dumps(pending.dump())))==pending
    with pytest.raises(ValueError):pending.properties(1,visible=True)


def test_dropouts_and_protected_samples():
    a=np.tile(np.sin(np.arange(200)*.83)[:,None],(1,20))
    a[40:100,7:9]*=.01
    a[140:160,:]=0.
    raw=a.copy()
    params=(8,4,10,8)
    fixed,bad,done=detect(a,1000,params+(2,.9))
    assert done[52:90,7:9].all() and not bad[140:160].any()
    np.testing.assert_allclose(fixed[52:90,7],a[52:90,6],atol=1.e-7)
    stack=Stack().add(spatial.LOW_MASK,params).add("Offset",1)
    assert not stack.evaluate(a,fs=1000)[bad].any()
    ids=np.arange(20)
    ids[8:]+=5
    assert not detect(a,1000,params+(2,.9),ids)[2].any()
    a[60,7]=np.nan
    assert np.isnan(detect(a,1000,params+(2,.9))[0][60,7])
    np.testing.assert_equal(a[:60],raw[:60])


def test_migration_protects_explicit_mute():
    from test_picking import profile
    from echodzpro.domain import Axis
    a=np.tile(np.sin(np.arange(80)*.83)[:,None],(1,20))
    a[20:60,7]=0.
    p=profile(amplitudes=a,record_ids=np.arange(20),
              sample_axes=[Axis("two_way_time",np.arange(80),"ms")])
    s=Stack().add(spatial.LOW_MASK,(8,4,10,8)).add("Diffraction sum",(1500,4,3,0,0,0,0,1))
    for stack in (s,s.add("Offset",1)):
        stack.validate_profile(p)
        y=spatial.grid(stack,p,np.arange(80),np.array([7,8]))
        assert not y[28:50,0].any()
        assert y[28:50,1].any()


def test_quality_matlab_reference():
    path=os.environ.get("ECHODZPRO_QUALITY_REFERENCE")
    if not path:pytest.skip("Run tests/reference_quality.m and supply quality.mat.")
    d=loadmat(path,simplify_cells=True)
    rows=tuple((j,None if np.isnan(b) else float(b)) for j,b in enumerate(d["bottom"]))
    for shape,ref in d["out"].items():
        frozen=Frozen("a"*64,"test",512,0.,.125,(1,),rows,5.,0.,shape)
        np.testing.assert_equal(frozen.apply(TOP,d["A"].astype(float),range(48)),ref)
    for args in [(1,4,12,2),(1,4,12,2,2,.8)]:
        y,b,r=detect(d["x"].astype(float),8000,args)
        np.testing.assert_equal(b,d["bad"])
        if len(args)==6:np.testing.assert_equal(r,d["repaired"])
        np.testing.assert_equal(y,d["fixed" if len(args)==6 else "muted"])
