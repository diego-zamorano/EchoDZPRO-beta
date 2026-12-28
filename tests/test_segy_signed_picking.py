import numpy as np
import pytest
from echodzpro.domain import Profile, SourceIdentity, Axis
from echodzpro.picking.catalog import PickingCatalog, Pick
from echodzpro.picking.files import save_picking, load_picking
from echodzpro.picking.unified import native_pick


def profile(stream='segy:section', modality='Seismics'):
    return Profile(source=SourceIdentity('a'*64,stream),modality=modality,
        amplitudes=np.ones((5,2)),record_ids=[1,2],amplitude_unit='raw',
        sample_axes=[Axis('two_way_time',[-2,-1,0,1,2],'ms')],
        **({'segy_delays_ms':[-2,-2], 'segy_native_samples':5} if stream=='segy:section' else {}))


def test_negative_segy_picking_roundtrip(tmp_path):
    p=profile(); cat=PickingCatalog(p)
    key,pick=native_pick(p,0,0)
    assert pick.value == -2
    cat=cat.edit(1,[(key,pick)])
    path=tmp_path/'test.epick';save_picking(cat,path)
    assert load_picking(p,path).get(1).picks[key].value == -2


def test_other_seismic_and_radar_do_not_accept_negative_time():
    with pytest.raises(ValueError):PickingCatalog(profile('bubbles:txt'))
    with pytest.raises(ValueError):PickingCatalog(profile('gpr:txt','GPR'))
    with pytest.raises(ValueError):Pick(-1)
