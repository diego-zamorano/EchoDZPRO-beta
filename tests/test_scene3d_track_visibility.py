import copy
import pytest
from echodzpro.scene3d.track_visibility import TrackVisibility


def record(key,recording=None,requested=True,frame_allowed=True):
    return dict(entry_id=key,recording_id=recording,requested=requested,frame_allowed=frame_allowed)


def test_exact_entry_matching_with_multiple_rsd_and_shared_sidevu():
    records=[record('a-trad','a'*64),record('a-side','a'*64),record('b-side','b'*64),record('seismic')]
    original=copy.deepcopy(records);ctl=TrackVisibility(records)
    # Both SideVu bands explicitly refer to the same representative entry.
    port=dict(entry_id='a-side',recording_id='a'*64,name='same.RSD',side='Port')
    starboard=dict(entry_id='a-side',recording_id='a'*64,name='same.RSD',side='Starboard')
    assert ctl.resolve_layer(port)==ctl.resolve_layer(starboard)=='a-side'
    assert ctl.resolve_layer(dict(entry_id='b-side',recording_id='b'*64,name='same.RSD'))=='b-side'
    assert ctl.resolve_layer(dict(entry_id='a-side',recording_id='b'*64)) is None
    assert ctl.resolve_layer(dict(name='same.RSD',recording_id='a'*64)) is None
    assert ctl.resolve_layer(dict(entry_id='missing',recording_id='a'*64)) is None
    assert ctl.resolve_layer(dict(entry_id='seismic',recording_id='a'*64)) is None
    assert ctl.resolve_layer(dict(entry_id='seismic'))=='seismic'
    assert records==original


def test_user_visibility_and_frame_gating_are_independent():
    ctl=TrackVisibility([record('a'),record('b')])
    state=ctl.set_frame_allowed('a',False)
    assert state.requested and not state.frame_allowed and not state.visible
    state=ctl.set_requested('a',True)
    assert state.requested and not state.visible
    assert ctl.set_frame_allowed('a',True).visible
    ctl.set_requested('a',False)
    ctl.set_frame_allowed('a',False)
    assert not ctl.set_frame_allowed('a',True).visible
    assert ctl.state('b').visible


def test_group_decisions_are_atomic_and_do_not_touch_curtains():
    ctl=TrackVisibility([record('a','a'*64),record('b','b'*64)])
    tracks={'a':True,'b':True};curtains={'a':True,'b':True}
    for state in ctl.set_requested_many(('a','b'),False):tracks[state.entry_id]=state.visible
    assert tracks=={'a':False,'b':False} and curtains=={'a':True,'b':True}
    before=ctl.states
    with pytest.raises(KeyError):ctl.set_requested_many(('a','missing'),True)
    assert ctl.states==before
    with pytest.raises(ValueError):ctl.set_frame_allowed_many((('a',True),('b','yes')))
    assert ctl.states==before
    for state in ctl.set_requested_many(('a','b'),True):tracks[state.entry_id]=state.visible
    for state in ctl.set_frame_allowed_many((('a',False),('b',True))):tracks[state.entry_id]=state.visible
    assert tracks=={'a':False,'b':True} and curtains=={'a':True,'b':True}


def test_rejects_ambiguous_or_implicit_states():
    with pytest.raises(ValueError,match='Duplicate'):TrackVisibility([record('x'),record('x')])
    with pytest.raises(ValueError):TrackVisibility([record('x',requested=1)])
    with pytest.raises(ValueError):TrackVisibility([record('')])
    ctl=TrackVisibility([record('x')])
    with pytest.raises(ValueError,match='Duplicate'):ctl.set_requested_many(('x','x'),False)
    with pytest.raises(ValueError):ctl.set_frame_allowed('x',None)
    assert ctl.state('x').visible
