import os
import numpy as np
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_relative_grid_is_decorative_theme_aware_and_hidden_for_water(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.water_level import water_level
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload

    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    grid=window._reference_grid_actor
    assert grid is not None and grid.GetVisibility() and not grid.GetPickable() and not grid.GetUseBounds()
    assert all(grid.GetMapper().GetInput().GetPoint(i)[2]==0.
               for i in range(grid.GetMapper().GetInput().GetNumberOfPoints()))
    assert all(actor is not grid for _,actor,_ in window._scene_layers)
    color=grid.GetProperty().GetColor()
    window._scene_theme_button.setChecked(True)
    assert grid.GetProperty().GetColor()!=color
    window._apply_water_level(water_level(12.,'EGM2008','Synthetic test'))
    assert not grid.GetVisibility()
    row=next(row for row,_,_ in window._scene_layers if row.parent().text(0)=='Water level')
    row.setCheckState(0,Qt.CheckState.Unchecked)
    # Restore a real relative layer; the zero plane is then meaningful again.
    curtain=next(row for row,_,_ in window._scene_layers if row.parent().text(0)=='Seismic curtains')
    curtain.setCheckState(0,Qt.CheckState.Checked)
    assert grid.GetVisibility()
    window._force_close=True;window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_grid_stays_hidden_during_unrelated_sonar_side_overlay(qtbot):
    from PySide6.QtCore import Qt
    from echodzpro.scene3d.worker import create_window,validate_payload
    from test_scene3d_rsd_mode_visibility import example
    window=create_window(validate_payload(example()));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    grid=window._reference_grid_actor;assert grid.GetVisibility()
    side=next(row for row,_,_ in window._scene_layers if row.parent().text(0)=='SideVu plan')
    side.setCheckState(0,Qt.CheckState.Checked)
    assert not grid.GetVisibility()
    window._force_close=True;window.close()
