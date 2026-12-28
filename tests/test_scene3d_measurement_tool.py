import os
import pytest

pytestmark=pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK not requested')


def test_interactive_points_require_matching_frame_and_undo_exaggeration():
    from vtkmodules.vtkRenderingCore import vtkRenderer
    from echodzpro.scene3d.measurement_tool import MeasurementTool
    class Interactor:
        def AddObserver(self,*args):return 7
        def RemoveObserver(self,x):self.removed=x
        def GetEventPosition(self):return (5,6)
        def GetRenderWindow(self):return self
        def Render(self):pass
    class Picker:
        def SetTolerance(self,x):pass
        def Pick(self,*args):return 1
        def GetActor(self):return self.actor
        def GetPickPosition(self):return self.point
    picker=Picker();interactor=Interactor();messages=[];renderer=vtkRenderer()
    good={'frame_id':'relative','vertical_reference':'relative plane','provenance':'constant velocity',
          'vertical_exaggeration':2.,'vertical_origin_m':0.}
    frames={'first':good,'second':dict(good,provenance='second source'),'bad':dict(good,frame_id='other'),
            'undocumented':dict(good,provenance='unknown')}
    tool=MeasurementTool(interactor,renderer,frames.get,messages.append,picker=picker)
    tool.set_enabled(True)
    picker.actor='first';picker.point=(0,0,0);tool._click(None,None)
    picker.actor='bad';picker.point=(3,4,24);tool._click(None,None)
    assert tool.last_measurement is None and 'different references' in messages[-1]
    picker.actor='undocumented';tool._click(None,None)
    assert tool.last_measurement is None and 'documented provenance' in messages[-1]
    picker.actor='second';tool._click(None,None)
    assert tool.last_measurement.distance_m==13 and tool.last_measurement.vertical_m==12
    assert 'Endpoint A: constant velocity' in tool.last_measurement.provenance and 'Endpoint B: second source' in tool.last_measurement.provenance
    assert tool.actor.GetVisibility() and tool.label.GetVisibility()
    result=tool.last_measurement
    tool.set_exaggeration(4.)
    assert tool.last_measurement is result and tool.line.GetPoint2()==pytest.approx((3,4,48))
    assert tool.actor.GetVisibility() and tool.label.GetVisibility() and result.distance_m==13
    picker.point=(1,1,1);tool._click(None,None);assert tool.first is not None
    tool.set_exaggeration(3.)
    assert tool.first is None and tool.last_measurement is result and 'cancelled' in messages[-1]
    assert tool.line.GetPoint2()==pytest.approx((3,4,36))
    good['vertical_exaggeration']=3.;frames['second']['vertical_exaggeration']=3.
    picker.point=(0,0,0);tool._click(None,None);picker.point=(6,8,0);tool._click(None,None)
    assert len(tool.measurements())==2 and tool.measurements()[0][0] is result
    assert tool.last_measurement.distance_m==10 and tool._previous[0][3].GetVisibility()
    tool.set_exaggeration(4.)
    assert tool._previous[0][2].GetPoint2()==pytest.approx((3,4,48))
    assert tool._previous[0][4].GetPosition()==pytest.approx((1.5,2,24))
    previous_actor=tool._previous[0][3]
    tool.clear(scene_changed=False)
    assert not tool.measurements() and not tool.actor.GetVisibility() and not renderer.HasViewProp(previous_actor)
    tool.close();assert interactor.removed==7


def test_measurement_rescales_about_explicit_origin():
    from vtkmodules.vtkRenderingCore import vtkRenderer
    from echodzpro.scene3d.measurement_tool import MeasurementTool
    from echodzpro.scene3d.measurement import measure_points
    class Interactor:
        def AddObserver(self,*args):return 1
        def RemoveObserver(self,*args):pass
    tool=MeasurementTool(Interactor(),vtkRenderer(),lambda actor:None,lambda message:None)
    tool.last_measurement=measure_points((0,0,10),(3,4,14),vertical_reference='relative',provenance='test')
    tool._display_origin=10.
    tool.set_exaggeration(3.)
    assert tool.line.GetPoint1()==pytest.approx((0,0,10)) and tool.line.GetPoint2()==pytest.approx((3,4,22))
    tool.close()

def test_measurements_roundtrip_restores_physical_coordinates():
    from vtkmodules.vtkRenderingCore import vtkRenderer
    from echodzpro.scene3d.measurement_tool import MeasurementTool
    from echodzpro.scene3d.geometry import SceneError
    class Interactor:
        def AddObserver(self,*args):return 1
        def RemoveObserver(self,*args):pass
    tool=MeasurementTool(Interactor(),vtkRenderer(),lambda _:None,lambda _:None)
    records=[dict(start=[0.,0.,10.],end=[3.,4.,22.],origin=10.,vertical_reference='relative',provenance='test'),
             dict(start=[0.,0.,0.],end=[6.,8.,0.],origin=0.,vertical_reference='relative',provenance='test')]
    tool.restore_measurements(records,2.)
    assert [r.distance_m for r,_ in tool.measurements()]==pytest.approx([13.,10.])
    assert tool._previous[0][2].GetPoint2()==pytest.approx([3.,4.,34.])
    tool.set_exaggeration(3.)
    assert tool._previous[0][2].GetPoint2()==pytest.approx([3.,4.,46.])
    before=tool.measurements()
    invalid=[dict(records[0],origin=float('nan'))]
    with pytest.raises(SceneError):tool.restore_measurements(invalid,2.)
    assert tool.measurements()==before
    tool.close()
