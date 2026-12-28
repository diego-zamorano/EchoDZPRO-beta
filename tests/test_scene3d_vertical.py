import numpy as np
import pytest
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.vertical import place_navigation


def test_explicit_vertical_placement_preserves_original():
    points = np.array([[0., 0., 0.], [2., 3., 0.]])
    result = place_navigation(points, elevation_m=150, navigation_datum='EGM2008',
                              terrain_datum='EGM2008', provenance='Surveyed lake level')
    np.testing.assert_equal(result.points[:, 2], [150, 150])
    np.testing.assert_equal(points[:, 2], [0, 0])
    assert not result.points.flags.writeable


@pytest.mark.parametrize('datum,source,height', [('unknown','survey',1), ('ellipsoid','survey',1),
                                                  ('EGM2008','',1), ('EGM2008','survey',float('nan'))])
def test_rejects_unverified_alignment(datum,source,height):
    with pytest.raises(SceneError):
        place_navigation([[0,0,0]], elevation_m=height, navigation_datum=datum,
                         terrain_datum='EGM2008', provenance=source)
