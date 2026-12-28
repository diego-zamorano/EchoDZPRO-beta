from PySide6.QtWidgets import QDialog, QDialogButtonBox, QMessageBox
from echodzpro.ui.qt_equidistant import EquidistantDialog


def test_dialog_selects_method_and_spacing(qtbot):
    dialog=EquidistantDialog(suggested_spacing=2.5);qtbot.addWidget(dialog)
    assert dialog.spacing.value()==2.5
    assert dialog.method.currentData()=='nearest'
    dialog.spacing.setValue(.75)
    assert dialog.max_gap.value()==50.
    dialog.max_gap.setValue(125.)
    dialog.method.setCurrentIndex(dialog.method.findData('linear'))
    dialog.buttons.button(QDialogButtonBox.StandardButton.Apply).click()
    assert dialog.result()==QDialog.DialogCode.Accepted
    assert dialog.settings=={'spacing_m':.75,'method':'linear','max_gap_m':125.}


def test_dialog_cancel_and_info_explain_scientific_limitations(qtbot,monkeypatch):
    dialog=EquidistantDialog(suggested_spacing=float('nan'));qtbot.addWidget(dialog)
    assert dialog.spacing.value()==1.
    messages=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:messages.append(args[2]))
    dialog.info.click()
    assert 'approximately' in messages[0] and 'Missing GPS' in messages[0]
    assert 'does not bridge gaps' in messages[0] and 'estimates samples' in messages[0]
    assert 'editable layer stack is not transferred' in messages[0]
    assert 'Pickings are remapped where supported' in messages[0]
    assert 'Annotations and waypoints are not transferred' in messages[0]
    dialog.buttons.button(QDialogButtonBox.StandardButton.Cancel).click()
    assert dialog.result()==QDialog.DialogCode.Rejected and dialog.settings is None
