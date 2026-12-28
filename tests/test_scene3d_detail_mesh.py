import numpy as np
import pytest
from echodzpro.scene3d.detail_mesh import clip_detail_mesh
from echodzpro.scene3d.geometry import SceneError


def test_patch_interpolates_only_inside_existing_triangles():
    vertices=np.array([[0.,0.,0.],[10.,0.,0.],[0.,0.,-10.],[10.,0.,-10.]])
    uv=np.array([[0.,0.],[1.,0.],[0.,1.],[1.,1.]])
    out,faces,coords=clip_detail_mesh(vertices,np.array([[0,1,2],[1,3,2]]),uv,(.2,.3,.7,.8))
    assert len(faces)>0 and np.isfinite(out).all()
    assert np.all((coords>=0)&(coords<=1))
    np.testing.assert_allclose(out[:,0],10*(.2+coords[:,0]*.5))
    np.testing.assert_allclose(out[:,2],-10*(.3+coords[:,1]*.5))
    # A missing second triangle stays missing rather than becoming a quad.
    single,one,_=clip_detail_mesh(vertices,np.array([[0,1,2]]),uv,(.2,.3,.7,.8))
    assert len(one)>0 and np.all(single[:,0]-single[:,2]<=10+1e-9)
    assert len(one)<len(faces)


def test_empty_and_invalid_meshes_are_not_rendered():
    vertices=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]])
    uv=np.array([[0.,0.],[.1,0.],[0.,.1]])
    out,faces,coords=clip_detail_mesh(vertices,np.array([[0,1,2]]),uv,(.5,.5,.9,.9))
    assert out.shape==(0,3) and faces.shape==(0,3) and coords.shape==(0,2)
    with pytest.raises(SceneError):clip_detail_mesh(vertices,np.array([[0,1,7]]),uv,(0,0,1,1))
    with pytest.raises(SceneError):clip_detail_mesh(vertices,np.array([[0,1,2]]),uv,(.5,0,.5,1))


def test_fully_contained_and_boundary_faces_keep_geometry_and_gaps():
    # One complete triangle, one crossing the boundary, one degenerate, and
    # one disconnected face outside. The fast path must not connect any gap.
    uv=np.array([[.3,.3],[.5,.3],[.3,.5], [.7,.3],[.9,.3],[.7,.5],
                 [.4,.4],[.4,.4],[.4,.4], [.95,.95],[1.,.95],[.95,1.]])
    vertices=np.column_stack((uv[:,0]*10,np.zeros(len(uv)),-uv[:,1]*10))
    source=np.arange(12,dtype=np.int64).reshape(-1,3)
    points,faces,coords=clip_detail_mesh(vertices,source,uv,(.2,.2,.8,.8))
    assert np.all((coords>=0)&(coords<=1))
    np.testing.assert_allclose(points[:,0],10*(.2+coords[:,0]*.6))
    np.testing.assert_allclose(points[:,2],-10*(.2+coords[:,1]*.6))
    assert len(faces)==3  # one original triangle and a clipped quad
    triangles=points[faces]
    assert np.all((np.max(triangles[:,:,0],axis=1)<6) |
                  (np.min(triangles[:,:,0],axis=1)>=7))
