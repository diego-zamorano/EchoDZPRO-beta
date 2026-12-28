import numpy as np
import pytest

from echodzpro.scene3d.adaptive_navigation_prototype import select_navigation
from echodzpro.scene3d.geometry import SceneError


def independent_max(positions,xy,result):
    worst=0.
    for start,end in result.segments:
        chosen=result.indices[start:end]
        for left,right in zip(chosen[:-1],chosen[1:]):
            for i in range(left+1,right):
                t=(int(positions[i])-int(positions[left]))/(int(positions[right])-int(positions[left]))
                predicted=xy[left]*(1-t)+xy[right]*t
                worst=max(worst,float(np.linalg.norm(xy[i]-predicted)))
    return worst


def test_curved_track_certifies_all_original_positions():
    pos=np.arange(101);xy=np.column_stack((pos/10,(pos/20)**2))
    result=select_navigation(pos,xy,((0,len(pos)),),max_columns=30,tolerance_m=.06)
    assert result.tolerance_met and len(result.indices)<30
    assert result.max_error_m==pytest.approx(independent_max(pos,xy,result),abs=1e-12)
    assert result.max_error_m<=.06


def test_variable_speed_is_not_mistaken_for_straight_index_mapping():
    pos=np.arange(5);xy=np.array([[0.,0.],[.1,0.],[.2,0.],[.3,0.],[4.,0.]])
    coarse=select_navigation(pos,xy,((0,5),),max_columns=2,tolerance_m=.1)
    assert not coarse.tolerance_met and coarse.max_error_m==pytest.approx(2.7)
    refined=select_navigation(pos,xy,((0,5),),max_columns=5,tolerance_m=.1)
    assert refined.tolerance_met and 3 in refined.indices
    assert refined.max_error_m==pytest.approx(independent_max(pos,xy,refined))


def test_segments_never_bridge_a_gap_and_singletons_are_omitted():
    pos=np.array([0,1,2,10,11,12,90]);xy=np.column_stack((pos,pos*0.))
    result=select_navigation(pos,xy,((0,3),(3,6),(6,7)),max_columns=4,tolerance_m=0.)
    assert result.indices.tolist()==[0,2,3,5]
    assert result.segments==((0,2),(2,4))
    assert result.tolerance_met and result.max_error_m==0
    with pytest.raises(SceneError,match='endpoint budget'):
        select_navigation(pos,xy,((0,3),(3,6)),max_columns=3,tolerance_m=0.)


def test_budget_reports_real_error_and_never_claims_tolerance():
    pos=np.arange(100);xy=np.column_stack((pos,np.sin(pos/4)*10))
    result=select_navigation(pos,xy,((0,100),),max_columns=4,tolerance_m=.01)
    assert len(result.indices)==4 and not result.tolerance_met
    assert result.max_error_m==pytest.approx(independent_max(pos,xy,result),abs=1e-12)
    with pytest.raises(SceneError,match='work budget'):
        select_navigation(pos,xy,((0,100),),max_columns=4,tolerance_m=.01,max_evaluations=2)


def test_cancellation_and_invalid_geometry_are_explicit():
    pos=np.arange(20000);xy=np.column_stack((pos,np.sin(pos)))
    calls=[]
    def cancelled():
        calls.append(1)
        if len(calls)>2:raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        select_navigation(pos,xy,((0,len(pos)),),max_columns=10,tolerance_m=.1,check=cancelled)
    with pytest.raises(SceneError,match='increasing'):
        select_navigation(np.array([2,1],dtype=np.uint64),np.zeros((2,2)),((0,2),),max_columns=2,tolerance_m=0.)
    with pytest.raises(SceneError,match='segments'):
        select_navigation(np.arange(3),np.zeros((3,2)),((0,2),(1,3)),max_columns=4,tolerance_m=0.)
