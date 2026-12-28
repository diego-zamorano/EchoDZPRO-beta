from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import hashlib
import os

import numpy as np
import pytest
from pyproj import Transformer

from echodzpro.domain.profile import Modality
from echodzpro.domain import NativeCoordinates
from echodzpro.scene3d.geometry import SceneError, build_scene
from echodzpro.scene3d.sidevu_track_prototype import prepare_sidevu_track
from test_scene3d_geometry import entry


def make_side(x,y,*,unit='deg'):
    source=SimpleNamespace(sha256='a'*64)
    profile=SimpleNamespace(modality=Modality.SIDEVU,source=source,shape=(2,len(x)),
        coordinates=NativeCoordinates(x,y,x_unit=unit,y_unit=unit))
    return SimpleNamespace(id='side',path=Path('side.RSD'),profile=profile)


def scene():
    e=entry('seismic','b','s',[-73.,-72.999],[-50.,-50.],crs='EPSG:4326')
    value=build_scene([e],{e.profile.source:'EPSG:4326'},e.id,max_points=100)
    track=value.tracks[0]
    return dict(origin_lon=value.origin_lon,origin_lat=value.origin_lat,local_crs=value.local_crs,
        local_origin_xy=None,tracks=[dict(entry_id=track.entry_id,points=track.points.tolist(),
                                         positions=track.positions.tolist(),segments=[list(x) for x in track.segments])])


def test_geographic_exact_frame_gaps_budgets_and_existing_scene_unchanged():
    frame=scene();before=deepcopy(frame)
    side=make_side([-73.,-72.9999,np.nan,-72.9997,-72.9996],[-50.]*5)
    result=prepare_sidevu_track(side,'EPSG:4326',frame,max_new_points=4,max_scene_points=6)
    assert result.entry_id=='side' and result.source is side.profile.source
    assert result.positions.tolist()==[0,1,3,4] and result.segments==((0,2),(2,4))
    x,y=Transformer.from_crs('EPSG:4326',frame['local_crs'],always_xy=True).transform(-72.9999,-50.)
    np.testing.assert_allclose(result.points[1],[x,y,0.],atol=1e-6)
    assert frame==before and np.isnan(side.profile.coordinates.x[2])
    assert not result.points.flags.writeable and not result.positions.flags.writeable
    assert result.warnings


def test_utm_matches_geographic_and_endpoint_preservation():
    frame=scene();lon=np.linspace(-73.,-72.99,101);lat=np.full(101,-50.)
    lon[50]=np.nan
    x,y=Transformer.from_crs('EPSG:4326','EPSG:32718',always_xy=True).transform(lon,lat)
    a=prepare_sidevu_track(make_side(lon,lat),'EPSG:4326',frame,max_new_points=10)
    b=prepare_sidevu_track(make_side(x,y,unit='m'),'EPSG:32718',frame,max_new_points=10)
    assert a.positions.tolist()==b.positions.tolist()
    assert (a.positions[0],a.positions[a.segments[0][1]-1],a.positions[a.segments[1][0]],a.positions[-1])==(0,49,51,100)
    np.testing.assert_allclose(a.points,b.points,atol=1e-5)


def test_invalid_frame_identity_crs_budget_and_cancellation_rejected():
    frame=scene();side=make_side([-73.,-72.999,np.nan,-72.998,-72.997],[-50.]*5)
    with pytest.raises(SceneError,match='disconnected'):
        prepare_sidevu_track(side,'EPSG:4326',frame,max_scene_points=5)
    frame['tracks'][0]['entry_id']='side'
    with pytest.raises(SceneError,match='already'):
        prepare_sidevu_track(side,'EPSG:4326',frame)
    frame=scene();frame['origin_lon']+=1.
    with pytest.raises(SceneError,match='origin'):
        prepare_sidevu_track(side,'EPSG:4326',frame)
    with pytest.raises(SceneError,match='CRS'):
        prepare_sidevu_track(side,None,scene())
    with pytest.raises(RuntimeError,match='cancelled'):
        prepare_sidevu_track(side,'EPSG:4326',scene(),check=lambda:(_ for _ in ()).throw(RuntimeError('cancelled')))


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_RSD'),reason='Real RSD not configured')
def test_real_rsd_matches_original_scene_frame_and_preserves_hash(tmp_path):
    from echodzpro.readers.traditional import import_rsd
    from echodzpro.projects import Entry
    path=Path(os.environ['ECHODZPRO_TEST_RSD'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').digest()
    before=digest();project=import_rsd(path,cache_directory=tmp_path).project
    old=next(e for e in project.entries if e.profile.modality is Modality.TRADITIONAL)
    raw=next(e for e in project.entries if e.profile.modality is Modality.SIDEVU)
    side=Entry.create('side',path,raw.profile.take_traces(np.arange(min(2048,raw.profile.shape[1]))))
    refs={old.profile.source:'EPSG:4326',side.profile.source:'EPSG:4326'}
    initial=build_scene([old],refs,old.id,max_points=10000)
    old_track=initial.tracks[0]
    frame=dict(origin_lon=initial.origin_lon,origin_lat=initial.origin_lat,local_crs=initial.local_crs,
        local_origin_xy=None,tracks=[dict(entry_id=old_track.entry_id,points=old_track.points.tolist(),
            positions=old_track.positions.tolist(),segments=[list(s) for s in old_track.segments])])
    expected=build_scene([old,side],refs,old.id,max_points=50000).tracks[1]
    actual=prepare_sidevu_track(side,'EPSG:4326',frame,max_new_points=5000)
    np.testing.assert_allclose(actual.points,expected.points,atol=1e-7)
    np.testing.assert_array_equal(actual.positions,expected.positions)
    assert actual.segments==expected.segments and digest()==before
