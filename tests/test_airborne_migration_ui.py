import numpy as np
from dataclasses import replace

from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.picking.catalog import Pick, PickingCatalog
from echodzpro.processing import Operation
from echodzpro.projects import Entry, Project


def test_airborne_migration_dialog_and_undo(qtbot, monkeypatch):
    from PySide6.QtWidgets import QCheckBox, QDialog, QDialogButtonBox, QLineEdit
    from echodzpro.ui.main import MainWindow
    t = 40. + np.arange(100)*2.
    p = Profile(source=SourceIdentity('a'*64, 'air:test'), modality='Airborne radar',
        amplitudes=np.broadcast_to(np.sin(t[:, None]/8), (100, 7)).copy(),
        record_ids=np.arange(7), amplitude_unit='counts',
        sample_axes=[Axis('two_way_time', t, 'ns')],
        trace_axes=[Axis('distance', np.arange(7.), 'm')])
    c = PickingCatalog(p).edit(1, [(p.key_at(j), Pick.for_profile(p, 100.)) for j in range(7)])
    entry = replace(Entry.create('test', 'air.dat', p), catalog=c)
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, '_dirty', False))
    window.attach_project(Project([entry]))
    panel = window.processing_panel
    assert panel.migration_actions[Operation.AIRBORNE_MIGRATION].isVisible()
    original = QDialog.exec
    def run(dialog):
        if dialog.windowTitle() != 'Airborne two-layer migration':
            return original(dialog)
        for name, value in zip(('velocity','height','aperture','gap','spacing'),(.168, 15, 3, 2, 0),strict=True):
            dialog.findChild(QLineEdit,'airborneMigration_'+name).setText(str(value))
        dialog.findChild(QCheckBox).setChecked(True)
        dialog.findChild(QCheckBox, 'confirmAirborneTiming').setChecked(True)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply).click()
        dialog.reject()
        return dialog.result()
    monkeypatch.setattr(QDialog, 'exec', run)
    panel.migration_actions[Operation.AIRBORNE_MIGRATION].trigger()
    layer = panel.history().current.layers[-1]
    assert layer.operation is Operation.AIRBORNE_MIGRATION
    assert 'P1' in panel.layer_label(layer)
    assert panel.window.plot._preview_cache.radar_result is not None
    window.actions['undo'].trigger()
    assert not panel.history().current.layers
