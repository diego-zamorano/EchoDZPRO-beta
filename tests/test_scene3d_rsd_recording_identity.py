from types import SimpleNamespace
import copy
import pytest

from echodzpro.domain import SourceIdentity
from echodzpro.domain.profile import Modality
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.launch import _inputs, _all_side_inputs
from echodzpro.scene3d.rsd_recording_identity import select_rsd_modes, validate_rsd_recording_links


def track(entry,recording,mode,active=False):
    return dict(entry_id=entry,recording_id=recording,modality=mode,active=active)


@pytest.mark.parametrize('active', ['Traditional','ClearVu','SideVu','Seismics'])
def test_modes_follow_active_channel_and_other_recordings_default_to_traditional(active):
    one,two='a'*64,'b'*64
    tracks=[track(f'{r}-{m}',r,m,active=(r==one and m==active))
            for r in (one,two) for m in ('Traditional','ClearVu','SideVu')]
    if active=='Seismics':tracks.append(dict(entry_id='seismic',modality='Seismics',active=True))
    modes,missing=select_rsd_modes(tracks)
    assert modes=={one:('Traditional' if active=='Seismics' else active),two:'Traditional'}
    assert missing==()


def test_missing_traditional_is_reported_with_safe_preference():
    modes,missing=select_rsd_modes([track('a','a'*64,'ClearVu'),track('b','b'*64,'SideVu')])
    assert modes=={'a'*64:'ClearVu','b'*64:'SideVu'}
    assert set(missing)=={('a'*64,'ClearVu'),('b'*64,'SideVu')}


def test_identity_is_verified_per_layer_and_recording_not_filename():
    a,b='a'*64,'b'*64
    scene={'tracks':[track('a-trad',a,'Traditional'),track('a-side',a,'SideVu'),
                     track('b-trad',b,'Traditional'),track('b-side',b,'SideVu')],
           'curtains':[dict(entry_id='a-trad',recording_id=a,modality='Traditional')],
           'horizons':[],
           'sidevu':[dict(entry_id='a-side',recording_id=a,side='Port'),
                     dict(entry_id='a-side',recording_id=a,side='Starboard'),
                     dict(entry_id='b-side',recording_id=b,side='Port')],
           'rsd_modes':{a:'Traditional',b:'Traditional'}}
    validate_rsd_recording_links(scene)
    broken=copy.deepcopy(scene);broken['sidevu'][0]['entry_id']='b-side'
    with pytest.raises(SceneError,match='SideVu band'):validate_rsd_recording_links(broken)
    broken=copy.deepcopy(scene);broken['curtains'][0]['recording_id']=b
    with pytest.raises(SceneError,match='RSD layer'):validate_rsd_recording_links(broken)
    broken=copy.deepcopy(scene);broken['rsd_modes'][a]='ClearVu'
    with pytest.raises(SceneError,match='not available'):validate_rsd_recording_links(broken)


def test_input_selection_deduplicates_side_navigation_but_keeps_both_acoustic_sides():
    def entry(name,digest,modality,stream):
        return SimpleNamespace(id=name,profile=SimpleNamespace(modality=modality,
                                  source=SourceIdentity(digest,stream)))
    entries=[entry('a-trad','a'*64,Modality.TRADITIONAL,'trad'),
             entry('a-port','a'*64,Modality.SIDEVU,'port'),
             entry('a-star','a'*64,Modality.SIDEVU,'star'),
             entry('b-clear','b'*64,Modality.CLEARVU,'clear'),
             entry('b-port','b'*64,Modality.SIDEVU,'port'),
             entry('b-star','b'*64,Modality.SIDEVU,'star')]
    w=SimpleNamespace(session=SimpleNamespace(active=entries[2],entries=entries),
                      track_plot=SimpleNamespace(source_reference=lambda p:'EPSG:4326'))
    selected,refs,active=_inputs(w)
    assert [e.id for e in selected]==['a-trad','a-star','b-clear','b-port']
    sides,side_refs,side_active=_all_side_inputs(w)
    assert [e.id for e in sides]==['a-port','a-star','b-port','b-star']
    assert active==side_active=='a-star' and len(side_refs)==4
    # An explicit opposite side wins the representative choice, but the
    # active track stays present for the 2D/3D live cursor and active state.
    selected,_,active=_inputs(w,side_entry_id='a-port')
    assert [e.id for e in selected]==['a-trad','a-port','a-star','b-clear','b-port']
    assert active=='a-star'
