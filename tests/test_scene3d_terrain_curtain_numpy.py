from types import SimpleNamespace
import hashlib
import os
import numpy as np
import pytest

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.terrain_curtain import align_curtain_to_terrain, _interval, _weights
from echodzpro.scene3d.terrain_curtain_numpy import _BoxTree, align_curtain_to_terrain_numpy as align
from test_scene3d_terrain_curtain import terrain, curtain


def assert_parity(dem,v,f,a):
    left=align_curtain_to_terrain(dem,v,f,a)
    right=align(dem,v,f,a)
    np.testing.assert_array_equal(right.faces,left.faces)
    np.testing.assert_allclose(right.vertices,left.vertices,rtol=1e-12,atol=1e-8,equal_nan=True)
    np.testing.assert_array_equal(right.amplitudes,left.amplitudes)
    assert (right.covered_intervals,right.total_intervals)==(left.covered_intervals,left.total_intervals)


def test_sloping_plane_matches_analytic_heights_and_legacy():
    dem=terrain();v,f,a=curtain();before=tuple(x.copy() for x in (dem.vertices,dem.faces,v,f,a))
    result=align(dem,v,f,a)
    np.testing.assert_allclose(result.vertices[:,2],v[:,2]+100+2*v[:,0]+3*v[:,1],atol=1e-10)
    assert_parity(dem,v,f,a)
    for actual,expected in zip((dem.vertices,dem.faces,v,f,a),before):np.testing.assert_array_equal(actual,expected)
    assert not result.vertices.flags.writeable and not result.faces.flags.writeable and not result.amplitudes.flags.writeable


def test_missing_dem_triangles_leave_holes():
    dem=terrain(gap=True);v,f,a=curtain();result=align(dem,v,f,a)
    assert (result.covered_intervals,result.total_intervals,len(result.faces))==(2,3,4)
    assert not any(np.min(v[face,0])<1 and np.max(v[face,0])>2 for face in result.faces)
    assert_parity(dem,v,f,a)


def test_shared_edges_and_triangle_vertices_preserve_coverage():
    dem=terrain();v,f,a=curtain()
    for y in (0.,1.,.5):
        v[:,1]=y
        result=align(dem,v,f,a)
        assert len(result.faces)==len(f)
        np.testing.assert_allclose(result.vertices[:,2],v[:,2]+100+2*v[:,0]+3*y,atol=1e-9)


def test_conflicting_overlaps_are_rejected_even_between_endpoints():
    dem=terrain();altered=dem.vertices.copy();altered[np.isin(altered[:,0],[1.,2.]),2]+=10.
    overlap=SimpleNamespace(vertices=np.r_[dem.vertices,altered],faces=np.r_[dem.faces,dem.faces+len(dem.vertices)])
    v=np.array([[0,.5,-1],[3,.5,-1],[0,.5,-2],[3,.5,-2]],dtype=float)
    f=np.array([[0,2,1],[1,2,3]])
    with pytest.raises(SceneError,match='No curtain faces'):align(overlap,v,f,np.ones(4))
    same=SimpleNamespace(vertices=np.r_[dem.vertices,dem.vertices],faces=np.r_[dem.faces,dem.faces+len(dem.vertices)])
    result=align(same,v,f,np.ones(4));assert len(result.faces)==2


def test_nodata_outside_coverage_limits_and_cooperative_cancel():
    dem=terrain();v,f,a=curtain();outside=v.copy();outside[:,1]=10
    with pytest.raises(SceneError,match='No curtain faces'):align(dem,outside,f,a)
    bad=SimpleNamespace(vertices=dem.vertices.copy(),faces=dem.faces);bad.vertices[0,2]=np.nan
    with pytest.raises(SceneError,match='finite valid'):align(bad,v,f,a)
    with pytest.raises(SceneError,match='budget'):align(dem,v,f,a,max_candidates=1)
    with pytest.raises(SceneError,match='budget'):align(dem,v,f,a,max_work_bytes=4096)
    calls=[]
    def cancel():
        calls.append(True)
        if len(calls)==4:raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):align(dem,v,f,a,check=cancel)
    assert len(calls)==4


def test_index_has_no_false_negatives_against_brute_barycentric_intersection():
    rng=np.random.default_rng(2026)
    for _ in range(12):
        vertices=rng.uniform(-100,100,(300,3));faces=np.arange(300).reshape(-1,3)
        tree=_BoxTree(vertices,faces,check=lambda:None)
        for _ in range(10):
            p0,p1=rng.uniform(-100,100,(2,2));found=set(tree.candidates(p0,p1,1e-8,limit=8192))
            for i,face in enumerate(faces):
                w0=_weights(vertices[face,:2],p0);w1=_weights(vertices[face,:2],p1)
                if w0 is not None and w1 is not None and _interval(w0,w1) is not None:
                    assert i in found


