import numpy as np
import pytest
from echodzpro.ui.basemap import WORLD,visible_tiles,tile_rect,projected_track
from echodzpro.ui.demo import demo_project
from echodzpro.georeference import native_track
from test_rsd_project import files
from echodzpro.readers.rsd_project import import_many

def test_world_tile():
    assert visible_tiles(((-WORLD,WORLD),(-WORLD,WORLD)),256,256)==((0,0,0),)
    assert tile_rect(0,0,0)==pytest.approx((-WORLD,-WORLD,2*WORLD,2*WORLD))

def test_adaptive_cap():
    world=visible_tiles(((-WORLD,WORLD),(-WORLD,WORLD)),1800,1200,cap=4)
    local=visible_tiles(((-8000000,-7999000),(-4000000,-3999000)),500,500)
    assert len(world)<=4 and 0<len(local)<=16
    assert local[0][0]>world[0][0]
    for z,x,y in local:
        a,b,w,h=tile_rect(z,x,y)
        assert a < -7999000 and a+w > -8000000
        assert b < -3999000 and b+h > -4000000

@pytest.mark.parametrize("bounds",[((0,0),(0,1)),((float("nan"),1),(0,1)),((WORLD+1,WORLD+2),(0,1))])
def test_invalid_bounds(bounds):
    assert visible_tiles(bounds,500,500)==()

def test_unknown_crs_no_projection():
    project=demo_project()[0]
    p=project.entries[0].profile
    t=native_track(p)
    assert projected_track(t,p,project) is None

def test_rsd_projection_preserves_positions(tmp_path):
    project=import_many(files(tmp_path)).project
    p=project.entries[0].profile
    t=native_track(p)
    if t is None:
        pytest.fail("Fixture must include GPS")
    out=projected_track(t,p,project)
    assert out is not None and out.reference=="EPSG:3857"
    np.testing.assert_array_equal(out.positions,t.positions)
    from pyproj import Transformer
    valid=np.isfinite(t.x)&np.isfinite(t.y)
    x,y=Transformer.from_crs(4326,3857,always_xy=True).transform(t.x[valid],t.y[valid])
    np.testing.assert_allclose(out.x[valid],x)
    np.testing.assert_allclose(out.y[valid],y)
    project.set_rsd_crs(None)
    assert projected_track(t,p,project) is None
