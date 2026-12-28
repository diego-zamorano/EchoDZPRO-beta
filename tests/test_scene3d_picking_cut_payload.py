from copy import deepcopy
from dataclasses import replace
import json
import numpy as np
import pytest

from echodzpro.picking.catalog import Pick
from echodzpro.scene3d.launch import _payload
from echodzpro.scene3d.picking_cut_payload import prepare_cut_pickings,validate_cut_pickings
from echodzpro.ui.palettes import RSD_DEFAULT,palette
from test_scene3d_picking_cut_values import make_entry
from test_scene3d_airborne_integration import airborne_entry


def scene(entry,**kwargs):
    return _payload([entry],{},entry.id,**kwargs)


def test_seismic_snapshot_is_complete_and_tied_to_original_and_processed():
    from echodzpro.processing import Stack
    e=make_entry('Seismics');e=replace(e,processing=Stack().add('Gain',2))
    payload=scene(e,curtain_options={e.id:(1500.,None,99.,False)})
    assert len(payload['curtains'])==2 and len(payload['cut_pickings'])==1
    snap=payload['cut_pickings'][0]
    assert snap['modality']=='Seismics' and snap['reference']==payload['curtains'][0]['vertical_reference']
    assert all(c['cut_view_token']==snap['view_token'] for c in payload['curtains'])
    assert snap['record_ids']==[11,20,33,47] and snap['horizons'][0]['z']==[-1.5,-3.,None,-6.]
    assert validate_cut_pickings(payload) is payload
    json.dumps(payload,allow_nan=False)


@pytest.mark.parametrize('modality',['Traditional','ClearVu','GPR','Airborne radar'])
def test_snapshot_follows_each_curtain_native_conversion(modality):
    if modality=='Airborne radar':
        e=airborne_entry();p=e.profile
        e=replace(e,catalog=e.catalog.edit(1,[(p.key_at(i),Pick.for_profile(p,v)) for i,v in enumerate([-10.,0.,10.,20.])]))
        payload=scene(e,radar_options={e.id:(.1,None,0.)},
                      airborne_timing={e.id:('add_header_delay','documented')})
        expected=[.5,-.5,-1.5,-2.5]
    elif modality=='GPR':
        e=make_entry(modality);payload=scene(e,radar_options={e.id:(.168,0.,1.)})
        expected=-.5*np.sqrt(np.array([1.68,3.36,np.nan,6.72])**2-1.)
    else:
        e=make_entry(modality);style=(RSD_DEFAULT,palette(RSD_DEFAULT,False).tolist(),None,0.,1.)
        payload=scene(e,sonar_options={e.id:style});expected=[-2.,-4.,np.nan,-8.]
    assert len(payload['cut_pickings'])==1
    snap=payload['cut_pickings'][0]
    np.testing.assert_allclose([np.nan if z is None else z for z in snap['horizons'][0]['z']],expected,equal_nan=True)
    assert snap['reference']==payload['curtains'][0]['vertical_reference']
    assert validate_cut_pickings(payload) is payload


def test_snapshot_rejects_ambiguous_variants_and_over_budget_without_partial_token():
    e=make_entry('Seismics');base=scene(e,curtain_options={e.id:(1500.,None,99.,False)})['curtains'][0]
    base.pop('cut_view_token',None);base.pop('cut_record_ids_sha256',None)
    other=deepcopy(base);other['velocity_m_s']=2000.;other['data_layer']='PROCESSED'
    snapshots,notices=prepare_cut_pickings([e],[base,other])
    assert not snapshots and 'different conversions' in notices[0]
    assert 'cut_view_token' not in base and 'cut_view_token' not in other
    snapshots,notices=prepare_cut_pickings([e],[base],max_samples=3)
    assert not snapshots and 'budget' in notices[0] and 'cut_view_token' not in base
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):prepare_cut_pickings([e],[base],check=cancel)
    from echodzpro.readers.io import Cancelled
    calls=[0]
    def cancel_during_hash():
        calls[0]+=1
        if calls[0]==3:raise Cancelled('cancelled during hash')
    with pytest.raises(Cancelled):prepare_cut_pickings([e],[base],check=cancel_during_hash)