def test_index_handles_one_very_large_triangle_among_small_ones():
    rng=np.random.default_rng(7);small=rng.uniform(100,200,(900,3));huge=np.array([[-1e6,-1e6,0],[1e6,-1e6,0],[0,1e6,0]])
    vertices=np.vstack((huge,small));faces=np.arange(len(vertices)).reshape(-1,3)
    tree=_BoxTree(vertices,faces,check=lambda:None)
    found=tree.candidates(np.array([0.,0.]),np.array([1.,0.]),1e-8,limit=8192)
    assert found==[0]


def test_randomized_dem_holes_match_existing_alignment():
    rng=np.random.default_rng(517)
    for _ in range(20):
        n=12;xx,yy=np.meshgrid(np.arange(n,dtype=float),np.arange(n,dtype=float))
        vertices=np.column_stack((xx.ravel(),yy.ravel(),(100+2*xx+3*yy).ravel()))
        cells=[]
        for row in range(n-1):
            for col in range(n-1):
                i=row*n+col
                if rng.random()>.12:cells.append((i,i+n,i+1))
                if rng.random()>.12:cells.append((i+1,i+n,i+n+1))
        dem=SimpleNamespace(vertices=vertices,faces=np.asarray(cells,dtype=np.int64))
        x=np.sort(rng.uniform(.05,n-1.05,30));y=float(rng.uniform(.05,n-1.05))
        v=np.array([[p,y,z] for z in (-1.,-2.) for p in x]);count=len(x)
        f=np.asarray([(i,i+count,i+1) for i in range(count-1)]+[(i+1,i+count,i+count+1) for i in range(count-1)])
        a=rng.normal(size=len(v))
        try:expected=align_curtain_to_terrain(dem,v,f,a)
        except SceneError as exc:
            with pytest.raises(SceneError,match='No curtain faces'):align(dem,v,f,a)
            assert 'No curtain faces' in str(exc)
        else:
            actual=align(dem,v,f,a)
            np.testing.assert_array_equal(actual.faces,expected.faces)
            np.testing.assert_allclose(actual.vertices,expected.vertices,rtol=1e-12,atol=1e-8,equal_nan=True)
            assert actual.covered_intervals==expected.covered_intervals


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_REAL_DEM'),reason='Real DEM not configured')
def test_real_dem_profiles_match_existing_alignment_without_changing_file():
    rasterio=pytest.importorskip('rasterio')
    from pathlib import Path
    path=Path(os.environ['ECHODZPRO_TEST_REAL_DEM'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest()
    with rasterio.open(path) as source:
        assert source.count==1 and source.width<=500 and source.height<=500
        assert source.crs is not None and source.units[0]=='metre'
        transform=source.transform;assert transform.b==0 and transform.d==0
        heights=source.read(1,masked=True).filled(np.nan).astype(float)
    rows,cols=heights.shape;xx,yy=np.meshgrid(np.arange(cols),np.arange(rows))
    x=(xx+.5)*transform.a;y=(yy+.5)*transform.e
    vertices=np.column_stack((x.ravel(),y.ravel(),heights.ravel()))
    rr,cc=np.meshgrid(np.arange(rows-1),np.arange(cols-1),indexing='ij')
    start=(rr*cols+cc).ravel()
    faces=np.vstack((np.column_stack((start,start+cols,start+1)),
                     np.column_stack((start+1,start+cols,start+cols+1))))
    faces=faces[np.isfinite(vertices[faces]).all(axis=(1,2))]
    dem=SimpleNamespace(vertices=vertices,faces=faces)
    rng=np.random.default_rng(248)
    for row in rng.choice(np.arange(2,rows-2),size=5,replace=False):
        xs=np.linspace(2.2*transform.a,(cols-2.2)*transform.a,60)
        yvalue=(row+.37)*transform.e
        v=np.array([[p,yvalue,z] for z in (-1.,-2.) for p in xs]);n=len(xs)
        f=np.asarray([(i,i+n,i+1) for i in range(n-1)]+[(i+1,i+n,i+n+1) for i in range(n-1)])
        assert_parity(dem,v,f,np.arange(len(v),dtype=float))
    assert digest()==before
