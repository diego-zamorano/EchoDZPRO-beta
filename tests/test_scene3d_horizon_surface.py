from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.horizon_surface import interpolate_horizon_surface


def line(vertices,reference='EGM2008'):
    return SimpleNamespace(vertices=np.asarray(vertices,dtype=float),segments=((0,len(vertices)),),vertical_reference=reference)


def test_interpolated_surface_rejects_long_edges_and_preserves_inputs():
    a=line([[0,0,1],[1,0,2],[100,100,4],[101,100,5]])
    b=line([[0,1,3],[100,101,6]])
    original=a.vertices.copy(); original_b=b.vertices.copy()
    result=interpolate_horizon_surface([a,b],max_edge_m=2,horizontal_reference='Local metric AEQD')
    assert len(result.faces)==2 and result.horizontal_reference=='Local metric AEQD'
    assert all(np.max(np.ptp(result.vertices[f,:2],axis=0))<=1 for f in result.faces)
    assert 'not measured' in result.description and not result.faces.flags.writeable
    np.testing.assert_array_equal(a.vertices,original)
    np.testing.assert_array_equal(b.vertices,original_b)


def test_rejects_mismatched_references_duplicate_xy_and_degenerate_geometry():
    a=line([[0,0,1],[1,0,1],[0,1,1]])
    with pytest.raises(SceneError,match='references differ'):
        interpolate_horizon_surface([a,line([[2,2,1]],'different')],max_edge_m=5,horizontal_reference='metric')
    with pytest.raises(SceneError,match='Duplicate XY'):
        interpolate_horizon_surface([a,line([[0,0,2]])],max_edge_m=5,horizontal_reference='metric')
    with pytest.raises(SceneError,match='collinear'):
        interpolate_horizon_surface([line([[0,0,0],[1,0,0]]),line([[2,0,0]])],max_edge_m=5,horizontal_reference='metric')
    with pytest.raises(SceneError,match='maximum edge'):
        interpolate_horizon_surface([a,line([[1,1,1]])],max_edge_m=.01,horizontal_reference='metric')


def test_cancellation_is_propagated():
    def cancel(): raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        interpolate_horizon_surface([line([[0,0,0],[1,0,0]]),line([[0,1,0]])],max_edge_m=2,horizontal_reference='metric',check=cancel)


def test_surface_requires_two_distinct_profiles():
    a=line([[0,0,0],[1,0,0],[0,1,0]])
    with pytest.raises(SceneError,match='two horizon lines'):
        interpolate_horizon_surface([a],max_edge_m=3,horizontal_reference='metric')
    b=line([[0,2,0],[1,2,0]])
    a.source_id=b.source_id='same-profile'
    with pytest.raises(SceneError,match='distinct profiles'):
        interpolate_horizon_surface([a,b],max_edge_m=3,horizontal_reference='metric')
    b.source_id='different-profile'
    assert len(interpolate_horizon_surface([a,b],max_edge_m=3,horizontal_reference='metric').faces)>0


def test_identical_intersections_merge_without_averaging_conflicts():
    first=line([[0,0,1],[1,0,2],[2,0,3]])
    second=line([[1,-1,4],[1,0,2],[1,1,5]])
    result=interpolate_horizon_surface([first,second],max_edge_m=3,horizontal_reference='metric')
    assert len(result.vertices)==5 and np.count_nonzero(np.all(result.vertices[:,:2]==[1,0],axis=1))==1
    bad=line([[1,-1,4],[1,0,2.01],[1,1,5]])
    with pytest.raises(SceneError,match='conflicting heights'):
        interpolate_horizon_surface([first,bad],max_edge_m=3,horizontal_reference='metric')


def test_rejects_known_gaps_even_when_shorter_than_edge_limit():
    broken=line([[0,0,0],[1,0,0],[2,0,0],[3,0,0]])
    broken.segments=((0,2),(2,4))
    with pytest.raises(SceneError,match='known gap'):
        interpolate_horizon_surface([broken,line([[0,1,0],[3,1,0]])],max_edge_m=10,horizontal_reference='metric')


def test_bent_line_cannot_create_a_surface_without_a_neighbouring_line():
    bent=line([[0,0,0],[1,0,0],[0,1,0]])
    distant=line([[100,100,0],[101,100,0]])
    with pytest.raises(SceneError,match='supported triangles'):
        interpolate_horizon_surface([bent,distant],max_edge_m=2,horizontal_reference='metric')


