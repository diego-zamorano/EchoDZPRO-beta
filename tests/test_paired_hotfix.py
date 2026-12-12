import numpy as np
import pytest
from test_rsd_index import write,record,head
from test_rsd_decode import metadata
from echodzpro.readers.traditional import import_rsd
from echodzpro.ui.paired import PairView,transfer_viewport
from echodzpro.ui.viewer import geometry,navigate,Geometry,DisplayAxis
from echodzpro.rsd_crs import crs_options,validate_rsd_crs

def build(tmp_path):
    records=[record(ch,beam,ns=4,width=3,tick=t,extra=metadata())
             for t,ch,beam in [(1,11,2),(1,13,3),(2,11,2),(2,11,2),(2,13,3),(3,13,3),(4,11,2)]]
    return tuple(e.profile for e in import_rsd(write(tmp_path,head()+b"".join(records))).project.entries)

def test_union_keeps_every_native_ping(tmp_path):
    a,b=build(tmp_path)
    pair=PairView.create(a,b)
    assert len(pair.rows)==a.shape[1]+b.shape[1]-1
    for k,p in enumerate((a,b)):
        assert sorted(pair.rows[:,k][pair.rows[:,k]>=0])==list(range(p.shape[1]))
        for j in range(p.shape[1]):
            row=pair.row_for(p,j)
            assert pair.native_window(p,(row,row+1))==(j,j+1)
    assert not pair.rows.flags.writeable
    assert pair.geometry.side and pair.geometry.x.label=="Signed slant range (m)"

def test_pair_render_and_native_cursor(tmp_path):
    a,b=build(tmp_path);pair=PairView.create(a,b)
    frame=pair.frame()
    coords=pair.geometry.x.origin+pair.geometry.x.step*frame.sample_indices
    for k,p in enumerate((a,b)):
        side=coords<0 if k==0 else coords>=0
        for i,row in enumerate(frame.trace_indices):
            j=pair.rows[row,k]
            if j<0:assert np.isnan(frame.data[i,side]).all()
            else:
                for col in np.flatnonzero(side):
                    hit=pair.point(coords[col],row)
                    if hit is not None:
                        from echodzpro.ui.sidevu import display_counts
                        assert hit[0] is p and hit[1]==j
                        assert frame.data[i,col]==display_counts(p,np.asarray(hit[2]),j)
    assert np.isfinite(frame.data).any()
    assert not a.amplitudes.flags.writeable and not b.amplitudes.flags.writeable
    cropped=pair.frame(navigate(pair.geometry,pair.geometry.bounds,zoom=(2,2)),max_samples=2,max_traces=2)
    assert cropped.data.shape[0]<=2 and cropped.data.shape[1]<=2

def test_bottoms_and_single_missing_side(tmp_path):
    a,b=build(tmp_path);pair=PairView.create(a,b)
    for k,arr in enumerate(pair.bottoms()):
        assert np.isnan(arr[pair.rows[:,k]<0]).all()
        assert np.isfinite(arr[pair.rows[:,k]>=0]).all()

def test_view_transfer_depth_and_side():
    old=Geometry(DisplayAxis(100,0,1,"Trace position"),DisplayAxis(101,0,.1,"Acoustic range (m)"),False)
    new=Geometry(DisplayAxis(200,0,1,"Trace position"),DisplayAxis(201,0,.1,"Acoustic range (m)"),False)
    out=transfer_viewport(old,new,((24.5,49.5),(2,6)))
    assert out[0]==pytest.approx((49.5,99.5))
    assert out[1]==pytest.approx((2,6))
    side=Geometry(DisplayAxis(200,-9.95,.1,"Signed slant range (m)"),DisplayAxis(400,0,1,"Acquisition row"),True)
    out=transfer_viewport(new,side,out)
    assert out[1]==pytest.approx((99.5,199.5))
    assert out[0]==pytest.approx(side.x.bounds)

def test_crs_choices():
    options=crs_options()
    assert options[0][1]=="EPSG:4326"
    assert "WGS" in options[0][0]
    assert options[-1][1] is None
    for name,code in options:assert validate_rsd_crs(code)==code
    assert "EPSG:4269" in dict((code,name) for name,code in options)

def staggered(tmp_path, timeline):
    records = [record(11 if side==2 else 13,side,ns=4,width=3,tick=t,extra=metadata())
               for side,t in timeline]
    return tuple(e.profile for e in import_rsd(write(tmp_path,head()+b"".join(records))).project.entries)


def test_small_interleaved_skew_retains_exact_native_samples(tmp_path):
    a,b=staggered(tmp_path,[(2,100),(3,101),(2,180),(3,184),(2,260),(3,260)])
    pair=PairView.create(a,b)
    assert pair.aligned==2
    np.testing.assert_array_equal(pair.rows,[[0,0],[1,1],[2,2]])
    np.testing.assert_array_equal(a.trace_axes[0].values,[100,180,260])
    np.testing.assert_array_equal(b.trace_axes[0].values,[101,184,260])
    for row in range(3):
        for side,x in enumerate((-3.,3.)):
            hit=pair.point(x,row)
            assert hit and hit[0] is (a,b)[side] and hit[1]==row


def test_missing_side_not_filled_or_shifted(tmp_path):
    a,b=staggered(tmp_path,[(2,100),(3,101),(2,180),(2,260),(3,262),(2,340),(3,345)])
    pair=PairView.create(a,b)
    assert pair.aligned==2
    np.testing.assert_array_equal(pair.rows,[[0,0],[1,-1],[2,1],[3,-1],[-1,2]])
    assert pair.point(3.,1) is None


def test_dense_or_repeated_clock_never_inferred(tmp_path):
    a,b=staggered(tmp_path,[(2,10),(3,12),(2,14),(3,16)])
    assert PairView.create(a,b).aligned==0
    a,b=staggered(tmp_path,[(2,10),(3,11),(2,10),(3,90)])
    assert PairView.create(a,b).aligned==0
