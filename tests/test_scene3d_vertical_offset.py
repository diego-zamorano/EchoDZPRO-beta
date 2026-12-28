from dataclasses import FrozenInstanceError
import numpy as np
import pytest

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.measurement import measure_points
from echodzpro.scene3d.vertical_offset import VerticalDisplayOffset


def frame():
    return {'frame_id':'relative-scene','vertical_reference':'Relative zero-time plane',
            'provenance':'Estimated seismic depth','vertical_exaggeration':2.,'vertical_origin_m':0.}


@pytest.mark.parametrize('offset,base,ve',[(3.25,0.,1.),(-2.5,20.,2.),(0.,-100.,.01),(10.,100.,100.)])
def test_native_to_display_and_back_keeps_data_immutable(offset,base,ve):
    op=VerticalDisplayOffset('layer-a',offset)
    points=np.array([[1.,2.,-5.],[3.,4.,-1.]])
    before=points.copy()
    translation=op.position_z(base_z_m=base,vertical_exaggeration=ve)
    display=points[:,2]*ve+translation
    recovered=[op.native_z(z,base_z_m=base,vertical_exaggeration=ve) for z in display]
    np.testing.assert_allclose(recovered,points[:,2],atol=1e-12)
    np.testing.assert_array_equal(points,before)
    with pytest.raises(FrozenInstanceError):op.offset_m=99.


def test_zero_restores_frame_and_nonzero_separates_independent_layers():
    original=frame();unchanged=original.copy()
    assert VerticalDisplayOffset('a',0.).measurement_frame(original)==original
    a=VerticalDisplayOffset('a',2.).measurement_frame(original)
    b=VerticalDisplayOffset('b',2.).measurement_frame(original)
    c=VerticalDisplayOffset('a',3.).measurement_frame(original)
    assert len({original['frame_id'],a['frame_id'],b['frame_id'],c['frame_id']})==4
    assert 'visual only' in a['vertical_reference'] and '2 m' in a['provenance']
    assert original==unchanged


def test_same_layer_distance_is_invariant_but_coordinates_are_labelled_shifted():
    op=VerticalDisplayOffset('one',4.)
    meta=op.measurement_frame(frame())
    native_start=(0.,0.,-10.);native_end=(3.,4.,-6.)
    display=lambda p:(p[0],p[1],p[2]*2.+op.position_z(base_z_m=0.,vertical_exaggeration=2.))
    result=measure_points(display(native_start),display(native_end),
        vertical_reference=meta['vertical_reference'],provenance=meta['provenance'],
        vertical_exaggeration=2.,display_coordinates=True)
    assert result.horizontal_m==5 and result.vertical_m==4 and result.distance_m==pytest.approx(np.sqrt(41))
    assert result.start_m[2]==-6. and 'visual only' in result.vertical_reference


@pytest.mark.parametrize('value',[True,np.bool_(False),float('nan'),float('inf'),-float('inf'),1e10,'invalid'])
def test_invalid_offsets_rejected(value):
    with pytest.raises(SceneError):VerticalDisplayOffset('a',value)


@pytest.mark.parametrize('value',[True,np.bool_(True),0.,.001,101.,float('nan')])
def test_invalid_vertical_scale_rejected(value):
    with pytest.raises(SceneError):VerticalDisplayOffset('a',1.).position_z(base_z_m=0.,vertical_exaggeration=value)


def test_unvalidated_frames_and_nonzero_origin_are_rejected():
    op=VerticalDisplayOffset('a',1.)
    for patch in ({'vertical_reference':'Unknown'},{'provenance':''},{'frame_id':''},
                  {'vertical_origin_m':7.},{'vertical_exaggeration':False}):
        with pytest.raises(SceneError):op.measurement_frame({**frame(),**patch})
    for invalid in ('', 'a\nb', 'x'*257, None):
        with pytest.raises(SceneError):VerticalDisplayOffset(invalid,1.)


def test_overlarge_and_nonfinite_display_positions_are_rejected():
    op=VerticalDisplayOffset('a',1.)
    for kwargs in ({'base_z_m':float('nan'),'vertical_exaggeration':1.},
                   {'base_z_m':1e10,'vertical_exaggeration':1.}):
        with pytest.raises(SceneError):op.position_z(**kwargs)
    with pytest.raises(SceneError):op.native_z(float('inf'),base_z_m=0.,vertical_exaggeration=1.)