def test_intersections_still_support_triangles_after_duplicate_merge():
    horizontal=line([[-1,0,1],[0,0,1],[1,0,1]])
    vertical=line([[0,-1,1],[0,0,1],[0,1,1]])
    result=interpolate_horizon_surface([horizontal,vertical],max_edge_m=2,horizontal_reference='metric')
    assert len(result.faces)==4
    for face in result.faces:
        assert np.any(np.all(result.vertices[face,:2]==[0,0],axis=1))


def test_bent_profile_does_not_gain_shortcut_between_nonconsecutive_points():
    bent=line([[0,0,0],[0,3,0],[3,3,0],[3,0,0]])
    nearby=line([[1.5,1.2,0],[1.5,1.5,0]])
    result=interpolate_horizon_surface([bent,nearby],max_edge_m=5,horizontal_reference='metric')
    assert len(result.faces)>0
    # The lower pair belongs to one profile but is separated by two bends.
    a=np.flatnonzero(np.all(result.vertices[:,:2]==[0,0],axis=1))[0]
    b=np.flatnonzero(np.all(result.vertices[:,:2]==[3,0],axis=1))[0]
    assert not any(a in face and b in face for face in result.faces)
    # Adjacent source samples remain eligible for triangles supported by the other profile.
    assert any(0 in face and 1 in face for face in result.faces)


def test_crossing_between_samples_is_split_only_when_heights_agree():
    horizontal=line([[-2,0,0],[2,0,4]])
    vertical=line([[0,-2,1],[0,2,3]])
    before=horizontal.vertices.copy(),vertical.vertices.copy()
    result=interpolate_horizon_surface([horizontal,vertical],max_edge_m=4,horizontal_reference='metric')
    crossing=np.flatnonzero(np.all(result.vertices[:,:2]==[0,0],axis=1))
    assert len(crossing)==1 and result.vertices[crossing[0],2]==pytest.approx(2.)
    assert len(result.faces)==4 and all(crossing[0] in face for face in result.faces)
    np.testing.assert_array_equal(horizontal.vertices,before[0])
    np.testing.assert_array_equal(vertical.vertices,before[1])
    vertical.vertices[:,2]+=1
    with pytest.raises(SceneError,match='Crossing profiles.*conflicting'):
        interpolate_horizon_surface([horizontal,vertical],max_edge_m=4,horizontal_reference='metric')


def test_overlapping_profile_segments_are_not_silently_merged():
    first=line([[0,0,0],[3,0,0]])
    second=line([[1,0,0],[2,0,0],[2,1,0]])
    with pytest.raises(SceneError,match='Overlapping profile segments'):
        interpolate_horizon_surface([first,second],max_edge_m=5,horizontal_reference='metric')


def test_crossing_check_has_bounded_work_and_cancellation():
    from echodzpro.scene3d.surface_crossings import split_intersections
    arrays=[np.array([[0.,float(i),0.],[10.,float(i),0.]]) for i in range(4)]
    with pytest.raises(SceneError,match='work budget'):
        split_intersections(arrays,check=lambda:None,max_comparisons=1)
    with pytest.raises(RuntimeError,match='cancelled'):
        split_intersections(arrays,check=lambda:(_ for _ in ()).throw(RuntimeError('cancelled')))


def test_endpoint_intersection_uses_existing_point_and_limits_added_vertices():
    from echodzpro.scene3d.surface_crossings import split_intersections
    first=line([[-1,0,0],[1,0,2]])
    second=line([[0,0,1],[0,1,1]])
    split=split_intersections([first.vertices,second.vertices],check=lambda:None)
    np.testing.assert_array_equal(split[0][1],second.vertices[0])
    np.testing.assert_array_equal(split[1],second.vertices)
    with pytest.raises(SceneError,match='point or memory budget'):
        split_intersections([first.vertices,second.vertices],check=lambda:None,max_splits=0)


def test_collinear_touching_needs_shared_vertex():
    from echodzpro.scene3d.surface_crossings import split_intersections
    a=np.array([[0.,0.,0.],[1.,0.,0.]])
    b=np.array([[1.,0.,0.],[2.,0.,0.]])
    result=split_intersections([a,b],check=lambda:None)
    assert len(result)==2
