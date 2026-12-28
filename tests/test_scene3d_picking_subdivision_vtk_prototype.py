import numpy as np
import pytest

pytest.importorskip('vtkmodules')
from vtkmodules.util.numpy_support import numpy_to_vtk, vtk_to_numpy
from vtkmodules.vtkCommonDataModel import vtkImageData
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper, vtkTexture
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.picking_subdivision_vtk_prototype import (
    subdivide_vtk_below_picking,extract_vtk_picking_snapshot,rebuild_vtk_picking_mesh)
from echodzpro.scene3d.picking_clip_batch_prototype import clip_picking_batch
from test_scene3d_picking_clip_prototype import source_with_uv


def clip(mesh,picks,**kwargs):
    return subdivide_vtk_below_picking(mesh,picks,curtain_reference='z',picking_reference='z',**kwargs)


def test_vtk_roundtrip_preserves_uv_amplitude_discontinuities_and_texture_alpha():
    mesh=source_with_uv(); original=vtk_to_numpy(mesh.GetPoints().GetData()).copy()
    original_amp=vtk_to_numpy(mesh.GetPointData().GetScalars()).copy()
    original_uv=vtk_to_numpy(mesh.GetPointData().GetTCoords()).copy()
    rgba=np.array([[1,2,3,255],[9,8,7,0],[4,5,6,255],[7,8,9,0]],dtype=np.uint8)
    image=vtkImageData();image.SetDimensions(2,2,1);image.GetPointData().SetScalars(numpy_to_vtk(rgba,deep=True))
    texture=vtkTexture();texture.SetInputData(image)
    actor=vtkActor();mapper=vtkPolyDataMapper();mapper.SetInputData(mesh);actor.SetMapper(mapper);actor.SetTexture(texture)
    picks=np.full(12,np.nan);picks[:2]=[-2.,-4.];picks[10:]=[-6.,-8.]
    output,report=clip(mesh,picks)
    copy=vtkActor();copy_mapper=vtkPolyDataMapper();copy_mapper.SetInputData(output)
    copy.SetMapper(copy_mapper);copy.SetTexture(actor.GetTexture())
    points=vtk_to_numpy(output.GetPoints().GetData())
    assert output.GetPointData().GetArray('Source trace index') is None
    assert report['uncut_missing_strips']==0
    assert np.all((points[:,0]<=1.)|(points[:,0]>=10.))
    np.testing.assert_allclose(vtk_to_numpy(output.GetPointData().GetScalars()),points[:,0]+2*points[:,2],atol=1e-8)
    np.testing.assert_allclose(vtk_to_numpy(output.GetPointData().GetTCoords()),
                               np.column_stack((points[:,0]/11.,-points[:,2]/10.)),atol=1e-8)
    np.testing.assert_array_equal(vtk_to_numpy(copy.GetTexture().GetInput().GetPointData().GetScalars()),rgba)
    np.testing.assert_array_equal(vtk_to_numpy(mesh.GetPoints().GetData()),original)
    np.testing.assert_array_equal(vtk_to_numpy(mesh.GetPointData().GetScalars()),original_amp)
    np.testing.assert_array_equal(vtk_to_numpy(mesh.GetPointData().GetTCoords()),original_uv)
    # Mutating output cannot affect input.
    output.GetPoints().SetPoint(0,999.,999.,999.)
    np.testing.assert_array_equal(vtk_to_numpy(mesh.GetPoints().GetData()),original)


def test_missing_picks_preserve_unknown_triangles_and_report_them():
    mesh=source_with_uv();picks=np.full(12,np.nan);picks[:2]=[-2.,-4.]
    output,report=clip(mesh,picks)
    points=vtk_to_numpy(output.GetPoints().GetData())
    assert report['whole_faces_kept']>0 or report['uncut_missing_strips']>0
    assert np.any((points[:,0]>=10.)&np.isclose(points[:,2],0))


def test_untextured_curtain_roundtrips_without_inventing_uv():
    mesh=source_with_uv();mesh.GetPointData().SetTCoords(None)
    output,_=clip(mesh,np.full(12,-3.))
    assert output.GetPointData().GetTCoords() is None
    assert output.GetPointData().GetArray('Source trace index') is None
    assert output.GetNumberOfPolys()>0


def test_unexpected_attributes_are_rejected_instead_of_silently_lost():
    mesh=source_with_uv();extra=numpy_to_vtk(np.ones(mesh.GetNumberOfPoints()),deep=True)
    extra.SetName('unexpected');mesh.GetPointData().AddArray(extra)
    with pytest.raises(SceneError,match='additional point attributes'):
        clip(mesh,np.full(12,-3.))


def test_bad_references_budget_and_cancellation():
    mesh=source_with_uv();picks=np.full(12,-3.)
    with pytest.raises(SceneError,match='references'):
        subdivide_vtk_below_picking(mesh,picks,curtain_reference='a',picking_reference='b')
    with pytest.raises(SceneError,match='budget'):clip(mesh,picks,max_work_bytes=4096)
    with pytest.raises(RuntimeError,match='cancel'):
        clip(mesh,picks,check=lambda:(_ for _ in ()).throw(RuntimeError('cancel')))


def test_split_gui_numeric_qthread_gui_matches_single_phase(qtbot):
    from PySide6.QtCore import QThread
    mesh=source_with_uv();picks=np.full(12,np.nan);picks[:2]=[-2.,-4.];picks[10:]=[-6.,-8.]
    snapshot=extract_vtk_picking_snapshot(mesh,picks,key='entry-1',horizon='P1',
        curtain_reference='z',picking_reference='z')
    assert not snapshot.numeric.vertices.flags.writeable
    with pytest.raises(ValueError):snapshot.numeric.vertices.setflags(write=True)
    class NumericJob(QThread):
        def run(self):
            try:self.outcomes=clip_picking_batch([snapshot.numeric]);self.error=None
            except Exception as exc:self.error=exc
    job=NumericJob();job.start();qtbot.waitUntil(lambda:job.isFinished(),timeout=10000)
    assert job.error is None
    split=rebuild_vtk_picking_mesh(snapshot,job.outcomes[0])
    direct,_=clip(mesh,picks)
    for left,right in ((split.GetPoints().GetData(),direct.GetPoints().GetData()),
                       (split.GetPolys().GetConnectivityArray(),direct.GetPolys().GetConnectivityArray()),
                       (split.GetPointData().GetScalars(),direct.GetPointData().GetScalars()),
                       (split.GetPointData().GetTCoords(),direct.GetPointData().GetTCoords())):
        np.testing.assert_array_equal(vtk_to_numpy(left),vtk_to_numpy(right))
    other=extract_vtk_picking_snapshot(mesh,picks,key='entry-2',horizon='P1',
        curtain_reference='z',picking_reference='z')
    with pytest.raises(SceneError,match='does not match'):
        rebuild_vtk_picking_mesh(other,job.outcomes[0])
