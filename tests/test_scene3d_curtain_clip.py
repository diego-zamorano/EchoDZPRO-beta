from types import SimpleNamespace
import numpy as np
import pytest

pytest.importorskip('vtkmodules')
from vtkmodules.util.numpy_support import vtk_to_numpy
from echodzpro.scene3d.curtain_clip import clip_curtain
from echodzpro.scene3d.curtain_render import build_curtain_actor
from echodzpro.scene3d.geometry import SceneError


def curtain():
    # Two disconnected rectangles, with a deliberate 9 m gap between them.
    points=np.array([[0,0,0],[1,0,0],[0,0,-10],[1,0,-10],
                     [10,0,0],[11,0,0],[10,0,-10],[11,0,-10]],dtype=float)
    faces=np.array([[0,2,1],[1,2,3],[4,6,5],[5,6,7]],dtype=np.int64)
    values=points[:,0]+2*points[:,2]
    return SimpleNamespace(vertices=points,faces=faces,amplitudes=values,
        trace_indices=np.array([0,1,0,1,10,11,10,11]),vertical_reference='relative test')


def test_clip_interpolates_only_existing_faces_and_preserves_source():
    source=curtain();actor=build_curtain_actor(source,clip=30.)
    original=actor.GetMapper().GetInput()
    points=vtk_to_numpy(original.GetPoints().GetData()).copy()
    scalars=vtk_to_numpy(original.GetPointData().GetScalars()).copy()
    output=clip_curtain(original,-7.,-3.)
    out=vtk_to_numpy(output.GetPoints().GetData())
    values=vtk_to_numpy(output.GetPointData().GetScalars())
    assert output.GetNumberOfPolys()>0 and out[:,2].min()>=-7.000001 and out[:,2].max()<=-2.999999
    np.testing.assert_allclose(values,out[:,0]+2*out[:,2],atol=1e-6)
    assert np.all((out[:,0]<=1.)|(out[:,0]>=10.))
    assert output.GetPointData().GetArray('Source trace index') is None
    assert original.GetPointData().GetArray('Source trace index') is not None
    np.testing.assert_array_equal(vtk_to_numpy(original.GetPoints().GetData()),points)
    np.testing.assert_array_equal(vtk_to_numpy(original.GetPointData().GetScalars()),scalars)


@pytest.mark.parametrize('lo,hi',[(1,1),(2,1),(float('nan'),1),(False,1)])
def test_rejects_invalid_intervals(lo,hi):
    actor=build_curtain_actor(curtain(),clip=30.)
    with pytest.raises(SceneError,match='interval|minimum'):
        clip_curtain(actor.GetMapper().GetInput(),lo,hi)


def test_empty_interval_budget_and_cancellation_leave_source_untouched():
    actor=build_curtain_actor(curtain(),clip=30.);source=actor.GetMapper().GetInput()
    before=vtk_to_numpy(source.GetPoints().GetData()).copy()
    with pytest.raises(SceneError,match='No curtain faces'):clip_curtain(source,1.,2.)
    with pytest.raises(SceneError,match='budget'):clip_curtain(source,-7.,-3.,max_work_bytes=4096)
    calls=[]
    def cancel():
        calls.append(1)
        if len(calls)==2:raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):clip_curtain(source,-7.,-3.,check=cancel)
    np.testing.assert_array_equal(vtk_to_numpy(source.GetPoints().GetData()),before)
