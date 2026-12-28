from types import SimpleNamespace
import pytest

from echodzpro.scene3d import launch


def test_switching_active_profile_preserves_known_levels_and_detects_changes(monkeypatch):
    profile=object();processing=object();entry=SimpleNamespace(id='one',profile=profile,processing=processing)
    other=SimpleNamespace(id='other',profile=object(),processing=object())
    window=SimpleNamespace(session=SimpleNamespace(active=entry),plot=SimpleNamespace(profile=profile))
    style=['palette',False,0.,1.,True,(-10.,10.)]
    def options(window,entries):
        active=window.session.active is entry and window.plot.profile is profile
        return {'one':(1500.,None,99.,False,1800.,(*style[:5],style[5] if active else None))}
    monkeypatch.setattr(launch,'_curtain_options',options)
    initial=launch._snapshot_curtain_options(window,[entry,other])
    window.session.active=other;window.plot.profile=other.profile
    inactive=launch._snapshot_curtain_options(window,[entry,other])
    assert inactive==initial
    window.session.active=entry;window.plot.profile=profile
    style[5]=(-11.,11.)
    assert launch._snapshot_curtain_options(window,[entry,other])!=initial
    style[5]=(-10.,10.);style[0]='different palette'
    assert launch._snapshot_curtain_options(window,[entry,other])!=initial


def test_known_levels_are_not_reused_for_other_profile_processing_or_style(monkeypatch):
    profile=object();processing=object();entry=SimpleNamespace(id='one',profile=profile,processing=processing)
    other=SimpleNamespace(id='other',profile=object(),processing=object())
    window=SimpleNamespace(session=SimpleNamespace(active=entry),plot=SimpleNamespace(profile=profile))
    style=['palette',False,0.,1.,True,(-10.,10.)]
    def options(window,entries):
        active=window.session.active is entry and window.plot.profile is entry.profile
        return {'one':(1500.,None,99.,False,1800.,(*style[:5],style[5] if active else None))}
    monkeypatch.setattr(launch,'_curtain_options',options)
    for change in ('profile','processing','style'):
        entry.profile=profile;entry.processing=processing;style[0]='palette'
        window.session.active=entry;window.plot.profile=profile
        launch._snapshot_curtain_options(window,[entry])
        window.session.active=other;window.plot.profile=other.profile
        if change=='profile':entry.profile=object()
        elif change=='processing':entry.processing=object()
        else:style[0]='different'
        assert launch._snapshot_curtain_options(window,[entry])['one'][5][5] is None


def test_removed_profile_is_released_by_next_snapshot(monkeypatch):
    import weakref
    import gc
    class Profile:pass
    profile=Profile();ref=weakref.ref(profile)
    entry=SimpleNamespace(id='one',profile=profile,processing=object())
    window=SimpleNamespace(session=SimpleNamespace(active=entry),plot=SimpleNamespace(profile=profile))
    monkeypatch.setattr(launch,'_curtain_options',lambda window,entries: {
        e.id:(1500.,None,99.,False,1800.,('palette',False,0.,1.,True,(-1.,1.))) for e in entries})
    launch._snapshot_curtain_options(window,[entry]);assert ref() is not None
    window.session.active=None;window.plot.profile=None
    launch._snapshot_curtain_options(window,[])
    del entry,profile
    gc.collect();assert ref() is None


def test_cleanup_of_replaced_controller_does_not_clear_new_scene_cache(qtbot):
    from echodzpro.ui.main import MainWindow
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda obj:setattr(obj,'_dirty',False))
    old=launch.SceneProcess(window);candidate=launch.SceneProcess(window)
    window._scene3d_process=candidate
    marker=object();window._scene3d_level_cache={'profile':marker}
    old._cleanup()
    assert window._scene3d_level_cache=={'profile':marker}
    candidate._cleanup()
    assert window._scene3d_level_cache=={}


def test_reopening_scene_requires_refresh_when_airborne_timing_changes(monkeypatch):
    import echodzpro.scene3d.processing_sync as sync
    messages=[]
    bar=SimpleNamespace(showMessage=lambda message,*args:messages.append(message))
    window=SimpleNamespace(statusBar=lambda:bar)
    entries=(object(),)
    snapshot=(object(),(entries,{},None))
    controller=SimpleNamespace(window=window,_snapshot_state=snapshot,
        _processing_update_snapshot=None,_recorded_add_snapshot=None,
        _cut_timing_state={'air':('stored_axis','old')})
    monkeypatch.setattr(launch,'_snapshot_state',lambda window:snapshot)
    monkeypatch.setattr(launch,'_airborne_timing',lambda window,entries:{'air':('add_header_delay','new')})
    monkeypatch.setattr(sync,'changed_processing',lambda *args:pytest.fail('must not update processing'))
    launch.SceneProcess._update_processing_on_open(controller)
    assert messages and 'Airborne timing changed' in messages[0]
