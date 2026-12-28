import pytest
from PySide6.QtWidgets import QDialog,QDialogButtonBox

from echodzpro.scene3d.picking_clip_ui import PickingClipDialog,PickingClipEntry,PickingOption


def entries():
    return (
        PickingClipEntry('file-a','same-name.txt',(PickingOption(1,'Bottom'),PickingOption(2,'Layer'))),
        PickingClipEntry('file-b','same-name.txt',(PickingOption(1,'Other bottom'),)),
        PickingClipEntry('file-c','missing.txt',()),
    )


def test_per_file_identity_explicit_selection_and_missing_picks(qtbot):
    source=entries();dialog=PickingClipDialog(source);qtbot.addWidget(dialog)
    apply=dialog.buttons.button(QDialogButtonBox.StandardButton.Apply)
    assert not apply.isEnabled() and dialog.selection is None
    assert dialog.summary.text()=='0 selected · 3 unchanged · 1 without picking'
    assert not dialog._combos['file-c'].isEnabled()
    assert dialog._combos['file-a'].itemText(2)=='P2 | Layer'
    dialog._combos['file-a'].setCurrentIndex(2)
    dialog._combos['file-b'].setCurrentIndex(1)
    assert dialog.summary.text()=='2 selected · 1 unchanged · 1 without picking'
    assert apply.isEnabled()
    apply.click()
    assert dialog.result()==QDialog.DialogCode.Accepted
    assert dialog.selection=={'file-a':2,'file-b':1}
    assert source==entries()


def test_exclusion_and_cancel_do_not_apply_or_mutate(qtbot):
    source=entries();dialog=PickingClipDialog(source);qtbot.addWidget(dialog)
    dialog._combos['file-a'].setCurrentIndex(1)
    dialog._combos['file-b'].setCurrentIndex(1)
    dialog._combos['file-a'].setCurrentIndex(0)
    assert dialog.summary.text().startswith('1 selected · 2 unchanged')
    dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel).click()
    assert dialog.result()==QDialog.DialogCode.Rejected and dialog.selection is None
    assert source==entries()


def test_no_selection_cannot_be_accepted(qtbot):
    dialog=PickingClipDialog(entries());qtbot.addWidget(dialog)
    dialog.accept()
    assert dialog.result()!=QDialog.DialogCode.Accepted and dialog.selection is None
    dialog._combos['file-a'].setCurrentIndex(1)
    dialog._combos['file-a'].setCurrentIndex(0)
    assert not dialog.buttons.button(QDialogButtonBox.StandardButton.Apply).isEnabled()


def test_rejects_ambiguous_file_and_horizon_identities(qtbot):
    with pytest.raises(ValueError,match='duplicate file'):
        PickingClipDialog((entries()[0],entries()[0]))
    with pytest.raises(ValueError,match='duplicate picking'):
        PickingClipDialog((PickingClipEntry('x','a.txt',(PickingOption(1,'a'),PickingOption(1,'b'))),))
    with pytest.raises(ValueError,match='picking identity'):
        PickingClipDialog((PickingClipEntry('x','a.txt',(PickingOption(True,'a'),)),))
