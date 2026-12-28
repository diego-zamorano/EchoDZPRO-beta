from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip('vtkmodules')
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.terrain_render import build_terrain_actors


def sample():
    return SimpleNamespace(vertices=np.array([[0., 0., 1.], [1., 0., 2.], [0., 1., 3.],
                                               [1., 1., 4.], [np.nan, np.nan, np.nan]]),
                           faces=np.array([[0, 1, 2], [1, 3, 2]], dtype=np.int64))


def test_neutral_for_imagery_gap():
    terrain = sample()
    colors = np.array([[1, 2, 3, 255], [4, 5, 6, 255], [7, 8, 9, 255],
                       [10, 11, 12, 0], [0, 0, 0, 0]], dtype=np.uint8)
    actors = build_terrain_actors(terrain, colors)
    assert (actors.textured_faces, actors.neutral_faces) == (1, 1)
    textured = actors.textured.GetMapper().GetInput()
    neutral = actors.neutral.GetMapper().GetInput()
    assert textured.GetNumberOfPolys() == neutral.GetNumberOfPolys() == 1
    assert textured.GetPointData().GetScalars().GetNumberOfComponents() == 4
    assert not actors.neutral.GetMapper().GetScalarVisibility()
    assert np.isnan(terrain.vertices[-1]).all()


def test_no_imagery_uses_only_neutral():
    actors = build_terrain_actors(sample())
    assert actors.textured is None and actors.neutral_faces == 2


def test_explicit_face_coverage_preserves_dem_and_blocks_interpolation():
    terrain=sample();colors=np.full((5,4),255,dtype=np.uint8)
    actors=build_terrain_actors(terrain,colors,texture_faces=np.array([False,True]))
    assert actors.textured_faces==1 and actors.neutral_faces==1
    assert actors.textured.GetMapper().GetInput().GetNumberOfPolys()==1
    assert actors.neutral.GetMapper().GetInput().GetNumberOfPolys()==1
    with pytest.raises(SceneError,match='boolean'):
        build_terrain_actors(terrain,colors,texture_faces=np.array([1,0]))


def test_invalid_faces_and_budget():
    terrain = sample()
    terrain.faces[0, 0] = 4
    with pytest.raises(SceneError, match='missing elevation'):
        build_terrain_actors(terrain)
    with pytest.raises(SceneError, match='budget'):
        build_terrain_actors(SimpleNamespace(vertices=np.zeros((100, 3)), faces=np.empty((0, 3), dtype=int)),
                             max_work_bytes=4096)
