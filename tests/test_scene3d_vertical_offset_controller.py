import numpy as np
import pytest

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.vertical_offset_controller import VerticalOffsetController


class Actor:
    def __init__(self,z=0.,scale=1.):
        self.pos=(0.,0.,z);self.scale=(1.,1.,scale);self.fail=False
    def GetPosition(self):return self.pos
    def GetScale(self):return self.scale
    def GetOrigin(self):return (0.,0.,0.)
    def GetOrientation(self):return (0.,0.,0.)
    def GetUserMatrix(self):return None
    def GetUserTransform(self):return None
    def SetScale(self,*value):self.scale=value
    def SetPosition(self,*value):
        if self.fail:
            self.fail=False
            raise RuntimeError('simulated actor failure')
        self.pos=value


def test_variants_and_new_processed_actor_preserve_offset_and_exaggeration():
    controller=VerticalOffsetController();original=Actor(7.);processed=Actor(7.);other=Actor(-2.)
    controller.register('one',original,base_z_m=7.)
    controller.register('one',processed,base_z_m=7.)
    controller.register('two',other,base_z_m=-2.)
    controller.set_offset('one',-3.)
    assert original.pos[2]==processed.pos[2]==4. and other.pos[2]==-2.
    controller.set_exaggeration(2.)
    assert original.pos[2]==processed.pos[2]==8. and other.pos[2]==-4.
    replacement=Actor(14.,2.)
    controller.register('one',replacement,base_z_m=7.)
    assert replacement.pos[2]==8.
    controller.set_offset('one',0.)
    assert original.pos[2]==processed.pos[2]==replacement.pos[2]==14.
    controller.set_exaggeration(.5)
    assert original.pos[2]==3.5 and other.pos[2]==-1.


def test_failed_update_rolls_back_all_actor_transforms_and_controller_state():
    controller=VerticalOffsetController();first=Actor();second=Actor()
    controller.register('one',first,base_z_m=0.)
    controller.register('one',second,base_z_m=0.)
    second.fail=True
    with pytest.raises(RuntimeError):controller.set_offset('one',3.)
    assert first.pos==second.pos==(0.,0.,0.) and controller.offset('one')==0.
    assert first.scale==second.scale==(1.,1.,1.)
    controller.set_offset('one',3.)
    assert first.pos[2]==second.pos[2]==3.


def test_explicit_rebase_is_atomic_and_preserves_individual_offset():
    controller=VerticalOffsetController();first=Actor();second=Actor()
    controller.register('one',first,base_z_m=0.);controller.register('one',second,base_z_m=0.)
    controller.set_offset('one',2.)
    with pytest.raises(SceneError,match='every profile actor'):
        controller.rebase('one',[(first,10.)])
    assert first.pos[2]==second.pos[2]==2.
    second.fail=True
    with pytest.raises(RuntimeError):controller.rebase('one',[(first,10.),(second,10.)])
    assert first.pos[2]==second.pos[2]==2.
    controller.rebase('one',[(first,10.),(second,10.)])
    controller.set_exaggeration(2.)
    assert first.pos[2]==second.pos[2]==24.
    controller.set_offset('one',0.)
    assert first.pos[2]==second.pos[2]==20.


def test_rejects_outside_transform_and_bad_input_without_mutation():
    controller=VerticalOffsetController();a=Actor();b=Actor()
    controller.register('one',a,base_z_m=0.);controller.register('one',b,base_z_m=0.)
    b.SetPosition(0.,0.,10.)
    with pytest.raises(SceneError,match='outside'):controller.set_offset('one',4.)
    assert a.pos==(0.,0.,0.) and b.pos==(0.,0.,10.) and controller.offset('one')==0.
    b.SetPosition(0.,0.,0.)
    with pytest.raises(SceneError):controller.set_offset('one',float('nan'))
    with pytest.raises(SceneError):controller.set_exaggeration(float('inf'))
    with pytest.raises(SceneError):controller.register('one',Actor(),base_z_m='invalid')
    assert a.pos==(0.,0.,0.) and controller.offset('one')==0.


def test_real_vtk_geometry_is_unchanged_and_translation_reversible():
    pytest.importorskip('vtkmodules')
    from vtkmodules.vtkCommonCore import vtkPoints
    from vtkmodules.vtkCommonDataModel import vtkPolyData
    from vtkmodules.vtkRenderingCore import vtkActor,vtkPolyDataMapper
    points=vtkPoints();points.InsertNextPoint(1.,2.,-5.);data=vtkPolyData();data.SetPoints(points)
    mapper=vtkPolyDataMapper();mapper.SetInputData(data);actor=vtkActor();actor.SetMapper(mapper)
    before=np.array(data.GetPoint(0));controller=VerticalOffsetController()
    controller.register('profile',actor,base_z_m=0.)
    controller.set_offset('profile',4.);controller.set_exaggeration(2.)
    world=actor.GetMatrix().MultiplyPoint((*data.GetPoint(0),1.))
    assert world[:3]==(1.,2.,-2.)
    controller.set_offset('profile',0.);controller.set_exaggeration(1.)
    assert actor.GetMatrix().MultiplyPoint((*data.GetPoint(0),1.))[:3]==tuple(before)
    np.testing.assert_array_equal(data.GetPoint(0),before)
