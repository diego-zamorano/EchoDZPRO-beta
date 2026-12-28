from types import SimpleNamespace

import numpy as np
import pytest
from pyproj import Transformer

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.tilemap import plan_tiles


def scene(lon, lat):
    local = f"+proj=aeqd +lat_0={lat[0]} +lon_0={lon[0]} +datum=WGS84 +units=m +type=crs"
    x, y = Transformer.from_crs(4326, local, always_xy=True).transform(lon, lat)
    points = np.column_stack((x, y, np.zeros(len(x))))
    return SimpleNamespace(origin_lon=lon[0], origin_lat=lat[0], local_crs=local,
                           tracks=(SimpleNamespace(points=points),))


def test_plan_covers_navigation_and_is_bounded():
    s = scene([-73., -72.995], [-50., -49.995])
    result = plan_tiles(s, cap=4)
    assert 0 < len(result.keys) <= 4
    assert len({z for z, _, _ in result.keys}) == 1
    x, y = Transformer.from_crs(4326, 3857, always_xy=True).transform([-73., -72.995], [-50., -49.995])
    x0, y0, x1, y1 = result.bounds
    assert all(x0 <= v <= x1 for v in x)
    assert all(y0 <= v <= y1 for v in y)


def test_no_guessed_crs_and_no_wrapped_or_polar_requests():
    s = scene([-73., -72.99], [-50., -50.])
    s.origin_lon = None
    with pytest.raises(SceneError, match="geographic reference"):
        plan_tiles(s)
    with pytest.raises(SceneError, match="antimeridian"):
        plan_tiles(scene([179.99, -179.99], [0., 0.]))
    with pytest.raises(SceneError, match="Web Mercator"):
        plan_tiles(scene([0., .001], [86., 86.]))


def test_resource_limits_are_enforced_and_single_point_has_background():
    s = scene([-73.], [-50.])
    assert plan_tiles(s).keys
    for kwargs in ({"cap": 65}, {"width": 0}, {"padding": float('nan')}):
        with pytest.raises(SceneError, match="resource limit"):
            plan_tiles(s, **kwargs)
