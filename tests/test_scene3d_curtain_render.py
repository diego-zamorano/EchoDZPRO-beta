from types import SimpleNamespace
import numpy as np
import pytest
pytest.importorskip('vtkmodules')
from echodzpro.scene3d.curtain_render import build_curtain_actor
from echodzpro.scene3d.geometry import SceneError


def mesh():
    return SimpleNamespace(vertices=np.array([[0.,0.,0.],[1.,0.,0.],[0.,0.,-1.],[np.nan,0,0]]),
                           faces=np.array([[0,1,2]]),amplitudes=np.array([-2.,0.,2.,np.nan]),vertical_reference='Relative zero')


def test_actor_preserves_faces_values_and_symmetric_clip():
    c=mesh(); actor=build_curtain_actor(c,clip=2)
    mapper=actor.GetMapper(); poly=mapper.GetInput()
    assert poly.GetNumberOfPolys()==1 and poly.GetPointData().GetScalars().GetValue(0)==-2
    assert mapper.GetScalarRange()==(-2,2) and np.isnan(c.vertices[3,0])


def test_invalid_geometry_and_limits_are_rejected():
    c=mesh(); c.faces=np.array([[0,1,3]])
    with pytest.raises(SceneError,match='missing'): build_curtain_actor(c,clip=2)
    c=mesh()
    with pytest.raises(SceneError,match='clip'): build_curtain_actor(c,clip=0)
    with pytest.raises(SceneError,match='budget'): build_curtain_actor(c,clip=2,max_work_bytes=4096//2)


def test_sonar_uses_explicit_levels_and_custom_or_default_lut():
    from echodzpro.ui.palettes import palette
    c=mesh(); original=c.amplitudes.copy()
    actor=build_curtain_actor(c,palette='sonar',levels=(-2.,2.))
    mapper=actor.GetMapper(); lut=mapper.GetLookupTable()
    assert mapper.GetScalarRange()==(-2.,2.)
    np.testing.assert_allclose(lut.GetTableValue(0)[:3],palette('Inferno')[0]/255.,atol=1/255)
    custom=np.array([[1,2,3],[200,210,220]],dtype=np.uint8)
    lut2=build_curtain_actor(c,palette='sonar',levels=(0.,9.),lut_rgb=custom).GetMapper().GetLookupTable()
    np.testing.assert_allclose(lut2.GetTableValue(1)[:3],custom[1]/255.,atol=1/255)
    np.testing.assert_array_equal(c.amplitudes,original)
    for levels in (None,(1,1),(np.nan,3)):
        with pytest.raises(SceneError,match='levels'):
            build_curtain_actor(c,palette='sonar',levels=levels)
    with pytest.raises(SceneError,match='LUT'):
        build_curtain_actor(c,palette='sonar',levels=(0,1),lut_rgb=np.ones((3,3)))


def test_seismic_uses_transferred_per_file_palette_and_levels():
    c=mesh()
    c.colors=[[0,0,0],[255,0,0],[255,255,255]]
    c.display_levels=[-3.,5.]
    mapper=build_curtain_actor(c,clip=2.,palette='seismic').GetMapper()
    assert mapper.GetScalarRange()==(-3.,5.)
    np.testing.assert_allclose(mapper.GetLookupTable().GetTableValue(1)[:3],(1.,0.,0.))
    assert not mapper.GetInterpolateScalarsBeforeMapping()
