"""The zero plane is decorative: never a datum or source of 3D picks."""
from copy import deepcopy
import numpy as np
import pytest

from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.reference_grid import relative_zero_grid,reference_grid_actor,style_reference_grid


def test_zero_grid_is_bounded_immutable_and_preserves_source():
    tracks=[{'points':[[100.,-50.,4.],[1100.,450.,8.],[float('nan'),0.,0.]],
             'segments':[[0,2]]}]
    before=deepcopy(tracks);grid=relative_zero_grid(tracks)
    assert 4<=len(grid.segments)<=60 and grid.spacing_m>0
    assert np.all(grid.vertices[:,2]==0.)
    assert grid.vertices[:,0].min()<=100. and grid.vertices[:,0].max()>=1100.
    assert grid.vertices[:,1].min()<=-50. and grid.vertices[:,1].max()>=450.
    assert not grid.vertices.flags.writeable and not grid.segments.flags.writeable
    assert tracks[0]['points'][:2]==before[0]['points'][:2]
    assert np.isnan(tracks[0]['points'][2][0])


def test_no_extent_and_bad_or_overbudget_input():
    assert relative_zero_grid([]) is None
    assert relative_zero_grid([{'points':[]}]) is None
    assert relative_zero_grid([{'points':[[1.,2.,3.]]}]) is None
    with pytest.raises(SceneError):relative_zero_grid([{'points':[[0.,1.]]}])
    with pytest.raises(SceneError,match='budget'):
        relative_zero_grid([{'points':[[0.,0.,0.],[1.,1.,0.]]}],max_points=1)
    with pytest.raises(SceneError):relative_zero_grid([],max_lines=1)


def test_actor_is_not_pickable_does_not_affect_camera_and_changes_theme():
    pytest.importorskip('vtkmodules')
    grid=relative_zero_grid([{'points':[[0.,0.,0.],[100.,50.,0.]]}])
    actor=reference_grid_actor(grid)
    assert actor.GetPickable()==0 and actor.GetUseBounds()==0
    assert actor.GetMapper().GetInput().GetNumberOfLines()==len(grid.segments)
    assert actor.GetBounds()[4:]==(0.,0.)
    before=actor.GetProperty().GetColor();style_reference_grid(actor,dark=True)
    assert actor.GetProperty().GetColor()!=before
    with pytest.raises(SceneError):style_reference_grid(actor,dark=1)


def test_grid_supports_one_dimensional_track_with_reference_margin():
    grid=relative_zero_grid([{'points':[[0.,3.,0.],[100.,3.,0.]]}])
    assert grid.vertices[:,1].min()<3.<grid.vertices[:,1].max()
    assert 0.<grid.spacing_m<100.
