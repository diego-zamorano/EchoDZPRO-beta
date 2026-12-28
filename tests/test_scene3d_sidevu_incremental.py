from copy import deepcopy
import pytest

from echodzpro.scene3d.sidevu_incremental import select_incremental_sidevu


def scenes():
    track=dict(entry_id='a', modality='SideVu', points=[[0.,0.,0.],[1.,0.,0.]],
               positions=[3,4], segments=[[0,2]])
    current=dict(local_crs='local',origin_lon=1.,origin_lat=2.,local_origin_xy=None,tracks=[track])
    incoming=deepcopy(current)
    incoming['sidevu']=[dict(entry_id='a',side='Port',points=[[1.,2.,0.]]),
                        dict(entry_id='a',side='Starboard',points=[[2.,3.,0.]])]
    return current,incoming


def test_valid_pair_keeps_input_and_existing_budget_unchanged():
    current,incoming=scenes();before=deepcopy((current,incoming))
    result=select_incremental_sidevu(current,incoming,'a',existing_points=1,max_points=3)
    assert [item['side'] for item in result]==['Port','Starboard']
    assert (current,incoming)==before


@pytest.mark.parametrize('change', ['frame','position','points','segments','identity','side','duplicate','budget'])
def test_incompatible_addition_is_rejected_without_mutating_payloads(change):
    current,incoming=scenes()
    kwargs={}
    if change=='frame':incoming['origin_lon']=3.
    elif change=='position':incoming['tracks'][0]['positions'][1]=5
    elif change=='points':incoming['tracks'][0]['points'][1][0]=3.
    elif change=='segments':incoming['tracks'][0]['segments']=[[0,1],[1,2]]
    elif change=='identity':incoming['sidevu'][0]['entry_id']='b'
    elif change=='side':incoming['sidevu'][0]['side']='other'
    elif change=='duplicate':incoming['sidevu'][1]['side']='Port'
    else:kwargs={'existing_points':2,'max_points':3}
    before=deepcopy((current,incoming))
    with pytest.raises(ValueError):select_incremental_sidevu(current,incoming,'a',**kwargs)
    assert (current,incoming)==before


def test_existing_side_is_not_silently_replaced_and_track_id_must_be_unique():
    current,incoming=scenes()
    with pytest.raises(ValueError,match='already present'):
        select_incremental_sidevu(current,incoming,'a',existing_keys={('a','Port')})
    current['tracks'].append(deepcopy(current['tracks'][0]))
    with pytest.raises(ValueError,match='ambiguous'):
        select_incremental_sidevu(current,incoming,'a')
