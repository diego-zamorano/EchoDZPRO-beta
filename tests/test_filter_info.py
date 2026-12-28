import numpy as np
import pytest
from echodzpro.filter_examples import CHOICES,Op,settings,example
from echodzpro.filter_guide import GUIDE,explain


@pytest.mark.parametrize("op",CHOICES)
def test_filter_guide(op):
    assert len(GUIDE[op])>60
    labels,defaults=settings(op)
    assert len(labels)==len(defaults)
    for label in labels:
        assert len(explain(op,label))>30
    a,b,rate=example(op)
    assert rate>0 and a.shape==b.shape==(1024,25)
    assert not np.isinf(b).any() and np.isfinite(b).any()
    assert not np.allclose(a,b,equal_nan=True)


def test_live_info(qtbot):
    from echodzpro.ui.qt_filter_info import FilterInfo
    w=FilterInfo()
    qtbot.addWidget(w)
    w.show()
    qtbot.waitExposed(w)
    assert not w.grab().isNull()
    first=w.data[1]
    freq,curve=w.response.getData()
    assert curve[np.argmin(abs(freq-400))]>0 and curve[np.argmin(abs(freq-750))]==0
    w.trace.setValue(10)
    assert all(c.value()==10.5 for c in w.cursors)
    from PySide6.QtWidgets import QDoubleSpinBox
    fields=w.scroll.widget().findChildren(QDoubleSpinBox)
    assert [box.value() for box in fields]==[100,700,10]
    fields[1].setValue(200)
    qtbot.waitUntil(lambda:w.data is not None and w.data[1] is not first)
    assert np.linalg.norm(w.data[1]) < np.linalg.norm(first)
    fields[0].setValue(400)
    qtbot.waitUntil(lambda:w.data is None)
    for op in CHOICES:
        w.choice.setCurrentIndex(w.choice.findData(str(op)))
        assert w.data is not None,op
    w.difference.click()
    assert w.panels[1].titleLabel.text=="Output − input"
    w.reject()
    assert not w.timer.isActive()


def test_info_button(qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog,QDialogButtonBox,QPushButton
    from echodzpro.ui import qt_filter_info,qt_filter_form
    invoked=[]
    monkeypatch.setattr(qt_filter_info,"show_info",lambda *args:invoked.append(args[1:]))
    def open_and_cancel(dialog):
        dialog.show()
        qtbot.waitExposed(dialog)
        info = dialog.findChild(QPushButton, "filterInfo")
        buttons = dialog.findChild(QDialogButtonBox)
        apply = buttons.button(QDialogButtonBox.Apply)
        close = buttons.button(QDialogButtonBox.Close)
        assert not info.icon().isNull()
        assert info.geometry().right() < buttons.geometry().left()
        assert info.geometry().center().y() in range(buttons.geometry().top(), buttons.geometry().bottom() + 1)
        assert apply.isDefault()
        assert "#e1f2e5" in apply.styleSheet() and "#f9e6e6" in close.styleSheet()
        info.click()
        close.click()
        return 0
    monkeypatch.setattr(QDialog,"exec",open_and_cancel)
    result=qt_filter_form.parameters(None,Op.DEWOW,[("Trend window (ms)",10.,0.,100.)],example_rate=8000.)
    assert result is None and invoked==[(Op.DEWOW,(10.,),8000.)]


def test_gpr_kirchhoff_antenna_diagram(qtbot):
    from PySide6.QtWidgets import QDoubleSpinBox
    from echodzpro.ui.qt_filter_info import FilterInfo
    dialog = FilterInfo(op=Op.GPR_KIRCHHOFF)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    diagram = dialog.antenna_diagram
    dialog.scroll.ensureWidgetVisible(diagram)
    qtbot.wait(50)
    before = diagram.grab().toImage()
    fields = dialog.scroll.widget().findChildren(QDoubleSpinBox)
    next(field for field in fields if field.accessibleName() == 'Antenna separation (m)').setValue(1.)
    qtbot.wait(200)
    assert diagram.read[2]() == 1.
    assert diagram.grab().toImage() != before
    dialog.choice.setCurrentIndex(dialog.choice.findData(str(Op.FFT_BP)))
    dialog.choice.setCurrentIndex(dialog.choice.findData(str(Op.GPR_KIRCHHOFF)))
    assert not dialog.antenna_diagram.grab().isNull()
