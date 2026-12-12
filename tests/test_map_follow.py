"""Map navigation uses source trace identities, independent of acoustic values."""
import numpy as np
import pytest
from echodzpro.georeference import Track
from echodzpro.ui.map_model import follow_bounds,track_point,trace_at_cursor,union_boxes,viewport_box
from echodzpro.ui.viewer import geometry
from echodzpro.ui.paired import PairView
from test_startup_palette_sync import acquisition

def test_follow_center_and_scale():
    a=follow_bounds((100,200,300,340))
    b=follow_bounds((140,160,310,330))
    assert np.mean(a[0])==np.mean(b[0])==150
    assert np.mean(a[1])==np.mean(b[1])==320
    assert np.ptp(b[0])<np.ptp(a[0])
    assert np.ptp(b[1])<np.ptp(a[1])
    c=follow_bounds((150,150,320,320),minimum=8)
    assert c==((146,154),(316,324))
    assert follow_bounds(None) is None
    with pytest.raises(ValueError):follow_bounds((0,1,0,np.nan))

def test_track_cursor_missing_and_subset():
    t=Track(np.array([1.,np.nan,3.]),np.array([4.,5.,6.]),np.array([0,1,2]),"X","Y","test")
    assert track_point(t,0)==(1.,4.)
    assert track_point(t,1) is None
    assert track_point(t,2)==(3.,6.)
    assert track_point(t,3) is None
    assert track_point(t,-1) is None
    subset=Track(t.x[[0,2]],t.y[[0,2]],np.array([0,2]),"X","Y","test")
    assert track_point(subset,2)==(3.,6.)
    assert track_point(subset,1) is None

def test_cursor_native_axes(tmp_path):
    trad,clear,port,star=acquisition(tmp_path)
    for p in (trad,clear,port,star):
        g=geometry(p)
        x,y=(g.x.origin,g.y.origin+2*g.y.step) if g.side else (g.x.origin+2*g.x.step,g.y.origin)
        q,j=trace_at_cursor(g,x,y,profile=p)
        assert q is p and j==2
        assert trace_at_cursor(g,g.x.bounds[1],y,profile=p) is None
        assert trace_at_cursor(g,np.nan,y,profile=p) is None

def test_pair_cursor_and_missing_half(tmp_path):
    _,_,port,star=acquisition(tmp_path)
    pair=PairView.create(port,star)
    g=pair.geometry
    for row,ids in enumerate(pair.rows):
        for k,x in enumerate((-g.x.step/2,g.x.step/2)):
            q,j=trace_at_cursor(g,x,row,pair,port)
            expected=k if ids[k]>=0 else 1-k
            assert q is pair.profiles[expected] and j==ids[expected]

def test_pair_viewport_union():
    t=Track(np.array([0.,1.,2.]),np.array([0.,2.,3.]),np.arange(3),"X","Y","test")
    s=Track(np.array([10.,11.,12.]),np.array([20.,22.,23.]),np.arange(3),"X","Y","test")
    a=viewport_box(t,(1,2));b=viewport_box(s,(0,2))
    box=union_boxes([None,a,b])
    assert box==(a[0],b[1],a[2],b[3])
    assert union_boxes([None]) is None
