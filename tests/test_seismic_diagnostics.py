import numpy as np
import pytest
from echodzpro.seismic_diagnostics import curve, fit_hyperbola, separate, side_prediction
from echodzpro.migration import scan_metrics


@pytest.mark.parametrize("model",["zero","absolute","relative"])
@pytest.mark.parametrize("refine",[False,True])
def test_hyperbola(model,refine):
    x=np.array([0,-90,-60,-30,30,60,90])
    t=curve(x,0,.1,1450,12,model)
    fit=fit_hyperbola(np.c_[x,t],(1000,2500),12,model,.000125,refine)
    assert abs(fit["velocity"]-1450)<.1 and fit["rmse_ms"]<.01
    with pytest.raises(ValueError):
        fit_hyperbola(np.c_[abs(x),t],(1000,2500),12,model,.000125,refine)


def test_separate():
    x=np.arange(31)*.8
    seg=np.ones(len(x))
    a=np.sin(.32*(np.arange(220)[:,None]-.5*x)).astype(np.float32)
    def compute(first,last):
        return separate(a,.001,x,seg,radius=4,slope=1,count=5,window_ms=13,
                        threshold=.8,strength=1,columns=np.arange(first,last),rows=np.arange(20,191))
    b,r,s,m=compute(3,28)
    np.testing.assert_allclose(b+r,a[:,3:28],atol=2e-7)
    assert m.mean()>.9 and np.sqrt(np.mean(r[20:191]**2))<.04
    for whole,small in zip((b,r,s,m),compute(9,20)):
        np.testing.assert_equal(whole[:,6:17],small)
    seg[15:]=2
    a[79:85,9]=np.nan
    b,r,s,m=compute(3,28)
    assert not m[:,11:13].any()
    assert np.isnan(b[79:85,6]).all() and np.isnan(r[79:85,6]).all()


def test_sides():
    x=np.arange(11)*10
    seg=np.ones(11)
    def predict(fn,kind="depth",draft=0,shift=0):
        return side_prediction(x,x*0,seg,fn,radius=100,step=5,minimum=20,
                               kind=kind,draft=draft,water=100,velocity=1500,shift_ms=shift)
    flat=predict(lambda a,b:a*0+60)
    np.testing.assert_allclose(flat["nadir"],80)
    np.testing.assert_allclose(flat["left"],2000*np.hypot(60,20)/1500)
    np.testing.assert_equal(flat["left"],flat["right"])
    sloped=predict(lambda a,b:60-.5*b)
    assert np.all(sloped["left"]<sloped["nadir"]) and np.all(sloped["right"]>sloped["nadir"])
    seg[5]=0
    cut=predict(lambda a,b:np.where(b>0,np.nan,60.))
    assert np.isnan(cut["left"]).all() and not cut["left_support"].any()
    assert np.isfinite(cut["nadir"][5]) and np.isnan(cut["right"][5])
    np.testing.assert_allclose(predict(lambda a,b:a*0+40,"elevation",5,2)["nadir"],2000*55/1500+2)


def test_scan_scaling():
    a=np.random.default_rng(7).normal(size=(40,10))
    b=a*7
    b[0,0]=np.nan
    first,second=scan_metrics([a,b])
    np.testing.assert_allclose(first[:3],second[:3])
    np.testing.assert_allclose(first[3]*7,second[3])
