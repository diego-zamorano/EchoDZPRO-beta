from types import SimpleNamespace
import json
import numpy as np
import pytest
from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.curtain_payload import prepare_curtain


def setup():
    source=SourceIdentity('a'*64,'test')
    data=np.ones((5,6)); data[2,2]=np.nan
    p=Profile(source=source,modality='Seismics',amplitudes=data,record_ids=np.arange(6),
              amplitude_unit='raw',sample_axes=[Axis('two_way_time',np.arange(5),'ms')])
    t=SimpleNamespace(source=source,name='synthetic',positions=np.arange(6),
                      points=np.column_stack((np.arange(6),np.zeros((6,2)))),segments=((0,6),))
    return p,t


def test_compact_payload_preserves_validity_and_original():
    p,t=setup()
    before=p.amplitudes.copy()
    result=prepare_curtain(p,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative')
    json.dumps(result,allow_nan=False)
    assert result['data_layer']=='ORIGINAL' and result['vertical_reference']=='relative'
    assert len(result['faces']) < 2*4*5
    assert all(0<=i<len(result['vertices']) for face in result['faces'] for i in face)
    np.testing.assert_equal(p.amplitudes,before)


def test_transfer_budget_and_cancellation():
    p,t=setup()
    with pytest.raises(SceneError,match='transfer budget'):
        prepare_curtain(p,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',max_bytes=1024)
    def stop(): raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        prepare_curtain(p,t,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative',check=stop)
