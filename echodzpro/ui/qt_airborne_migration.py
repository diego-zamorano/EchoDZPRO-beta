"""Explicit flat-interface airborne migration configuration."""
from dataclasses import replace
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox,
                               QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget)


class TwoLayerDiagram(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(430, 230)
        self.setAccessibleName("Refracted radar path through air and ice")

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.Antialiasing)
            w = self.width()
            p.fillRect(QRectF(0,0,w,100), QColor('#eaf5ff'))
            p.fillRect(QRectF(0,100,w,130), QColor('#d4ebf5'))
            p.setPen(QPen(QColor('#335466'),2)); p.drawLine(QPointF(0,100),QPointF(w,100))
            p.setPen(QColor('#183247'))
            p.drawText(12,22,'Air  |  0.2998 m/ns')
            p.drawText(12,122,'Ice  |  selected velocity')
            p.drawText(12,98,'Surface picking')
            p.drawText(12,72,'Flight height')
            p.setPen(QPen(QColor('#e36b20'),3))
            p.drawLine(QPointF(w*.3,35),QPointF(w*.51,100))
            p.drawLine(QPointF(w*.51,100),QPointF(w*.61,190))
            p.setBrush(QColor('#e36b20')); p.drawEllipse(QPointF(w*.3,35),5,5)
            p.setBrush(QColor('#087a99')); p.drawEllipse(QPointF(w*.61,190),5,5)
            p.setPen(QColor('#183247'))
            p.drawText(QRectF(w*.13,38,w*.32,24),Qt.AlignCenter,'Antenna')
            p.drawText(QRectF(w*.48,198,w*.4,22),Qt.AlignCenter,'Reflector')


def show_info(parent):
    dialog = QDialog(parent)
    dialog.setWindowTitle('Airborne migration | Info')
    layout = QVBoxLayout(dialog)
    layout.addWidget(TwoLayerDiagram(dialog))
    note = QLabel('The calculation finds the refracted travel path through air and ice. '
                  'The surface horizon provides each trace’s instrument time; flight height must be '
                  'measured or otherwise confirmed. The present model assumes constant height, '
                  'flat surface and zero antenna separation; surface-time changes align traces but '
                  'do not model height or topography changes. This is not a topographic migration. '
                  'A vertical crop must retain its original time reference. Nonzero unverified '
                  'ReflexW trace delays are rejected. Amplitudes are normalized.')
    note.setWordWrap(True); layout.addWidget(note)
    close = QPushButton('Close'); close.clicked.connect(dialog.accept); layout.addWidget(close)
    dialog.resize(500,410)
    try: dialog.exec()
    finally: dialog.deleteLater()


def configure(panel, publish, previous=None):
    from echodzpro.airborne_recipe import AirborneMigration
    from echodzpro.airborne_migration import geometry
    profile = panel.profile()
    from echodzpro.processing import Operation
    catalog = panel.window.session.active.catalog
    dialog = QDialog(panel.window)
    from .qt_filter_trace_range import install_filter_cursor_monitor
    install_filter_cursor_monitor(dialog,panel.window)
    dialog.setWindowTitle("Airborne two-layer migration")
    form = QFormLayout(dialog)
    horizons = QComboBox()
    for h in catalog.horizons:
        if h.picks:
            horizons.addItem(f"P{h.id} | {h.name}", h.id)
    if previous is not None and horizons.findData(previous.horizon_id) < 0:
        horizons.addItem(f"P{previous.horizon_id} | Frozen surface", previous.horizon_id)
    if previous is not None:
        horizons.setCurrentIndex(max(0, horizons.findData(previous.horizon_id)))
    form.addRow("Surface picking", horizons)
    attrs = ("velocity", "height", "aperture", "gap", "spacing")
    labels = ("Ice velocity (m/ns)", "Flight height above surface (m)",
              "Half-aperture (m)", "Maximum station gap (m)", "Nominal spacing (m, 0 = GPS)")
    defaults = (.168, "", "", "", 0)
    fields = []
    for name, label, default in zip(attrs, labels, defaults, strict=True):
        field = QLineEdit(str(getattr(previous, name) if previous is not None else default))
        field.setObjectName('airborneMigration_'+name)
        fields.append(field)
        form.addRow(label, field)
    note = QLabel("The selected surface picking is frozen by original trace. Missing picks remain gaps. "
                  "Zero antenna separation, constant flight height and a locally flat interface are assumed. "
                  "Surface-time changes align traces; they do not model changing height or topography. "
                  "Top Mute does not change the time reference. The output is normalized, not calibrated reflectivity. "
                  "Unverified per-trace time shifts cannot be migrated.")
    note.setWordWrap(True)
    form.addRow(note)
    confirmed = QCheckBox("I confirm the flight height and the flat-interface approximation")
    form.addRow(confirmed)
    timing = QCheckBox("I confirm the time axis and surface picking share a calibrated reference, including any vertical crop")
    timing.setObjectName("confirmAirborneTiming")
    form.addRow(timing)
    scope=panel.scope_options(Operation.AIRBORNE_MIGRATION,previous)
    if scope is not None:
        from .qt_filter_form import ApplyScope
        targets=ApplyScope(*scope,dialog)
        form.addRow(targets)
    else:targets=None
    error = QLabel(); error.setWordWrap(True); form.addRow(error)
    buttons = QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Close)
    from .qt_filter_info import bulb_icon
    info = QPushButton(bulb_icon(), 'Info')
    info.clicked.connect(lambda: show_info(dialog))
    form.addRow(info, buttons)
    for role, background, border in ((QDialogButtonBox.Apply, '#e1f2e5', '#70a67c'),
                                     (QDialogButtonBox.Close, '#f9e6e6', '#ba8888')):
        buttons.button(role).setStyleSheet(f'QPushButton:enabled {{ color: #202020; background: {background}; '
                                           f'border: 1px solid {border}; border-radius: 4px; padding: 4px 12px; }}')
    apply = buttons.button(QDialogButtonBox.Apply)
    apply.setEnabled(False)
    def refresh_confirmation():
        apply.setEnabled(confirmed.isChecked() and timing.isChecked())
    confirmed.toggled.connect(refresh_confirmation)
    timing.toggled.connect(refresh_confirmation)
    buttons.rejected.connect(dialog.reject)
    def submit():
        try:
            if horizons.currentData() is None:
                raise ValueError("Select a surface horizon with picking points first.")
            values = tuple(float(f.text().strip().replace(",", ".")) for f in fields)
            velocity, height, aperture, gap, spacing = values
            epsg = 0
            if spacing == 0:
                epsg = panel.radar_distance_crs(profile)
            if previous is not None and horizons.currentData() == previous.horizon_id:
                recipe = replace(previous, velocity=velocity, height=height, aperture=aperture,
                                 gap=gap, spacing=spacing, epsg=epsg)
            else:
                recipe = AirborneMigration.capture(catalog, horizons.currentData(), *values, epsg)
            geometry(profile, recipe.surface(profile), ice_velocity=velocity, height_m=height,
                     aperture_m=aperture, max_gap_m=gap, spacing_m=spacing,
                     source_crs=f"EPSG:{epsg}" if epsg else None)
            publish(recipe,targets.selected()) if targets is not None else publish(recipe)
            error.clear()
        except (ValueError, TypeError, RuntimeError, OverflowError) as exc:
            error.setText(str(exc))
    apply.clicked.connect(submit)
    try:
        dialog.exec()
    finally:
        dialog.deleteLater()
