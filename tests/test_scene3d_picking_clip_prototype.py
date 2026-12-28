import numpy as np
import pytest

pytest.importorskip('vtkmodules')
from vtkmodules.util.numpy_support import vtk_to_numpy, numpy_to_vtk
from echodzpro.scene3d.curtain_render import build_curtain_actor
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.picking_clip_prototype import clip_below_picking
from test_scene3d_curtain_clip import curtain

REFERENCE={'curtain_reference':'instrument zero in metres',
           'picking_reference':'instrument zero in metres'}

def source_with_uv():
    mesh=build_curtain_actor(curtain(),clip=30.).GetMapper().GetInput()
    points=vtk_to_numpy(mesh.GetPoints().GetData())
    uv=np.column_stack((points[:,0]/11.,-points[:,2]/10.))
    coords=numpy_to_vtk(uv,deep=True);coords.SetName('Texture coordinates')
    mesh.GetPointData().SetTCoords(coords)
    return mesh


def test_sloping_horizon_clips_below_and_preserves_values_uv_and_gaps():
    source=source_with_uv(); before=vtk_to_numpy(source.GetPoints().GetData()).copy()
    horizon=np.full(12,np.nan);horizon[:2]=[-2.,-4.];horizon[10:]=[-6.,-8.]
    result,report=clip_below_picking(source,horizon,**REFERENCE)
    assert report['uncut_faces']==0
    points=vtk_to_numpy(result.GetPoints().GetData())
    values=vtk_to_numpy(result.GetPointData().GetScalars())
    coords=vtk_to_numpy(result.GetPointData().GetTCoords())
    assert np.all((points[:,0]<=1.)|(points[:,0]>=10.))
    boundary=np.where(points[:,0]<=1.,-2.-2*points[:,0],-6.-2*(points[:,0]-10.))
    assert np.all(points[:,2]<=boundary+1e-6)
    np.testing.assert_allclose(values,points[:,0]+2*points[:,2],atol=1e-5)
    np.testing.assert_allclose(coords,np.column_stack((points[:,0]/11.,-points[:,2]/10.)),atol=1e-6)
    assert result.GetPointData().GetArray('Source trace index') is None
    np.testing.assert_array_equal(vtk_to_numpy(source.GetPoints().GetData()),before)
    assert source.GetPointData().GetArray('Source trace index') is not None


def test_missing_horizon_keeps_affected_existing_faces_uncut():
    source=source_with_uv();horizon=np.full(12,np.nan);horizon[:2]=[-2.,-4.]
    result,report=clip_below_picking(source,horizon,**REFERENCE)
    points=vtk_to_numpy(result.GetPoints().GetData())
    assert report['uncut_faces']==2
    assert np.any((points[:,0]>=10.) & (points[:,2]==0.))


def test_non_affine_or_missing_intermediate_trace_must_not_be_bridged():
    source=source_with_uv();ids=source.GetPointData().GetArray('Source trace index')
    ids.SetValue(1,2);ids.SetValue(3,2)
    horizon=np.full(12,np.nan);horizon[:3]=[-2.,0.,-4.]
    result,report=clip_below_picking(source,horizon,**REFERENCE)
    assert report['uncut_faces']==4 and result.GetNumberOfPolys()==4
    horizon[1]=np.nan
    result,report=clip_below_picking(source,horizon,**REFERENCE)
    assert report['uncut_faces']==4 and result.GetNumberOfPolys()==4


def test_empty_budget_and_cancellation_leave_source_unchanged():
    source=source_with_uv(); before=vtk_to_numpy(source.GetPoints().GetData()).copy()
    horizon=np.full(12,-100.)
    with pytest.raises(SceneError,match='No curtain faces remain'):
        clip_below_picking(source,horizon,**REFERENCE)
    with pytest.raises(SceneError,match='budget'):
        clip_below_picking(source,horizon,max_work_bytes=4096,**REFERENCE)
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        clip_below_picking(source,horizon,check=cancel,**REFERENCE)
    np.testing.assert_array_equal(vtk_to_numpy(source.GetPoints().GetData()),before)


def test_mismatched_vertical_references_are_rejected():
    with pytest.raises(SceneError,match='same explicit native vertical reference'):
        clip_below_picking(source_with_uv(),np.zeros(12),curtain_reference='datum A',picking_reference='datum B')
