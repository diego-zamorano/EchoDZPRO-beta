"""Visibility must never borrow a texel across NoData or track breaks."""
from types import SimpleNamespace

import numpy as np
import pytest

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.texture_gap_mask import conservative_texture_mask


def _track(n,segments=None):
    return SimpleNamespace(positions=np.arange(n,dtype=np.int64),segments=segments or ((0,n),))


def _brute(valid,values,nav,track,rows,cols,row_valid=None):
    ns,nt=values.shape
    represented=np.zeros(nt,bool);boundaries=set()
    for a,b in track.segments:
        start=int(track.positions[a]);end=int(track.positions[b-1])+1
        represented[start:end]=True;boundaries.update((start,end))
    out=np.ones((len(rows),len(cols)),bool)
    for i in range(len(rows)):
        r0=int(rows[max(0,i-1)]);r1=int(rows[min(len(rows)-1,i+1)])+1
        for j in range(len(cols)):
            c0=int(cols[max(0,j-1)]);c1=int(cols[min(len(cols)-1,j+1)])+1
            out[i,j]=(valid[r0:r1,c0:c1].all() and np.isfinite(values[r0:r1,c0:c1]).all()
                and nav[c0:c1].all() and represented[c0:c1].all()
                and (row_valid is None or row_valid[r0:r1].all())
                and not any(c0<edge<c1 for edge in boundaries))
    return out


def test_nearest_footprint_masks_gps_and_nodata_with_no_source_changes():
    values=np.ones((10,100));values[:,50]=100.;values[:,51:]=2.;values[5,22]=np.nan
    valid=np.ones(values.shape,bool);valid[3,23]=False
    nav=np.ones(100,bool);nav[50]=False
    rows=np.linspace(0,9,4,dtype=int);cols=np.linspace(0,99,40,dtype=int);track=_track(100)
    before=values.copy();valid_before=valid.copy();nav_before=nav.copy()
    mask=conservative_texture_mask(valid,values,nav,track,row_centres=rows,column_centres=cols,
                                   row_block=3,column_block=17)
    np.testing.assert_array_equal(mask,_brute(valid,values,nav,track,rows,cols))
    # Valid source trace 51 maps under nearest to raster texel 20; its
    # selected centre is source trace 50, which lacks GPS and must be hidden.
    index=int(np.floor((51/99)*len(cols)))
    assert index==20 and cols[index]==50 and not mask[:,index].any()
    # A NoData cell inside the footprint is excluded, not averaged away.
    j=int(np.flatnonzero((cols>=22))[0]);i=2
    assert not mask[i,j]
    assert mask[:,3].any() and mask[:,-4].any()
    np.testing.assert_array_equal(values,before);np.testing.assert_array_equal(valid,valid_before)
    np.testing.assert_array_equal(nav,nav_before)


def test_track_segments_are_mapped_through_native_positions_and_cannot_be_bridged():
    values=np.ones((6,20));valid=np.ones(values.shape,bool);nav=np.ones(20,bool)
    # Positions are deliberately decimated. Each segment is expressed in
    # track indices; their native boundary falls between trace 8 and trace 10.
    positions=np.arange(0,20,2,dtype=int)
    track=SimpleNamespace(positions=positions,segments=((0,5),(5,10)))
    rows=np.array([0,2,5]);cols=np.array([0,4,8,10,14,18])
    mask=conservative_texture_mask(valid,values,nav,track,row_centres=rows,column_centres=cols)
    np.testing.assert_array_equal(mask,_brute(valid,values,nav,track,rows,cols))
    assert not mask[:,2].any() and not mask[:,3].any()
    assert mask[:,0].all() and mask[:,-1].all()


def test_adjacent_segments_with_valid_gps_still_hide_the_boundary():
    values=np.ones((6,100));valid=np.ones(values.shape,bool);nav=np.ones(100,bool)
    track=_track(100,((0,50),(50,100)));rows=np.array([0,2,5]);cols=np.linspace(0,99,40,dtype=int)
    mask=conservative_texture_mask(valid,values,nav,track,row_centres=rows,column_centres=cols)
    np.testing.assert_array_equal(mask,_brute(valid,values,nav,track,rows,cols))
    assert not mask[:,19].any() and not mask[:,20].any()


def test_vertical_mask_and_input_limits_are_explicit():
    values=np.ones((6,10));valid=np.ones(values.shape,bool);nav=np.ones(10,bool);track=_track(10)
    rows=np.array([0,2,5]);cols=np.array([0,4,9]);vertical=np.ones(6,bool);vertical[1]=False
    mask=conservative_texture_mask(valid,values,nav,track,row_centres=rows,column_centres=cols,row_valid=vertical)
    np.testing.assert_array_equal(mask,_brute(valid,values,nav,track,rows,cols,vertical))
    assert not mask[0].any() and not mask[1].any() and mask[2].all()
    with pytest.raises(SceneError,match='working-memory budget'):
        conservative_texture_mask(valid,values,nav,track,row_centres=rows,column_centres=cols,max_work_bytes=64)
    with pytest.raises(SceneError,match='inspection budget'):
        conservative_texture_mask(valid,values,nav,track,row_centres=rows,column_centres=cols,max_inspected_samples=4)
    with pytest.raises(SceneError,match='track segment'):
        conservative_texture_mask(valid,values,nav,_track(10,((0,6),(5,10))),row_centres=rows,column_centres=cols)


def test_cancellation_is_checked_during_tiled_scan():
    values=np.ones((20,100));valid=np.ones(values.shape,bool);nav=np.ones(100,bool);calls=[]
    def cancel():
        calls.append(1)
        if len(calls)==4:raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        conservative_texture_mask(valid,values,nav,_track(100),row_centres=np.array([0,10,19]),
                                  column_centres=np.array([0,50,99]),row_block=2,column_block=10,check=cancel)


def test_varied_footprints_match_independent_brute_force():
    rng=np.random.default_rng(709)
    for _ in range(30):
        ns=int(rng.integers(4,20));nt=int(rng.integers(6,25))
        values=rng.normal(size=(ns,nt));valid=rng.random((ns,nt))>.04
        values[rng.random((ns,nt))<.02]=np.nan
        nav=rng.random(nt)>.03;vertical=rng.random(ns)>.04
        rows=np.sort(rng.choice(ns,size=int(rng.integers(2,min(ns,7)+1)),replace=False))
        cols=np.sort(rng.choice(nt,size=int(rng.integers(2,min(nt,9)+1)),replace=False))
        boundary=int(rng.integers(1,nt));track=_track(nt,((0,boundary),(boundary,nt)))
        mask=conservative_texture_mask(valid,values,nav,track,row_centres=rows,column_centres=cols,
                                       row_valid=vertical,row_block=3,column_block=5)
        np.testing.assert_array_equal(mask,_brute(valid,values,nav,track,rows,cols,vertical))
