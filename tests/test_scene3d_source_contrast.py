from types import SimpleNamespace
import numpy as np
from echodzpro.domain import Axis, Profile, SourceIdentity, NativeCoordinates
from echodzpro.scene3d.curtain_payload import prepare_curtain


def test_contrast_is_per_source_not_per_decimated_mesh():
    source = SourceIdentity('b'*64, 'contrast')
    data = np.arange(24*12, dtype=float).reshape(24, 12) + 1
    track = SimpleNamespace(source=source, name='contrast', positions=np.arange(12),
        points=np.column_stack((np.arange(12), np.zeros((12, 2)))), segments=((0,12),))
    def make(values):
        return Profile(source=source, modality='Seismics', amplitudes=values,
            record_ids=np.arange(12), amplitude_unit='raw', coordinates=NativeCoordinates(np.arange(12),np.zeros(12),x_unit='m',y_unit='m'),
            sample_axes=[Axis('two_way_time',np.arange(24),'ms')])
    before = data.copy()
    fine = prepare_curtain(make(data), track, velocity_m_s=1500, reference_z_m=0,
                           vertical_reference='relative', max_vertices=120)
    coarse = prepare_curtain(make(data), track, velocity_m_s=1500, reference_z_m=0,
                             vertical_reference='relative', max_vertices=30)
    other = prepare_curtain(make(data*10), track, velocity_m_s=1500, reference_z_m=0,
                            vertical_reference='relative', max_vertices=30)
    assert fine['source_clip'] == coarse['source_clip']
    assert np.isclose(other['source_clip'], 10*coarse['source_clip'])
    np.testing.assert_array_equal(data, before)


def test_invalid_seismic_palette_payload_is_rejected():
    import pytest
    from echodzpro.scene3d.worker import validate_payload
    from test_scene3d_curtain_integration import scene_payload
    payload=scene_payload()
    curtain=payload['curtains'][0]
    curtain.update(palette_name='test',colors=[[0,0,0]]*256,display_levels=[0.,1.])
    validate_payload(payload)
    curtain['display_levels']=[1.,1.]
    with pytest.raises(ValueError,match='curtain provenance'):
        validate_payload(payload)

