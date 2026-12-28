import numpy as np
import pytest
from echodzpro.domain import Profile, Axis, SourceIdentity
from echodzpro.ui.viewer import geometry, render_frame, navigate, levels

def profile(mod="Seismics",shape=(8,12),sample=None,trace=(),mask=None):
    if sample is None:
        kind={"Seismics":"two_way_time","Traditional":"depth","ClearVu":"depth","SideVu":"slant_range"}[mod]
        sample=[Axis(kind,2+np.arange(shape[0])*.25,"ms" if mod=="Seismics" else "m")]
    return Profile(source=SourceIdentity("a"*64,"test"),modality=mod,
        amplitudes=np.arange(np.prod(shape),dtype=np.float32).reshape(shape),
        record_ids=np.arange(shape[1])+100,amplitude_unit="counts",sample_axes=sample,
        trace_axes=trace,valid_mask=mask)


def test_stable_viewport_reuses_display_grid_when_panning_one_trace():
    p = profile(shape=(1200, 2600))
    g = geometry(p)
    y = g.y.edges(21, 1110)
    first = render_frame(p, g, (g.x.edges(111, 2312), y), stable_bins=True)
    shifted = render_frame(p, g, (g.x.edges(112, 2313), y), stable_bins=True)
    assert first.reduced and shifted.reduced
    common, i, j = np.intersect1d(first.trace_indices, shifted.trace_indices, return_indices=True)
    assert common.size >= first.trace_indices.size - 1
    step = first.rect[2] / first.trace_indices.size
    assert step == shifted.rect[2] / shifted.trace_indices.size
    np.testing.assert_array_equal(first.rect[0] + i * step, shifted.rect[0] + j * step)
    np.testing.assert_array_equal(first.data[:, i], shifted.data[:, j])
    assert first.data.shape[0] <= 1024 and first.data.shape[1] <= 2048

    detail_x = g.x.edges(2500, 2600)
    detail_y = g.y.edges(1182, 1200)
    detail = render_frame(p, g, (detail_x, detail_y), stable_bins=True)
    assert not detail.reduced
    assert detail.trace_indices[-1] == 2599 and detail.sample_indices[-1] == 1199
    np.testing.assert_array_equal(detail.data, p.amplitudes[np.ix_(detail.sample_indices, detail.trace_indices)])


def test_stable_viewport_keeps_uniform_spacing_at_partial_edge_bins():
    p = profile(shape=(33, 65))
    g = geometry(p)
    frame = render_frame(p, g, max_samples=20, max_traces=40, stable_bins=True)
    assert frame.sample_indices[-1] == 32
    assert frame.trace_indices[-1] == 64
    assert frame.rect[2] / len(frame.trace_indices) == 2 * g.x.step
    assert frame.rect[3] / len(frame.sample_indices) == 2 * g.y.step
    np.testing.assert_array_equal(frame.data, p.amplitudes[np.ix_(frame.sample_indices, frame.trace_indices)])

@pytest.mark.parametrize("mod,label,side",[
    ("Seismics","TWT (ms)",False),("Traditional","Depth (m)",False),
    ("ClearVu","Depth (m)",False),("SideVu","Slant range (m)",True)])
def test_orientation(mod,label,side):
    p=profile(mod);g=geometry(p);f=render_frame(p,g)
    assert g.side==side
    assert (g.x if side else g.y).label==label
    assert (g.y if side else g.x).label=="Trace position (0-based)"
    np.testing.assert_array_equal(f.data,p.amplitudes.T if side else p.amplitudes)
    assert not f.reduced
    assert f.rect==((1.875,-.5,2.,12.) if side else (-.5,1.875,12.,2.))

@pytest.mark.parametrize("kind,unit,label",[("distance","m","Distance (m)"),("acquisition_time","s","Acquisition time (s)")])
def test_trace_axes(kind,unit,label):
    p=profile(trace=[Axis(kind,100+np.arange(12)*3,unit)])
    g=geometry(p)
    assert g.x.label==label and g.x.bounds==(98.5,134.5)

@pytest.mark.parametrize("v",[np.arange(8)**2,np.arange(8)[::-1],np.r_[np.arange(7),np.nan]])
def test_fallback(v):
    g=geometry(profile(sample=[Axis("two_way_time",v,"ms")]))
    assert g.y.label=="Sample index" and "fallback" in g.y.note

def test_reordered_trace_axis():
    p=profile(trace=[Axis("distance",np.arange(12),"m")]).take_traces([2,0,1])
    g=geometry(p)
    assert g.x.label=="Trace position (0-based)" and g.x.note

def test_missing_axis():
    assert geometry(profile(sample=[])).y.label=="Sample index"

def test_singleton():
    p=profile(shape=(1,1));g=geometry(p)
    assert render_frame(p,g).data.shape==(1,1)
    assert navigate(g,g.bounds,zoom=(2,2))==g.bounds

@pytest.mark.parametrize("mod",["Seismics","SideVu"])
def test_exact_crop(mod):
    p=profile(mod);g=geometry(p)
    sx=(2.375,3.375);tx=(2.5,7.5)
    f=render_frame(p,g,(sx,tx) if g.side else (tx,sx))
    np.testing.assert_array_equal(f.sample_indices,[2,3,4,5])
    np.testing.assert_array_equal(f.trace_indices,[3,4,5,6,7])
    d=p.amplitudes[2:6,3:8]
    np.testing.assert_array_equal(f.data,d.T if g.side else d)

def test_nodata_no_mutation():
    m=np.ones((8,12),bool);m[2,3]=False
    p=profile(mask=m);before=p.amplitudes.tobytes()
    f=render_frame(p,geometry(p))
    assert np.isnan(f.data[2,3])
    f.data[:]=0
    assert p.amplitudes.tobytes()==before and not p.valid_mask[2,3]

