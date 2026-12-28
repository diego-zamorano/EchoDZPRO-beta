import numpy as np
import pytest
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.curtains import build_curtain


def test_curtain_preserves_navigation_and_amplitude_gaps():
    xy=np.column_stack((np.arange(5.),np.zeros(5)))
    z=np.broadcast_to(-np.arange(3.)[:,None],(3,5)).copy()
    a=np.ones((3,5)); a[1,1]=np.nan
    c=build_curtain(xy,z,a,[(0,3),(3,5)],vertical_reference='relative to acquisition plane')
    assert len(c.faces)==4
    assert all(not (np.any(face%5<3) and np.any(face%5>=3)) for face in c.faces)
    assert not c.vertices.flags.writeable
    assert np.isnan(a[1,1]) and c.vertical_reference.startswith('relative')


def test_curtain_requires_reference_and_resource_budget():
    xy=np.zeros((2,2)); z=np.zeros((2,2)); a=z.copy()
    with pytest.raises(SceneError,match='vertical reference'):
        build_curtain(xy,z,a,[(0,2)],vertical_reference='')
    with pytest.raises(SceneError,match='budget'):
        build_curtain(xy,z,a,[(0,2)],vertical_reference='relative',max_work_bytes=1)
    with pytest.raises(SceneError,match='segment'):
        build_curtain(xy,z,a,[(0,3)],vertical_reference='relative')
