"""Single parameter sheet for processing operations."""
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QVBoxLayout, QFormLayout,
                               QLabel, QComboBox, QDoubleSpinBox, QSpinBox, QListWidget,
                               QListWidgetItem, QWidget)
from PySide6.QtCore import Qt


class CompactNumber(QDoubleSpinBox):
    def textFromValue(self, value):
        locale=self.locale()
        text=super().textFromValue(value)
        if not self.decimals():return text
        return text.rstrip(locale.zeroDigit()).removesuffix(locale.decimalPoint())


class ApplyScope(QWidget):
    def __init__(self, current, entries, *args, parent=None, range_options=None, window=None):
        # Existing callers use ApplyScope(current, entries, dialog); newer
        # callers may add a range-options dictionary before the dialog.
        if len(args)==1:
            if isinstance(args[0],dict):range_options=args[0]
            else:parent=args[0]
        elif len(args)==2:
            range_options,parent=args
        elif len(args)>2:raise TypeError('Invalid ApplyScope arguments.')
        super().__init__(parent)
        self.current = current
        self.entries = entries
        layout = QFormLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.selector = QComboBox()
        self.selector.setObjectName("filterApplyScope")
        self.selector.addItems(("Current profile", "All compatible profiles", "Select profiles..."))
        layout.addRow("Apply to", self.selector)
        self.profiles = QListWidget()
        self.profiles.setObjectName("filterTargetProfiles")
        for entry_id, label in entries:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, entry_id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if entry_id == current else Qt.CheckState.Unchecked)
            self.profiles.addItem(item)
        self.profiles.setMaximumHeight(135)
        self.profiles.hide()
        layout.addRow(self.profiles)
        self.selector.currentIndexChanged.connect(lambda index: self.profiles.setVisible(index == 2))
        self.range_widget=None
        if window is None and parent is not None:
            candidate=parent.parentWidget()
            while candidate is not None and not (hasattr(candidate,'session') and hasattr(candidate,'plot')):
                candidate=candidate.parentWidget()
            window=candidate
        if parent is not None and window is not None:
            from .qt_filter_trace_range import install_filter_cursor_monitor
            install_filter_cursor_monitor(parent,window)
        if range_options is not None:
            self.selector.addItem('Trace range')
            enabled=bool(range_options.get('enabled',False))
            reason=str(range_options.get('reason','This filter does not support trace-range processing.'))
            item=self.selector.model().item(3)
            if item is not None:item.setEnabled(enabled);item.setToolTip(reason)
            if not enabled:
                note=QLabel('Trace range unavailable: '+reason)
                note.setObjectName('filterTraceRangeUnavailable');note.setWordWrap(True)
                layout.addRow(note)
            if enabled and window is not None:
                from .qt_filter_trace_range import TraceRangeWidget
                self.range_widget=TraceRangeWidget(parent,window,current,range_options)
                layout.addRow(self.range_widget);self.range_widget.hide()
                def range_changed(index):
                    if index!=3:self.range_widget.cancel_selection()
                    self.range_widget.setVisible(index==3)
                self.selector.currentIndexChanged.connect(range_changed)

    def selected(self):
        index = self.selector.currentIndex()
        if index == 0:
            return (self.current,)
        if index == 1:
            return tuple(id for id, _ in self.entries)
        if index == 3:
            if self.range_widget is None:raise ValueError('Trace range is unavailable for this filter.')
            return self.range_widget.selection()
        ids = tuple(item.data(Qt.ItemDataRole.UserRole) for item in
                    (self.profiles.item(i) for i in range(self.profiles.count()))
                    if item.checkState() == Qt.CheckState.Checked)
        if not ids:
            raise ValueError("Select at least one destination profile.")
        return ids


def parameters(parent,title,fields,note="",validate=None,on_apply=None,*,example_rate=None,scope=None):
    if not fields and scope is None:
        if validate:validate(())
        return ()
    dialog=QDialog(parent)
    dialog.setObjectName("filterParameters")
    from echodzpro.radar_filters import DISPLAY_NAMES
    from echodzpro.sonar_filters import NAMES as SONAR_NAMES
    dialog.setWindowTitle(SONAR_NAMES.get(title, DISPLAY_NAMES.get(title, str(title))))
    dialog.setMinimumWidth(410)
    from .qt_filter_trace_range import install_filter_cursor_monitor
    install_filter_cursor_monitor(dialog,parent)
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
    scope_widget = ApplyScope(*scope, dialog) if scope is not None else None
    if scope_widget is not None:
        layout.addWidget(scope_widget)
    error=QLabel()
    error.setWordWrap(True)
    error.setStyleSheet("color:#ba452c")
    error.hide()
    layout.addWidget(error)
    from .qt_filter_info import CHOICES, filter_footer
    is_filter = title in CHOICES or on_apply is not None
    dismiss=QDialogButtonBox.Close if is_filter else QDialogButtonBox.Cancel
    buttons=QDialogButtonBox(QDialogButtonBox.Apply | dismiss)
    footer = filter_footer(buttons, title, lambda: tuple(read() for read in readers), example_rate) if is_filter else buttons
    layout.addWidget(footer)
    buttons.rejected.connect(dialog.reject)
    result=None
    def apply():
        nonlocal result
        values=tuple(read() for read in readers)
        try:
            ids = scope_widget.selected() if scope_widget is not None else None
            from .qt_filter_trace_range import TraceRangeSelection
            if validate and (ids is None or isinstance(ids,TraceRangeSelection) or scope_widget.current in ids):
                validate(values)
            if on_apply:
                from .qt_filter_progress import apply_with_progress
                apply_with_progress(parent,lambda: on_apply(values) if scope_widget is None
                                    else on_apply(values,ids),parent=dialog)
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
