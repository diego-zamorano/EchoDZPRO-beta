"""Single parameter sheet for processing operations."""
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QVBoxLayout, QFormLayout,
                               QLabel, QComboBox, QDoubleSpinBox, QSpinBox)


class CompactNumber(QDoubleSpinBox):
    def textFromValue(self, value):
        locale=self.locale()
        text=super().textFromValue(value)
        if not self.decimals():return text
        return text.rstrip(locale.zeroDigit()).removesuffix(locale.decimalPoint())


def parameters(parent,title,fields,note="",validate=None,on_apply=None,*,example_rate=None):
    if not fields:
        if validate:validate(())
        return ()
    dialog=QDialog(parent)
    dialog.setObjectName("filterParameters")
    dialog.setWindowTitle(str(title))
    dialog.setMinimumWidth(410)
    layout=QVBoxLayout(dialog)
    if note:
        info=QLabel(note)
        info.setWordWrap(True)
        layout.addWidget(info)
    form=QFormLayout()
    layout.addLayout(form)
    readers=[]
    for label,initial,*bounds in fields:
        if isinstance(initial,dict):
            box=QComboBox()
            for name,value in initial.items():box.addItem(name,value)
            box.setCurrentIndex(max(0,box.findData(bounds[0])))
            readers.append(box.currentData)
        else:
            if label=="Order (1-8)":
                initial,bounds=int(initial),(1,8,int)
            if label=="Order (1-12)":
                initial,bounds=int(initial),(1,12,int)
            if len(bounds)==3:
                box=QSpinBox()
            else:
                box=CompactNumber()
                box.setDecimals(6)
            box.setRange(*bounds[:2])
            box.setValue(initial)
            readers.append(box.value)
        box.setAccessibleName(label)
        box.setMinimumWidth(155)
        form.addRow(label,box)
    error=QLabel()
    error.setWordWrap(True)
    error.setStyleSheet("color:#ba452c")
    error.hide()
    layout.addWidget(error)
    dismiss=QDialogButtonBox.Close if on_apply else QDialogButtonBox.Cancel
    buttons=QDialogButtonBox(QDialogButtonBox.Apply | dismiss)
    from .qt_filter_info import info_button
    info_button(buttons,title,lambda:tuple(read() for read in readers),example_rate)
    layout.addWidget(buttons)
    buttons.rejected.connect(dialog.reject)
    result=None
    def apply():
        nonlocal result
        values=tuple(read() for read in readers)
        try:
            if validate:validate(values)
            if on_apply:
                on_apply(values)
                error.hide()
                return
        except (ValueError,KeyError,RuntimeError) as exc:
            error.setText(str(exc))
            error.show()
            return
        result=values
        dialog.accept()
    confirm=buttons.button(QDialogButtonBox.Apply)
    confirm.setDefault(True)
    confirm.clicked.connect(apply)
    try:
        if dialog.exec():return result
    finally:
        dialog.deleteLater()
