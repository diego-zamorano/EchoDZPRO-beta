import numpy as np
import pytest
from PySide6.QtWidgets import QDialog
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.vertical_ui import VerticalPlacementDialog


def test_vertical_dialog_requires_explicit_matching_datums_and_source(qtbot):
    dialog = VerticalPlacementDialog(terrain_datum='EGM2008')
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    assert dialog.error.text()
    dialog.elevation.setText('125.5')
    dialog.navigation_datum.setText('WGS84 ellipsoid')
    dialog.provenance.setText('Survey report')
    dialog.accept()
    assert dialog.result() != QDialog.DialogCode.Accepted
    dialog.navigation_datum.setText('EGM2008')
    dialog.accept()
    assert dialog.result() == QDialog.DialogCode.Accepted
    points = np.array([[1., 2., 0.], [3., 4., 0.]])
    result = dialog.apply_to(points)
    np.testing.assert_array_equal(result.points[:, 2], [125.5, 125.5])
    assert np.all(points[:, 2] == 0)
    assert result.provenance == 'Survey report'


def test_unconfirmed_dialog_cannot_place(qtbot):
    dialog = VerticalPlacementDialog()
    qtbot.addWidget(dialog)
    with pytest.raises(SceneError, match='not been confirmed'):
        dialog.apply_to(np.zeros((1, 3)))
