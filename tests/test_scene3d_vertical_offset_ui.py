from PySide6.QtWidgets import QDialog,QPushButton

from echodzpro.scene3d.vertical_offset_ui import VerticalOffsetDialog


def test_dialog_validates_and_does_not_apply_until_accepted(qtbot):
    dialog=VerticalOffsetDialog('unique-layer',3.5);qtbot.addWidget(dialog)
    assert dialog.offset is None and dialog.input.text()=='3.5'
    dialog.input.setText('not numeric');dialog.accept()
    assert dialog.result()!=QDialog.DialogCode.Accepted and dialog.offset is None
    assert dialog.error.text()
    dialog.input.setText('-0.125');dialog.accept()
    assert dialog.result()==QDialog.DialogCode.Accepted and dialog.offset.offset_m==-0.125


def test_reset_is_only_a_staged_value_and_cancel_changes_nothing(qtbot):
    dialog=VerticalOffsetDialog('layer',12.);qtbot.addWidget(dialog)
    dialog.findChild(QPushButton,'resetVerticalOffset3D').click()
    assert dialog.input.text()=='0' and dialog.offset is None
    dialog.reject();assert dialog.offset is None and dialog.result()==QDialog.DialogCode.Rejected