def test_airborne_surface_snapshot_matches_reference_and_rejects_replacement():
    from echodzpro.airborne_surface import SurfaceReference
    e=airborne_entry();p=e.profile
    ref=SurfaceReference([p.key_at(i) for i in range(4)],[0.,10.,np.nan,30.])
    e=replace(e,catalog=e.catalog.edit(1,[(p.key_at(i),Pick.for_profile(p,v))
              for i,v in enumerate([-10.,0.,10.,20.])]),surface_reference=ref)
    timing={e.id:('add_header_delay','documented','surface_relative',ref,None)}
    payload=scene(e,radar_options={e.id:(.1,None,0.)},airborne_timing=timing)
    snapshot=payload['cut_pickings'][0];curtain=payload['curtains'][0]
    assert snapshot['reference']==curtain['vertical_reference'] and snapshot['conversion']['surface_sha256']
    np.testing.assert_allclose([np.nan if z is None else z for z in snapshot['horizons'][0]['z']],
                               [.5,.5,np.nan,.5],equal_nan=True)
    bad=deepcopy(payload);bad['cut_pickings'][0]['conversion']['surface_provenance']='different'
    with pytest.raises(ValueError,match='surface mismatch'):validate_cut_pickings(bad)
    stale=replace(e,surface_reference=None);copy=deepcopy(curtain);copy.pop('cut_view_token');copy.pop('cut_record_ids_sha256')
    snapshots,notices=prepare_cut_pickings([stale],[copy],airborne_timing=timing)
    assert not snapshots and 'surface reference is unavailable' in notices[0]
    other=SurfaceReference([p.key_at(i) for i in range(4)],[10.,10.,10.,10.])
    mismatch=scene(e,radar_options={e.id:(.1,None,0.)},
                   airborne_timing={e.id:('add_header_delay','documented','surface_relative',other,None)})
    assert mismatch['curtains'] and not mismatch['cut_pickings']
    assert 'surface reference is unavailable' in mismatch['description']


def test_transfer_budget_omits_entire_file_without_leaving_tokens():
    e=make_entry('Seismics');p=e.profile;c=e.catalog
    for _ in range(12):
        c=c.add();c=c.edit(c.active_id,[(p.key_at(0),Pick.for_profile(p,2.))])
    e=replace(e,catalog=c)
    # Make a valid curtain without relying on snapshot creation for the budget test.
    one=make_entry('Seismics')
    curtain=scene(one,curtain_options={one.id:(1500.,None,99.,False)})['curtains'][0]
    curtain.pop('cut_view_token',None);curtain.pop('cut_record_ids_sha256',None)
    snapshots,notices=prepare_cut_pickings([e],[curtain],max_bytes=1024)
    assert not snapshots and 'transfer budget' in notices[0] and 'cut_view_token' not in curtain


def test_snapshot_schema_rejects_tampering_and_nonfinite_values():
    e=make_entry('Seismics');payload=scene(e,curtain_options={e.id:(1500.,None,99.,False)})
    for field,value in [('reference','invented datum'),('view_token','0'*64),('trace_count',1)]:
        bad=deepcopy(payload);bad['cut_pickings'][0][field]=value
        with pytest.raises(ValueError):validate_cut_pickings(bad)
    bad=deepcopy(payload);bad['cut_pickings'][0]['horizons'][0]['z'][0]=float('nan')
    with pytest.raises(ValueError):validate_cut_pickings(bad)
    bad=deepcopy(payload);bad['curtains'][0]['velocity_m_s']=900.
    with pytest.raises(ValueError,match='conversion mismatch'):validate_cut_pickings(bad)
    bad=deepcopy(payload);bad['cut_pickings'][0]['record_ids'][0]=999
    with pytest.raises(ValueError,match='identity digest mismatch'):validate_cut_pickings(bad)
    from echodzpro.scene3d.picking_cut_payload import _record_ids_digest
    bad['cut_pickings'][0]['record_ids_sha256']=_record_ids_digest(bad['cut_pickings'][0]['record_ids'])
    with pytest.raises(ValueError,match='does not match its curtain'):validate_cut_pickings(bad)


def test_cut_check_is_correlated_and_fails_closed_on_stale_timing(monkeypatch):
    from types import SimpleNamespace
    from echodzpro.scene3d import launch
    class Socket:
        def __init__(self):self.messages=[];self.flushes=0
        def write(self,data):self.messages.append(data);return len(data)
        def flush(self):self.flushes+=1
    window=object();entries=('captured-entry',);state=(None,(entries,{},None),None,None,None)
    monkeypatch.setattr(launch,'_snapshot_state',lambda w:state)
    monkeypatch.setattr(launch,'_same_snapshot',lambda a,b:a is b)
    monkeypatch.setattr(launch,'_airborne_timing',lambda w,e:{'air':('stored_axis','captured')})
    socket=Socket();controller=SimpleNamespace(window=window,_snapshot_state=state,
        _cut_timing_state={'air':('stored_axis','captured')},ready=True,socket=socket)
    controller._cut_snapshot_current=lambda:launch.SceneProcess._cut_snapshot_current(controller)
    launch.SceneProcess._reply_cut_check(controller,'request_1')
    assert json.loads(socket.messages[-1])=={'type':'cut_check','value':{'id':'request_1','ok':True}}
    controller._cut_timing_state={'air':('add_header_delay','different')}
    launch.SceneProcess._reply_cut_check(controller,'request_2')
    assert json.loads(socket.messages[-1])=={'type':'cut_check','value':{'id':'request_2','ok':False}}
    before=len(socket.messages);launch.SceneProcess._reply_cut_check(controller,'bad\nrequest')
    assert len(socket.messages)==before
    controller.ready=False;launch.SceneProcess._reply_cut_check(controller,'request_3')
    assert json.loads(socket.messages[-1])['value']['ok'] is False
