"""Explicit user-provided vertical placement for the 3D navigation plane."""
import numpy as np
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel,
                               QLineEdit, QVBoxLayout)
from .geometry import SceneError
from .vertical import place_navigation


class VerticalPlacementDialog(QDialog):
    """Gather a documented display height; no datum or water level is inferred."""
    def __init__(self, parent=None, *, terrain_datum='', subject='navigation'):
        super().__init__(parent)
        if subject not in ('navigation','sidevu'):
            raise ValueError('Unsupported vertical placement subject.')
        self.setWindowTitle('Place SideVu projection vertically' if subject=='sidevu' else 'Place navigation vertically')
        self.placement = None
        layout = QVBoxLayout(self)
        notice = QLabel(('This places the SideVu projection on one user-provided flat display plane; it is not measured bathymetry. '
                        if subject=='sidevu' else
                        'This places every navigation point at one user-provided height for display. It does not measure individual heights or establish the water level. ')
                        + 'The terrain and display-plane datums must be independently verified and identical.')
        notice.setWordWrap(True)
        layout.addWidget(notice)
        form = QFormLayout()
        self.elevation = QLineEdit()
        self.navigation_datum = QLineEdit()
        self.terrain_datum = QLineEdit(terrain_datum)
        self.provenance = QLineEdit()
        form.addRow('SideVu flat plane height (m)' if subject=='sidevu' else 'Navigation plane height (m)', self.elevation)
        form.addRow('Display-plane vertical datum', self.navigation_datum)
        form.addRow('Terrain vertical datum', self.terrain_datum)
        form.addRow('Height and datum source', self.provenance)
        layout.addLayout(form)
        self.error = QLabel()
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def accept(self):
        try:
            self.placement = place_navigation(np.zeros((1, 3)), elevation_m=self.elevation.text(),
                navigation_datum=self.navigation_datum.text(), terrain_datum=self.terrain_datum.text(),
                provenance=self.provenance.text())
        except (SceneError, ValueError) as exc:
            self.error.setText(str(exc))
            return
        super().accept()

    def apply_to(self, points):
        if self.placement is None or self.result() != QDialog.DialogCode.Accepted:
            raise SceneError('Vertical placement has not been confirmed.')
        return place_navigation(points, elevation_m=float(self.placement.points[0, 2]),
            navigation_datum=self.placement.reference, terrain_datum=self.placement.reference,
            provenance=self.placement.provenance)
