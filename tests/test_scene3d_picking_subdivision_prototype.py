import numpy as np
import pytest
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.picking_subdivision_prototype import subdivide_below_picking


def mesh():
    # One wide curtain cell; a bent horizon at the intermediate trace cannot
    # be represented faithfully by interpolating only the cell endpoints.
    points=np.array([[0,0,0],[2,0,0],[0,0,-10],[2,0,-10]],dtype=float)
    faces=np.array([[0,2,1],[1,2,3]],dtype=np.int64)
    traces=np.array([0,2,0,2]);values=points[:,0]+2*points[:,2]
    uv=np.column_stack((points[:,0]/2,-points[:,2]/10))
    return points,faces,values,traces,uv


def run(picks,**kwargs):
    points,faces,values,traces,uv=mesh()
    return subdivide_below_picking(points,faces,values,traces,picks,
        curtain_reference='relative metres',picking_reference='relative metres',uv=uv,**kwargs)


def test_bent_picking_preserves_geometry_amplitudes_uv_and_boundary():
    source=mesh(); before=[a.copy() for a in source]
    result=run(np.array([-2.,-5.,-1.]))
    p=result.vertices;t=result.trace_coordinate
    assert np.allclose(p[:,0],t) and np.allclose(p[:,1],0)
    expected=np.where(t<=1,-2-3*t,-5+4*(t-1))
    assert np.all(p[:,2]<=expected+1e-9)
    assert np.any(np.isclose(t,1) & np.isclose(p[:,2],-5))
    np.testing.assert_allclose(result.amplitudes,p[:,0]+2*p[:,2],atol=1e-10)
    np.testing.assert_allclose(result.uv,np.column_stack((p[:,0]/2,-p[:,2]/10)),atol=1e-10)
    for original,copy in zip(source,before):np.testing.assert_array_equal(original,copy)


def test_missing_picking_leaves_only_unknown_strips_unmodified():
    result=run(np.array([-2.,-5.,np.nan]))
    p=result.vertices;t=result.trace_coordinate
    assert np.all(p[t<1-1e-9,2] <= (-2-3*t[t<1-1e-9])+1e-9)
    assert np.any((t>1+1e-9)&np.isclose(p[:,2],0))
    assert result.report['uncut_missing_strips']>0


def test_missing_intervals_are_counted_even_when_entire_faces_are_kept():
    points=np.array([[0.,0.,-9.],[4.,0.,-9.],[0.,0.,-10.],[4.,0.,-10.]])
    faces=np.array([[0,2,1],[1,2,3]])
    # Both triangles span the same four trace intervals. Three have a missing
    # endpoint; the values farther outside the curtain must not be counted.
    picks=np.array([-1.,-1.,np.nan,np.nan,np.nan,np.nan])
    result=subdivide_below_picking(points,faces,np.ones(4),np.array([0,4,0,4]),picks,
        curtain_reference='z',picking_reference='z')
    assert result.report['whole_faces_kept']==2
    assert result.report['uncut_missing_strips']==0  # no subdivision was needed
    assert result.report['missing_pick_intervals']==3  # deduplicated across faces
    np.testing.assert_allclose(np.sort(result.vertices[:,2]),[-10.,-10.,-10.,-9.,-9.,-9.])


def test_missing_intervals_exclude_gaps_between_disconnected_cells():
    p,f,v,t,uv=mesh();p2=p+np.array([10,0,0]);f2=f+4
    picks=np.full(13,-3.);picks[1]=np.nan;picks[5:8]=np.nan;picks[11]=np.nan
    result=subdivide_below_picking(np.r_[p,p2],np.r_[f,f2],np.r_[v,v+10],np.r_[t,t+10],picks,
        curtain_reference='z',picking_reference='z',uv=np.r_[uv,uv])
    assert result.report['missing_pick_intervals']==4  # 0–1, 1–2, 10–11, 11–12


def test_no_nodata_bridge_or_new_cells():
    # Two disjoint rectangles; trace gap 2..9 must remain geometrically empty.
    p,f,v,t,uv=mesh(); p2=p+np.array([10,0,0]); f2=f+4
    result=subdivide_below_picking(np.r_[p,p2],np.r_[f,f2],np.r_[v,v+10],np.r_[t,t+10],
        np.full(13,-3.),curtain_reference='z',picking_reference='z',uv=np.r_[uv,uv])
    assert np.all((result.vertices[:,0]<=2)|(result.vertices[:,0]>=10))


def test_budgets_cancellation_and_reference_mismatch_fail_without_partial_result():
    with pytest.raises(SceneError,match='budget'):run(np.full(3,-3.),max_strips=1)
    with pytest.raises(SceneError,match='budget'):run(np.full(3,-3.),max_output_triangles=1)
    with pytest.raises(RuntimeError,match='cancel'):
        run(np.full(3,-3.),check=lambda:(_ for _ in ()).throw(RuntimeError('cancel')))
    p,f,v,t,uv=mesh()
    with pytest.raises(SceneError,match='references'):
        subdivide_below_picking(p,f,v,t,np.full(3,-3.),curtain_reference='a',picking_reference='b',uv=uv)
