from PySide6.QtWidgets import QDialog
from echodzpro.scene3d.airborne_delay_ui import AirborneDelayDialog


def test_stored_axis_is_explicitly_provisional_and_cancelled(qtbot):
    d=AirborneDelayDialog(has_reflex_headers=False);qtbot.addWidget(d)
    assert not d.add_delay.isEnabled()
    d.accept()
    assert d.result()==QDialog.DialogCode.Accepted
    assert d.selection.mode=='stored_axis' and 'instrument' in d.selection.provenance
    d.reject()
    assert d.selection is None


def test_adding_delay_requires_provenance(qtbot):
    d=AirborneDelayDialog(has_reflex_headers=True);qtbot.addWidget(d)
    d.add_delay.setChecked(True);d.accept()
    assert d.result()!=QDialog.DialogCode.Accepted and d.error.text()
    d.provenance.setText('Instrument processing report');d.accept()
    assert d.selection.mode=='add_header_delay'
    assert d.selection.provenance=='Instrument processing report'
