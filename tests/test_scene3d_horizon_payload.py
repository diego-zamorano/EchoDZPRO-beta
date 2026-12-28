from types import SimpleNamespace
import copy
import numpy as np
import pytest
from echodzpro.domain.profile import Modality
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.horizon_payload import prepare_horizon


def test_payload_and_vtk_keep_missing_points_disconnected():
    source=object()
    profile=SimpleNamespace(source=source,modality=Modality.SEISMICS,shape=(3,5),
                            coordinates=SimpleNamespace(horizontal_valid=np.ones(5,dtype=bool)))
    values=np.array([10.,11.,np.nan,13.,14.])
    catalog=SimpleNamespace(profile=profile,project=lambda _: (values,None,None),
                            get=lambda _:SimpleNamespace(name='Bottom',color='#00ffff'))
    track=SimpleNamespace(source=source,positions=np.array([0,1,2,3,4]),
                          points=np.column_stack((np.arange(5),np.zeros(5),np.zeros(5))),segments=((0,5),))
    payload=prepare_horizon(catalog,1,track,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative')
    assert payload['segments']==[[0,2],[2,4]] and len(payload['vertices'])==4
    from echodzpro.scene3d.horizon_render import build_horizon_actor
    actor=build_horizon_actor(payload)
    assert actor.GetMapper().GetInput().GetNumberOfLines()==2
    invalid=copy.deepcopy(payload); invalid['segments']=[[0,8]]
    with pytest.raises(SceneError):build_horizon_actor(invalid)
