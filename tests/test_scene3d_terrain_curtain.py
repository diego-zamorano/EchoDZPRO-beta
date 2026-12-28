import os
from types import SimpleNamespace
import numpy as np
import pytest

pytestmark=pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK required')


def terrain(gap=False):
    points=np.array([[x,y,100+2*x+3*y] for y in (0.,1.) for x in (0.,1.,2.,3.)])
    faces=[]
    for col in range(3):
        if gap and col==1:continue
        a=col;faces.extend([[a,a+4,a+1],[a+1,a+4,a+5]])
    return SimpleNamespace(vertices=points,faces=np.array(faces,dtype=np.int64))


def curtain():
    x=np.array([.2,.8,2.2,2.8]);n=len(x)
    vertices=np.array([[v,.5,z] for z in (-1.,-2.) for v in x])
    faces=[]
    for col in range(n-1):faces.extend([[col,col+n,col+1],[col+1,col+n,col+n+1]])
    return vertices,np.array(faces,dtype=np.int64),np.arange(2*n,dtype=float)


def test_interpolation_spans_valid_triangles_and_preserves_source():
    from echodzpro.scene3d.terrain_curtain import align_curtain_to_terrain
    dem=terrain();v,f,a=curtain();original=(dem.vertices.copy(),v.copy(),f.copy(),a.copy())
    result=align_curtain_to_terrain(dem,v,f,a)
    assert len(result.faces)==6 and result.covered_intervals==result.total_intervals==3
    np.testing.assert_allclose(result.vertices[:,2],v[:,2]+100+2*v[:,0]+3*v[:,1])
    for left,right in zip((dem.vertices,v,f,a),original):np.testing.assert_array_equal(left,right)
    assert not result.vertices.flags.writeable and not result.faces.flags.writeable


def test_dem_hole_never_bridged_even_when_endpoints_are_valid():
    from echodzpro.scene3d.terrain_curtain import align_curtain_to_terrain
    v,f,a=curtain();result=align_curtain_to_terrain(terrain(gap=True),v,f,a)
    assert len(result.faces)==4 and result.covered_intervals==2 and result.total_intervals==3
    assert not any(np.min(v[face,0])<1 and np.max(v[face,0])>2 for face in result.faces)


def test_outside_dem_conflicting_heights_budgets_and_cancellation():
    from echodzpro.scene3d.terrain_curtain import align_curtain_to_terrain
    from echodzpro.scene3d.geometry import SceneError
    v,f,a=curtain();v[:,1]=10
    with pytest.raises(SceneError,match='No curtain faces'):align_curtain_to_terrain(terrain(),v,f,a)
    v,f,a=curtain();dem=terrain();duplicate=SimpleNamespace(vertices=np.r_[dem.vertices,dem.vertices+np.array([0,0,10])],
        faces=np.r_[dem.faces,dem.faces+len(dem.vertices)])
    with pytest.raises(SceneError,match='No curtain faces'):align_curtain_to_terrain(duplicate,v,f,a)
    with pytest.raises(SceneError,match='budget'):align_curtain_to_terrain(dem,v,f,a,max_candidates=1)
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):align_curtain_to_terrain(dem,v,f,a,check=cancel)


def test_overlapping_surfaces_conflicting_only_between_endpoints_are_rejected():
    from echodzpro.scene3d.terrain_curtain import align_curtain_to_terrain
    from echodzpro.scene3d.geometry import SceneError
    dem=terrain();altered=dem.vertices.copy();altered[np.isin(altered[:,0],[1.,2.]),2]+=10.
    overlap=SimpleNamespace(vertices=np.r_[dem.vertices,altered],faces=np.r_[dem.faces,dem.faces+len(dem.vertices)])
    v=np.array([[0,.5,-1],[3,.5,-1],[0,.5,-2],[3,.5,-2]],dtype=float)
    with pytest.raises(SceneError,match='No curtain faces'):
        align_curtain_to_terrain(overlap,v,np.array([[0,2,1],[1,2,3]]),np.ones(4))
