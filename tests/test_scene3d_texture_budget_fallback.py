import json
import numpy as np
import pytest

from test_scene3d_adaptive_seismic_integration import fixture


@pytest.mark.parametrize('kind',['global','curtains'])
def test_transfer_budget_restores_uniform_mesh_without_source_rescan(monkeypatch,kind):
    from echodzpro.projects import Entry
    from echodzpro.scene3d.geometry import build_scene
    import echodzpro.scene3d.curtain_payload as preparation
    import echodzpro.scene3d.launch as launch
    import echodzpro.scene3d.seismic_curtain as seismic

    profile,_=fixture();before=profile.amplitudes.copy()
    entry=Entry.create('realistic synthetic','synthetic.txt',profile)
    entries=(entry,);refs={profile.source:None}
    track=build_scene(entries,refs,entry.id,max_points=50000).tracks[0]
    direct=preparation.prepare_curtain(profile,track,velocity_m_s=1500.,reference_z_m=0.,
        vertical_reference='Relative zero-time plane; not water level or a vertical datum',max_vertices=200)
    original_prepare=preparation.prepare_curtain
    def small_mesh(*args,**kwargs):
        kwargs['max_vertices']=200
        return original_prepare(*args,**kwargs)
    monkeypatch.setattr(preparation,'prepare_curtain',small_mesh)
    options={entry.id:(1500.,None,99.,True)}
    normal=launch._payload(entries,refs,entry.id,curtain_options=options)
    assert 'texture' in normal['curtains'][0]
    assert not np.array_equal(normal['curtains'][0]['trace_indices'],direct['trace_indices'])
    size=len(json.dumps(normal,allow_nan=False,separators=(',',':')).encode())
    if kind=='global':
        monkeypatch.setattr(launch,'MAX_PACKET',size-200)
    else:
        curtain_size=len(json.dumps(normal['curtains'][0],allow_nan=False,separators=(',',':')).encode())
        monkeypatch.setattr(launch,'MAX_CURTAIN_TRANSFER',curtain_size-200)
    calls=[];original_once=seismic._seismic_curtain_once
    def counted(*args,**kwargs):
        calls.append(1)
        return original_once(*args,**kwargs)
    monkeypatch.setattr(seismic,'_seismic_curtain_once',counted)
    limited=launch._payload(entries,refs,entry.id,curtain_options=options)
    out=limited['curtains'][0]
    assert len(calls)==2
    assert 'texture' not in out
    assert ('total 3D transfer budget' if kind=='global' else 'scene transfer budget') in out['texture_note']
    for key in ('vertices','faces','trace_indices'):
        np.testing.assert_array_equal(out[key],direct[key])
    np.testing.assert_array_equal(out['amplitudes'],-np.asarray(direct['amplitudes']))
    np.testing.assert_equal(profile.amplitudes,before)
