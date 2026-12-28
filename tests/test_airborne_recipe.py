import json
import numpy as np
import pytest

from echodzpro.airborne_recipe import AirborneMigration
from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.picking.catalog import Pick, PickingCatalog
from echodzpro.processing import Operation, Stack


def make_profile():
    time=np.arange(100,dtype=float)*2.+40.
    amp=np.broadcast_to(np.sin(time[:,None]/8.),(100,7)).copy()
    return Profile(source=SourceIdentity('a'*64,'air:test'),modality='Airborne radar',
        amplitudes=amp,record_ids=np.arange(7),amplitude_unit='counts',
        sample_axes=[Axis('two_way_time',time,'ns')],
        trace_axes=[Axis('distance',np.arange(7,dtype=float),'m')])


def make_recipe(p, missing=None):
    c=PickingCatalog(p)
    c=c.edit(1,[(p.key_at(j),Pick.for_profile(p,100.)) for j in range(p.shape[1]) if j != missing])
    return AirborneMigration.capture(c,1,.168,15.,3.,2.,0.,0)


def test_airborne_recipe_source_bound_roundtrip_and_migration(tmp_path):
    from echodzpro.radar_products import export_radar
    p=make_profile(); before=p.amplitudes.copy()
    recipe=make_recipe(p,missing=3)
    assert np.isnan(recipe.surface(p)[3])
    stack=Stack().add(Operation.AIRBORNE_MIGRATION,recipe)
    restored=Stack.load(json.loads(json.dumps(stack.dump(),allow_nan=False)))
    assert restored.radar_grid and not restored.spatial_grid
    restored.validate_profile(p)
    result=restored.evaluate(p.amplitudes,p.valid_mask,profile=p)
    assert np.isnan(result[:,3]).all()
    np.testing.assert_equal(p.amplitudes,before)
    with pytest.raises(ValueError,match='source-specific'):
        Stack().paste(restored)
    out=export_radar(p,tmp_path/'air.npz',stack=restored)
    with np.load(out) as archive:
        np.testing.assert_equal(archive['processed'],result)
        np.testing.assert_equal(archive['processed_valid'],np.isfinite(result))
        assert Stack.load(json.loads(archive['metadata_json'].item())['processing']).dump()==restored.dump()


def test_airborne_recipe_rejects_changed_profile_and_missing_picks():
    p=make_profile(); recipe=make_recipe(p)
    other=Profile(source=SourceIdentity('b'*64,'air:test'),modality=p.modality,
        amplitudes=p.amplitudes,record_ids=p.record_ids,amplitude_unit='counts',
        sample_axes=p.sample_axes,trace_axes=p.trace_axes)
    with pytest.raises(ValueError,match='does not match'):
        Stack().add(Operation.AIRBORNE_MIGRATION,recipe).validate_profile(other)
    with pytest.raises(ValueError,match='at least three'):
        AirborneMigration.capture(PickingCatalog(p),1,.168,15.,3.,2.,0.,0)

@pytest.mark.parametrize('suffix', ['.png','.txt','.sgy'])
def test_migrated_airborne_export_formats(tmp_path,suffix):
    from echodzpro.radar_products import export_radar
    p=make_profile(); stack=Stack().add(Operation.AIRBORNE_MIGRATION,make_recipe(p))
    kwargs={'levels':(-1.,1.)} if suffix=='.png' else {}
    out=export_radar(p,tmp_path/('migrated'+suffix),stack=stack,**kwargs)
    assert out.exists() and out.stat().st_size>0


def test_frozen_recipe_rejects_changed_navigation():
    p=make_profile(); recipe=make_recipe(p)
    changed=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,
        record_ids=p.record_ids,amplitude_unit='counts',sample_axes=p.sample_axes,
        trace_axes=[Axis('distance',np.arange(7,dtype=float)*2,'m')])
    with pytest.raises(ValueError,match='does not match'):
        recipe.validate(changed)
