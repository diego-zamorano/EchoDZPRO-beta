import hashlib
import os
from pathlib import Path

import numpy as np
import pytest
from pyproj import Geod, Transformer

from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.projects import Entry
from echodzpro.scene3d.geometry import SceneError, build_scene


def entry(identifier, digest, stream, x, y, *, unit="deg", crs=None):
    n=len(x)
    p=Profile(source=SourceIdentity(digest*64,stream),modality="Seismics",
              amplitudes=np.ones((2,n)),record_ids=np.arange(n),amplitude_unit="raw",
              sample_axes=[Axis("two_way_time",[0.,1.],"ms")],
              coordinates=NativeCoordinates(x,y,x_unit=unit,y_unit=unit,crs=crs))
    return Entry.create(identifier,identifier+".txt",p)


def test_real_metric_transform_mixed_crs_preserves_gaps_and_originals():
    lon=np.array([-73.,-72.999,np.nan,-72.997,-72.996])
    lat=np.full(5,-50.)
    utm=Transformer.from_crs("EPSG:4326","EPSG:32718",always_xy=True)
    ux,uy=utm.transform(lon,lat)
    a=entry("wgs","a","a",lon,lat,crs="EPSG:4326")
    b=entry("utm","b","b",ux,uy,unit="m",crs="EPSG:32718")
    refs={a.profile.source:"EPSG:4326",b.profile.source:"EPSG:32718"}
    scene=build_scene([a,b],refs,"wgs")
    assert len(scene.tracks)==2 and scene.displayed_points==8
    assert scene.tracks[0].segments==((0,2),(2,4))
    assert scene.tracks[1].segments==((0,2),(2,4))
    np.testing.assert_allclose(scene.tracks[0].points,scene.tracks[1].points,atol=1e-5)
    assert np.all(scene.tracks[0].points[:,2]==0)
    assert not scene.tracks[0].points.flags.writeable
    assert "not an elevation" in scene.vertical_reference
    _,_,distance=Geod(ellps="WGS84").inv(lon[0],lat[0],lon[1],lat[1])
    assert np.linalg.norm(scene.tracks[0].points[1,:2])==pytest.approx(distance,abs=1e-5)
    np.testing.assert_equal(a.profile.coordinates.x,lon)


def test_unknown_local_xy_never_merges_other_recordings():
    active=entry("active","a","one",[100.,102.,np.nan,106.],[200.]*4,unit="m")
    same=entry("same","a","two",[100.,102.,104.,106.],[200.]*4,unit="m")
    other=entry("other","b","one",[100.,102.,104.,106.],[200.]*4,unit="m")
    geo=entry("referenced","c","three",[-73.,-72.999],[-50.,-50.],crs="EPSG:4326")
    scene=build_scene([active,same,other,geo],{geo.profile.source:"EPSG:4326"},"active")
    assert [t.entry_id for t in scene.tracks]==["active","same"]
    assert scene.local_origin_xy==(100.,200.) and scene.origin_lon is None
    assert "Unassigned" in scene.local_crs
    np.testing.assert_allclose(scene.tracks[0].points[:,0],[0.,2.,6.])
    assert scene.tracks[0].segments==((0,2),(2,3))
    assert any("omitted" in message for message in scene.warnings)


def test_missing_reference_and_units_are_never_guessed():
    unknown=entry("unknown","a","one",[-73.,-72.999],[-50.,-50.])
    with pytest.raises(SceneError,match="assigned horizontal CRS"):
        build_scene([unknown],{},"unknown")
    bad=entry("bad","b","two",[2.,3.],[4.,5.],unit="m",crs="EPSG:4326")
    valid=entry("ok","c","three",[-73.,-72.999],[-50.,-50.],crs="EPSG:4326")
    scene=build_scene([bad,valid],{bad.profile.source:"EPSG:4326",valid.profile.source:"EPSG:4326"},"bad")
    assert [t.entry_id for t in scene.tracks]==["ok"]
    assert any("units" in message for message in scene.warnings)


def test_bounded_render_preserves_all_run_endpoints_and_never_connects_gaps():
    x=np.arange(100,dtype=float)
    x[[20,50,51,80]]=np.nan
    p=entry("line","a","one",x,np.zeros(100),unit="m")
    scene=build_scene([p],{},"line",max_points=12)
    t=scene.tracks[0]
    assert scene.displayed_points==12 and scene.original_points==96
    assert len(t.segments)==4
    expected=((0,19),(21,49),(52,79),(81,99))
    for (a,b),(first,last) in zip(t.segments,expected):
        assert (t.positions[a],t.positions[b-1])==(first,last)
    assert any("preview reduced" in warning for warning in scene.warnings)
    with pytest.raises(SceneError,match="disconnected"):
        build_scene([p],{},"line",max_points=7)
    with pytest.raises(SceneError,match="memory"):
        build_scene([p],{},"line",max_points=12,max_work_bytes=4096)


def test_cancellation_propagates_without_modifying_data():
    p=entry("line","a","one",[0.,1.],[0.,1.],unit="m")
    def stop(): raise RuntimeError("cancelled")
    with pytest.raises(RuntimeError,match="cancelled"):
        build_scene([p],{},"line",check=stop)
    np.testing.assert_array_equal(p.profile.coordinates.x,[0.,1.])


def test_real_rsd_navigation_preview_keeps_original_hash(tmp_path):
    from echodzpro.readers.traditional import import_rsd
    name=os.environ.get("ECHODZPRO_TEST_RSD")
    if not name:
        pytest.skip("Real RSD not configured")
    path=Path(name)
    def digest():
        with path.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
    before=digest()
    project=import_rsd(path,cache_directory=tmp_path).project
    active=next(e for e in project.entries if str(e.profile.modality)=="Traditional")
    scene=build_scene([active],{active.profile.source:"EPSG:4326"},active.id,max_points=5000)
    assert len(scene.tracks)==1 and 0<scene.displayed_points<=5000
    assert np.isfinite(scene.tracks[0].points).all()
    assert digest()==before