@pytest.mark.parametrize("mod",["Seismics","SideVu"])
def test_bounded_preview(mod):
    p=profile(mod,shape=(103,119));g=geometry(p)
    f=render_frame(p,g,max_samples=9,max_traces=11)
    assert f.reduced and f.data.shape==((11,9) if g.side else (9,11))
    assert np.all(np.diff(f.sample_indices)>0) and np.all(np.diff(f.trace_indices)>0)
    np.testing.assert_array_equal(f.data,p.amplitudes[np.ix_(f.sample_indices,f.trace_indices)].T if g.side else p.amplitudes[np.ix_(f.sample_indices,f.trace_indices)])
    assert f.data.nbytes<=9*11*8

def test_outside():
    p=profile();g=geometry(p)
    assert render_frame(p,g,((100,110),g.y.bounds)) is None

@pytest.mark.parametrize("cap",[0,-1,4097,True,1.5])
def test_bad_cap(cap):
    p=profile()
    with pytest.raises(ValueError): render_frame(p,geometry(p),max_samples=cap)

def test_zoom_independent():
    g=geometry(profile());r=navigate(g,g.bounds,zoom=(2,1))
    assert r[0]==(2.5,8.5) and r[1]==g.y.bounds
    assert navigate(g,r,zoom=(.5,1))==g.bounds
    assert navigate(g,g.bounds,zoom=(1,2))[0]==g.x.bounds

def test_pan_clamped():
    g=geometry(profile());r=navigate(g,g.bounds,zoom=(2,2))
    assert navigate(g,r,pan=(100,100))[0][1]==g.x.bounds[1]
    assert navigate(g,r,pan=(-100,-100))[1][0]==g.y.bounds[0]
    assert navigate(g,r,zoom=(1e8,1e8))[0][1]-navigate(g,r,zoom=(1e8,1e8))[0][0]==1

def test_navigation_optional_margins_are_per_screen_axis():
    g=geometry(profile())
    x,y=navigate(g,g.bounds,zoom=(.5,.5),allow_margins=(True,False))
    assert x[0]<g.x.bounds[0] and x[1]>g.x.bounds[1]
    assert x[1]-x[0]==2*(g.x.bounds[1]-g.x.bounds[0])
    assert y==g.y.bounds
    x2,_=navigate(g,(x,y),pan=(100,0),allow_margins=(True,False))
    assert x2[0]<=g.x.bounds[0] and x2[1]>=g.x.bounds[1]
    x3,_=navigate(g,(x,y),zoom=(1e-9,1),allow_margins=(True,False))
    assert x3[1]-x3[0]==16*(g.x.bounds[1]-g.x.bounds[0])

@pytest.mark.parametrize("zoom",[(0,1),(-1,1),(np.nan,1)])
def test_bad_navigation(zoom):
    g=geometry(profile())
    with pytest.raises(ValueError): navigate(g,g.bounds,zoom=zoom)

@pytest.mark.parametrize("d,expected",[(np.array([np.nan]),(0.,1.)),(np.array([0.,0.]),(-.5,.5)),(np.array([-5.,2.,np.nan]),(-5.,2.))])
def test_levels(d,expected):
    assert levels(d)==expected

@pytest.mark.parametrize("traces", [2037, 2048, 2053])
def test_overview_never_pads_short_profiles(traces):
    p = profile(shape=(8, traces))
    frame = render_frame(p, geometry(p))
    assert frame.data.shape == (8, min(2048, traces))
    if traces <= 2048:
        np.testing.assert_array_equal(frame.data, p.amplitudes)
    else:
        assert frame.reduced
        assert np.all(np.diff(frame.trace_indices) > 0)


def test_filtered_preview_cache_reuses_overlap(monkeypatch):
    from echodzpro.processing import Stack
    from echodzpro.ui.viewer import TracePreviewCache, sample_grid

    p=profile(shape=(24,80))
    g=geometry(p)
    stack=Stack().add("Butterworth Band-pass",(100,1200,4))
    rows=np.arange(0,24,2)
    first=np.arange(32)
    second=np.array([*range(16,48),18])
    expected=sample_grid(p,g,rows,second,processing=stack)
    evaluated=[]
    original=Stack.evaluate

    def tracked(self,data,*args,**kwargs):
        evaluated.append(data.shape[1])
        return original(self,data,*args,**kwargs)

    monkeypatch.setattr(Stack,"evaluate",tracked)
    cache=TracePreviewCache(max_bytes=24*8*32)
    sample_grid(p,g,rows,first,processing=stack,preview_cache=cache)
    actual=sample_grid(p,g,rows,second,processing=stack,preview_cache=cache)
    np.testing.assert_array_equal(actual,expected)
    assert evaluated==[32,16]
    assert cache.used<=cache.max_bytes
    changed=stack.add("Gain",2)
    result=sample_grid(p,g,rows,second,processing=changed,preview_cache=cache)
    assert evaluated[-1]==32
    np.testing.assert_array_equal(result,sample_grid(p,g,rows,second,processing=changed))


def test_render_frame_cancels_between_filtered_trace_blocks():
    from echodzpro.processing import Stack
    from echodzpro.readers.io import Cancelled
    p=profile(shape=(24,100)); g=geometry(p)
    stack=Stack().add('Butterworth Band-pass',(100,1200,4))
    calls=[]
    def check():
        calls.append(1)
        if len(calls)>=4:raise Cancelled('cancel')
    with pytest.raises(Cancelled):
        render_frame(p,g,processing=stack,check=check)
    assert len(calls)==4
