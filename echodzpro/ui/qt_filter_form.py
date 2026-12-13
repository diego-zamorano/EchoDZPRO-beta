"""Single parameter sheet for processing operations."""
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QVBoxLayout, QFormLayout,
                               QLabel, QComboBox, QDoubleSpinBox, QSpinBox)


def parameters(parent,title,fields,note="",validate=None):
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
            if label=="Order (1-12)":
                initial,bounds=int(initial),(1,12,int)
            if len(bounds)==3:
                box=QSpinBox()
            else:
                box=QDoubleSpinBox()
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
    buttons=QDialogButtonBox(QDialogButtonBox.Apply | QDialogButtonBox.Cancel)
    layout.addWidget(buttons)
    buttons.rejected.connect(dialog.reject)
    result=None
    def apply():
        nonlocal result
        values=tuple(read() for read in readers)
        try:
            if validate:validate(values)
        except ValueError as exc:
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
