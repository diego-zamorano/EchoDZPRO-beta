from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.domain.profile import Modality
from echodzpro.scene3d.horizons import seismic_horizon
from echodzpro.scene3d.geometry import SceneError


def test_horizon_preserves_missing_picks_between_decimated_positions():
    source=object()
    profile=SimpleNamespace(source=source,modality=Modality.SEISMICS,shape=(3,5),
                            coordinates=SimpleNamespace(horizontal_valid=np.ones(5,dtype=bool)))
    values=np.array([10.,11.,np.nan,13.,14.])
    catalog=SimpleNamespace(profile=profile,project=lambda _: (values,None,None),
                            get=lambda _:SimpleNamespace(name='Bottom',color='#00ffff'))
    track=SimpleNamespace(source=source,positions=np.array([0,2,4]),
                          points=np.array([[0.,0.,0.],[2.,0.,0.],[4.,0.,0.]]),segments=((0,3),))
    result=seismic_horizon(catalog,1,track,velocity_m_s=1500,reference_z_m=0,vertical_reference='relative')
    assert result.segments==((0,1),(2,3))
    assert result.vertices[0,2]==pytest.approx(-7.5)
    assert np.isnan(result.vertices[1]).all()
    assert not result.vertices.flags.writeable
    with pytest.raises(SceneError):
        seismic_horizon(catalog,1,track,velocity_m_s=0,reference_z_m=0,vertical_reference='relative')
