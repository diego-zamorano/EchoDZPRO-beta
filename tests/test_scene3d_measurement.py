import pytest
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.measurement import measure_points


def test_measure_physical_distance_unaffected_by_display_exaggeration():
    kw=dict(vertical_reference='Relative zero-time plane',provenance='Estimated constant velocity')
    real=measure_points((0,0,100),(3,4,112),**kw)
    visual=measure_points((0,0,100),(3,4,124),vertical_exaggeration=2,
                          vertical_origin_m=100,display_coordinates=True,**kw)
    assert real==visual
    assert real.horizontal_m==5 and real.vertical_m==12 and real.distance_m==13
    assert measure_points((3,4,112),(0,0,100),**kw).vertical_m==-12


@pytest.mark.parametrize('kwargs',[
    {'vertical_reference':'unknown','provenance':'measured'},
    {'vertical_reference':'EGM2008','provenance':''},
    {'vertical_reference':'relative','provenance':'modelled','vertical_exaggeration':0},
])
def test_invalid_reference_or_scale_rejected(kwargs):
    with pytest.raises(SceneError):measure_points((0,0,0),(1,2,3),**kwargs)


def test_nan_coordinates_rejected():
    with pytest.raises(SceneError):
        measure_points((0,0,float('nan')),(1,2,3),vertical_reference='relative',provenance='modelled')
