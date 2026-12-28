import numpy as np
import pytest

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.visible_texture_bounds import visible_texture_bounds


def quad():
    vertices=np.array([[-2.,-2.,0.],[2.,-2.,0.],[-2.,2.,0.],[2.,2.,0.]])
    uv=np.array([[0.,0.],[1.,0.],[0.,1.],[1.,1.]])
    faces=np.array([[0,1,2],[1,3,2]])
    return vertices,faces,uv


def test_visible_region_is_clipped_to_view_not_whole_triangle():
    vertices,faces,uv=quad()
    np.testing.assert_allclose(visible_texture_bounds(vertices,faces,uv,np.eye(4)),(.25,.25,.75,.75))
    # Doubling camera magnification requests one quarter of each source axis.
    matrix=np.diag([2.,2.,1.,1.])
    np.testing.assert_allclose(visible_texture_bounds(vertices,faces,uv,matrix),(.375,.375,.625,.625))


def test_no_visible_faces_no_detail_and_holes_never_create_faces():
    vertices,faces,uv=quad()
    matrix=np.eye(4);matrix[0,3]=10.
    assert visible_texture_bounds(vertices,faces,uv,matrix) is None
    assert visible_texture_bounds(vertices,np.empty((0,3),dtype=int),uv,np.eye(4)) is None
    # Only a real face participates in the result, even for disconnected UV.
    vertices=np.array([[-.9,-.9,0.],[-.5,-.9,0.],[-.9,-.5,0.],
                       [3.,3.,0.],[4.,3.,0.],[3.,4.,0.]])
    uv=np.array([[0.,0.],[.1,0.],[0.,.1],[.9,.9],[1.,.9],[.9,1.]])
    bounds=visible_texture_bounds(vertices,np.array([[0,1,2],[3,4,5]]),uv,np.eye(4))
    np.testing.assert_allclose(bounds,(0.,0.,.1,.1))


def test_perspective_near_plane_and_invalid_inputs():
    vertices,faces,uv=quad();matrix=np.eye(4)
    vertices[:,2]=2.
    assert visible_texture_bounds(vertices,faces,uv,matrix) is None
    vertices[0,2]=0.
    bounds=visible_texture_bounds(vertices,faces,uv,matrix)
    assert bounds is not None and 0<=bounds[0]<=bounds[2]<=1 and 0<=bounds[1]<=bounds[3]<=1
    with pytest.raises(SceneError):visible_texture_bounds(vertices,faces,uv,np.full((4,4),np.nan))
    with pytest.raises(SceneError):visible_texture_bounds(vertices,faces,uv,np.eye(4),max_faces=1)
    with pytest.raises(SceneError):visible_texture_bounds(vertices,np.array([[0,1,10]]),uv,np.eye(4))
