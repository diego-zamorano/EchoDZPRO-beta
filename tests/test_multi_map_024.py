import numpy as np
from pyproj import Transformer
from echodzpro.domain import Profile, SourceIdentity, NativeCoordinates, Axis
from echodzpro.projects import Entry, Project
from echodzpro.ui.map_model import project_tracks, nearest_track, track_point
from echodzpro.ui.session import Session

def entry(i,crs=None,xy=None):
    c=None if xy is None else NativeCoordinates(*xy,x_unit="deg" if crs=="EPSG:4326" else "m",y_unit="deg" if crs=="EPSG:4326" else "m",crs=crs)
    p=Profile(source=SourceIdentity(f"{i:064x}","bubbles:txt"),modality="Seismics",amplitudes=np.arange(12,dtype=np.float32).reshape(4,3),record_ids=[10,20,30],amplitude_unit="count",sample_axes=[Axis("two_way_time",np.arange(4)*.125,"ms")],coordinates=c)
    return Entry.create(str(i),f"profile{i}.txt",p)

def fixture():
    lon=np.array([-73.,-72.999,-72.998]);lat=np.array([-50.,-50.001,-50.002])
    xy=Transformer.from_crs(4326,32718,always_xy=True).transform(lon,lat)
    return Project([entry(1,"EPSG:4326",(lon,lat)),entry(2,"EPSG:32718",xy),entry(3,None,xy),entry(4)])

def test_mixed_crs_map():
    p=fixture();a,b,c,d=p.entries
    cache={}
    tracks,projected=project_tracks(p.entries,a,p,cache)
    assert projected and [i for i,t in tracks]==["1","2"]
    np.testing.assert_allclose(tracks[0][1].x,tracks[1][1].x,atol=1e-5)
    np.testing.assert_allclose(tracks[0][1].y,tracks[1][1].y,atol=1e-5)
    assert track_point(tracks[1][1],1) is not None
    again,_=project_tracks(p.entries,b,p,cache)
    assert again[0][1] is tracks[0][1]
    assert [i for i,t in project_tracks(p.entries,c,p,cache)[0]]==["3"]
    assert project_tracks(p.entries,c,p,cache)[1] is False
    assert [i for i,t in project_tracks(p.entries,d,p,cache)[0]]==["1","2"]
    p.remove_entries(["2"])
    project_tracks(p.entries,a,p,cache)
    assert all(k[0] is not b.profile for k in cache)

def test_screen_hit_and_ties():
    p=fixture();tracks,_=project_tracks(p.entries,p.entries[0],p)
    t=tracks[0][1]
    x,y=track_point(t,1)
    assert nearest_track(tracks,"1",x,y,units_per_pixel=(1,1))==("1",1)
    # Exactly coincident points prefer active channel.
    assert nearest_track((("1",t),("2",t)),"2",x,y,units_per_pixel=(1,1))==("2",1)
    assert nearest_track(tracks,"1",x+10000,y,units_per_pixel=(1,1)) is None
    assert nearest_track(tracks,"1",x,y,units_per_pixel=(0,1)) is None

def test_switching_preserves_independent_catalogs():
    p=fixture();s=Session();s.attach(p)
    first=s.active.catalog
    s.execute("add")
    changed=s.active.catalog
    s.select("2")
    assert len(s.active.catalog.horizons)==1
    s.select_recording(p.entries[0].profile.source.sha256)
    assert s.active.catalog is changed and len(changed.horizons)==2
    assert first is not changed
