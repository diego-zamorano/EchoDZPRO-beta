import numpy as np
import pytest
from echodzpro.picking.interpolation import guide,smooth_smart
from echodzpro.picking.catalog import Pick,Provenance
from test_rsd_picking import synthetic

def test_guides_preserve_anchors_and_do_not_overshoot():
    x=np.arange(11);knots=np.array([0,5,10]);values=np.array([1.,4.,2.])
    linear=guide(x,knots,values,'Linear')
    for mode in ('Smooth','Smoother'):
        curve=guide(x,knots,values,mode)
        assert np.allclose(curve[knots],values)
        assert np.all((curve[:6]>=1)&(curve[:6]<=4))
        assert np.all((curve[5:]>=2)&(curve[5:]<=4))
        assert not np.allclose(curve,linear)

def test_smart_smoothing_keeps_anchors_and_missing_picks():
    p=synthetic()
    picks=[Pick(2.0),Pick(2.5),Pick(2.0),None,Pick(3.0),Pick(2.5),Pick(3.0)]
    updates=tuple((p.key_at(i),value) for i,value in enumerate(picks))
    out=smooth_smart(p,updates,[(0,20),(2,20),(4,30),(6,30)],'Smoother')
    assert out[0]==updates[0] and out[2]==updates[2] and out[3][1] is None
    assert out[4]==updates[4] and out[6]==updates[6]
    assert out[1][1].provenance is Provenance.SMART
    assert 2.0 <= out[1][1].value < 2.5

def test_recorded_loading_is_cancellable_without_mutating_catalog():
    from echodzpro.picking import PickingCatalog
    from echodzpro.picking.rsd import recorded_bottom_updates
    from echodzpro.readers.io import CancellationToken,Cancelled
    catalog=PickingCatalog(synthetic())
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):recorded_bottom_updates(catalog,token=token)
    assert not catalog.get(1).picks

def test_seismic_smoothing_keeps_invalid_gaps_and_anchor_values():
    from echodzpro.domain import Axis,Profile,SourceIdentity
    samples=np.ones((21,7),dtype=float)
    p=Profile(source=SourceIdentity('b'*64,'bubbles:txt'),modality='Seismics',
              amplitudes=samples,record_ids=np.arange(7),amplitude_unit='counts',
              sample_axes=[Axis('two_way_time',np.arange(21.),'ms')])
    values=[4.,8.,4.,None,10.,6.,10.]
    updates=tuple((p.key_at(i),None if value is None else Pick.for_profile(p,value))
                  for i,value in enumerate(values))
    for mode in ('Smooth','Smoother'):
        result=smooth_smart(p,updates,[(0,4),(2,4),(4,10),(6,10)],mode)
        assert result[3][1] is None
        for i in (0,2,4,6):assert result[i][1]==updates[i][1]
        assert all(pick is None or 0<=pick.value<=20 for _,pick in result)
