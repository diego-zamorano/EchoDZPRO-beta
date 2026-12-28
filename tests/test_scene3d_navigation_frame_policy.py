import pytest

from echodzpro.scene3d.navigation_frame_policy import navigation_frame_policy
from echodzpro.scene3d.track_visibility import TrackVisibility


def decide(groups=(), **kwargs):
    return navigation_frame_policy(entry_id='specific-entry',visible_groups=groups,**kwargs)


def placement(datum='EGM2008',height=123.,source='user survey'):
    return {'datum':datum,'height_m':height,'provenance':source}


def test_relative_seismic_and_empty_scene_are_explicitly_relative():
    for groups in ((),('Navigation','Seismic curtains','Horizons'),('Basemap',)):
        result=decide(groups)
        assert result.allowed and result.pickable and result.frame=='relative-scene'
        assert 'not an elevation' in result.notice


@pytest.mark.parametrize('groups',[
    ('Sonar acoustic range','SideVu plan'),('SideVu plan',),
    ('Radar instrument-relative',),('Airborne instrument-relative',),
    ('Radar curtains',),('Recorded bottom (relative)',),
    ('Seismic curtains','Sonar acoustic range'),
])
def test_unplaced_sonar_sidevu_and_radar_tracks_are_symbolic_and_not_pickable(groups):
    result=decide(groups)
    assert result.allowed and not result.pickable and result.frame=='horizontal-only'
    assert 'arbitrary plane' in result.notice and 'no common height' in result.notice


def test_terrain_needs_documented_matching_datum_and_height():
    groups=('Terrain','Seismic curtains')
    assert not decide(groups,terrain_datum='EGM2008').allowed
    assert not decide(groups,placement=placement(),terrain_datum=None).allowed
    assert not decide(groups,placement=placement(),terrain_datum='WGS84 ellipsoid').allowed
    assert not decide(groups,placement=placement('Unknown vertical datum'),terrain_datum='Unknown vertical datum').allowed
    assert not decide(groups,placement=placement('relative'),terrain_datum='relative').allowed
    assert not decide(groups,placement=placement(height=float('nan')),terrain_datum='EGM2008').allowed
    assert not decide(groups,placement=placement(source=''),terrain_datum='EGM2008').allowed
    ok=decide(groups,placement=placement(),terrain_datum='egm2008')
    assert ok.allowed and ok.pickable and ok.frame=='documented-placement'
    assert 'individual platform heights are not inferred' in ok.notice


def test_water_and_all_placed_surfaces_require_same_documented_datum():
    groups=('Terrain','Water level','Airborne terrain-aligned','Placed RSD bottom')
    kwargs=dict(placement=placement(),terrain_datum='EGM2008',water_datum='EGM2008',
                placed_layer_datums={'Airborne terrain-aligned':['EGM2008'],
                                     'Placed RSD bottom':['EGM2008','EGM2008']})
    assert decide(groups,**kwargs).allowed
    assert not decide(groups,**{**kwargs,'water_datum':None}).allowed
    assert not decide(groups,**{**kwargs,'water_datum':'ellipsoid'}).allowed
    assert not decide(groups,**{**kwargs,'placed_layer_datums':{'Airborne terrain-aligned':['EGM2008']}}).allowed
    assert not decide(groups,**{**kwargs,'placed_layer_datums':{
        'Airborne terrain-aligned':['EGM2008'],'Placed RSD bottom':['EGM2008','other']}}).allowed


def test_absolute_terrain_must_not_silently_promote_unplaced_sidevu_or_sonar():
    groups=('Terrain','SideVu plan','Sonar acoustic range')
    base=dict(placement=placement(),terrain_datum='EGM2008')
    assert not decide(groups,**base).allowed
    assert not decide(groups,**base,placed_layer_datums={'SideVu plan':['EGM2008']}).allowed
    assert not decide(groups,**base,placed_layer_datums={'SideVu plan':['EGM2008'],
                                                         'Sonar acoustic range':['EGM2008']}).allowed
    assert decide(('Terrain','SideVu plan'),**base,placed_layer_datums={'SideVu plan':['EGM2008']}).allowed
    assert not decide(('Terrain','Basemap'),**base).allowed
    assert not decide(('Sonar acoustic range',),placement=placement()).allowed
    assert not decide(('SideVu plan',),placement=placement()).allowed


def test_legacy_identity_is_exact_and_unknown_groups_are_not_assumed_safe():
    assert not navigation_frame_policy(entry_id=None,visible_groups=()).allowed
    assert not navigation_frame_policy(entry_id='',visible_groups=()).allowed
    assert not decide(('Unrecognized future layer',)).allowed
    with pytest.raises(ValueError):decide('Terrain')
    ctl=TrackVisibility([dict(entry_id='legacy-id',recording_id=None,requested=True,frame_allowed=True)])
    assert ctl.resolve_layer({'entry_id':'legacy-id'})=='legacy-id'
    assert ctl.resolve_layer({'name':'same.rsd'}) is None
    assert ctl.resolve_layer({'entry_id':'legacy-id','recording_id':'a'*64}) is None


def test_preference_survives_frame_changes_without_altering_other_tracks():
    records=[dict(entry_id=k,recording_id=None,requested=True,frame_allowed=True) for k in ('a','b')]
    ctl=TrackVisibility(records)
    ctl.set_requested('a',False)
    blocked=navigation_frame_policy(entry_id='a',visible_groups=('Terrain',),terrain_datum=None)
    ctl.set_frame_allowed('a',blocked.allowed)
    restored=navigation_frame_policy(entry_id='a',visible_groups=('Seismic curtains',))
    state=ctl.set_frame_allowed('a',restored.allowed)
    assert not state.visible and not state.requested and ctl.state('b').visible
    state=ctl.set_requested('a',True)
    assert state.visible and state.frame_allowed
