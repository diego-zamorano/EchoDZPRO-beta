"""Qt adapter: explicit per-channel processing controls and independent undo."""
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QMenu, QInputDialog, QListWidgetItem, QWidget, QLabel, QSizePolicy
from echodzpro.processing import Operation, PARAMS
from echodzpro import filters1d, gains
from echodzpro.domain import Modality
from .icons import tool_icon

class ProcessingPanel:
    def __init__(self, widget, layout, window):
        self.widget=widget
        self.window=window
        self.buttons={}
        self.parameter_memory={}
        layout.insertStretch(0,1)
        widget.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Maximum)
        widget.setMinimumHeight(0)
        row=QHBoxLayout()
        row.setSpacing(1)
        layout.addLayout(row)
        def button(key,tooltip,callback):
            b=QToolButton(window)
            b.setIcon(tool_icon(key))
            b.setFixedSize(22,24)
            from PySide6.QtCore import QSize
            b.setIconSize(QSize(15,15))
            b.setToolTip(tooltip)
            b.setAccessibleName(tooltip)
            b.clicked.connect(lambda checked=False:callback())
            row.addWidget(b)
            self.buttons[key]=b
            return b
        add=button("add","Add processing layer",lambda:None)
        menu=QMenu(add)
        self.filter_menu=menu.addMenu("1D-Filter")
        self.gain_menu=menu.addMenu("Gain")
        for op in Operation:
            target=self.filter_menu if op in filters1d.PARAMS else self.gain_menu if op in gains.PARAMS else menu
            target.addAction("Gain (scalar)" if op is Operation.GAIN else str(op),lambda checked=False,o=op:self.add(o))
        menu.addSeparator()
        self.paste_action=menu.addAction("Paste filters from...",self.paste_filters)
        add.setMenu(menu)
        add.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button("rename","Edit layer parameter",self.edit)
        button("stretch_v","Move layer up (later)",lambda:self.move(1))
        button("shrink_v","Move layer down (earlier)",lambda:self.move(-1))
        button("delete","Delete layer",self.delete)
        button("undo","Undo session change",lambda:self.command("undo"))
        button("redo","Redo session change",lambda:self.command("redo"))
        row.addStretch(1)
        self.widget.currentItemChanged.connect(lambda *_:self.enable())
        self.widget.itemDoubleClicked.connect(lambda *_:self.edit())
        self.entry_id=None

    def history(self):
        p=self.window.session.project
        return None if p is None else p.processing_history()

    def selected(self):
        item=self.widget.currentItem()
        h=self.history()
        if item is None or h is None: return None
        id=item.data(Qt.ItemDataRole.UserRole)
        if not id: return None
        try: return h.current.get(id)
        except KeyError: return None

    def refresh(self,entry):
        old=self.widget.currentItem()
        selected=old.data(Qt.ItemDataRole.UserRole) if old and entry and entry.id==self.entry_id else 0
        self.entry_id=entry.id if entry else None
        with QSignalBlocker(self.widget):
            self.widget.clear()
            if entry:
                for layer in reversed(entry.processing.layers):
                    item=self._row(layer.id,self.layer_label(layer),layer.visible,layer.locked)
                    if layer.id==selected:self.widget.setCurrentItem(item)
                orig=self._row(0,"ORIGINAL",True,True)
                if selected==0 or self.widget.currentItem() is None:self.widget.setCurrentItem(orig)
        self.widget.setMaximumHeight(max(0,sum(self.widget.sizeHintForRow(i) for i in range(self.widget.count()))+2*self.widget.frameWidth()))
        self.enable()

    @staticmethod
    def layer_label(layer):
        value=layer.value
        detail=", ".join(f"{x:g}" for x in value) if isinstance(value,tuple) else f"{value:g}"
        return f"{layer.operation} {detail}".strip()

    def profile(self):
        p=self.window.session.project
        return None if p is None else next(e.profile for e in p.entries if e.id==p.active_id)

    def _row(self,id,label,visible,locked):
        item=QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole,id)
        item.setData(Qt.ItemDataRole.UserRole+1,label)
        item.setToolTip(f"{label} | {'Visible' if visible else 'Hidden'} | {'Locked' if locked else 'Unlocked'}")
        self.widget.addItem(item)
        row=QWidget(self.widget)
        row.setAccessibleName(label)
        layout=QHBoxLayout(row);layout.setContentsMargins(2,1,2,1);layout.setSpacing(3)
        def control(key,icon,enabled):
            button=QToolButton(row)
            button.setObjectName(key+"LayerButton")
            button.setIcon(tool_icon(icon))
            button.setToolTip("Toggle layer "+key)
            button.setEnabled(enabled)
            def change():
                self.widget.setCurrentItem(item)
                self.properties(key)
            button.clicked.connect(change)
            layout.addWidget(button)
        control("visible","visibility" if visible else "hidden",bool(id))
        control("locked","lock" if locked else "unlock",bool(id))
        title=QLabel(label,row)
        title.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(title,1)
        item.setSizeHint(row.sizeHint())
        self.widget.setItemWidget(item,row)
        return item

    def enable(self):
        h=self.history(); l=self.selected()
        self.buttons["add"].setEnabled(h is not None)
        p=self.profile()
        seismic=p is not None and p.modality is Modality.SEISMICS
        self.filter_menu.setEnabled(seismic)
        self.gain_menu.setEnabled(seismic)
        self.paste_action.setEnabled(seismic and bool(self.paste_sources()))
        for key in ("rename","delete"): self.buttons[key].setEnabled(l is not None and not l.locked)
        for key,delta in (("stretch_v",1),("shrink_v",-1)):
            enabled=False
            if l is not None and not l.locked:
                a=h.current.layers;i=a.index(l);j=i+delta
                enabled=0<=j<len(a) and not a[j].locked
            self.buttons[key].setEnabled(enabled)
        self.buttons["undo"].setEnabled(self.window.history.can_undo)
        self.buttons["redo"].setEnabled(self.window.history.can_redo)

    def command(self,op,label="Edit processing layer"):
        if isinstance(op,str):
            self.window._history_step(op)
            return
        h=self.history()
        if h is None:return
        try:
            before=h.current
            def checked(s):
                result=op(s)
                result.validate_profile(self.profile())
                return result
            after=h.apply(checked)
            if after is not before:
                self.window._record_change(label,h,before,after,picking=False)
                self.window._dirty=True
                self.window.refresh()
                return True
        except (ValueError,TypeError,KeyError,RuntimeError) as exc:
            self.window.statusBar().showMessage(str(exc),10000)

    def filter_values(self,op,previous=None):
        try:
            p=self.profile();fs=filters1d.sample_rate(p)
            module=gains if op in gains.PARAMS else filters1d
            initial=self.parameter_memory.get(op,module.defaults(op,fs,p.shape[0])) if previous is None else previous
            if previous is None:
                try:module.validate(op,initial,fs,p.shape[0])
                except ValueError:initial=module.defaults(op,fs,p.shape[0])
            if op==gains.HORIZONTAL:gains.profile_distance(p)
            lo,hi=gains.BOUNDS[op] if op in gains.PARAMS else ((0.,)*len(initial),(1e12,)*len(initial))
            values=[]
            for label,v,a,b in zip(PARAMS[op],initial,lo,hi):
                value,ok=QInputDialog.getDouble(self.window,str(op),f"{label}  |  Nyquist: {fs/2:g} Hz",v,a,b,6)
                if not ok:return None
                values.append(value)
            module.validate(op,values,fs,p.shape[0])
            return tuple(values)
        except (ValueError,TypeError) as exc:
            self.window.statusBar().showMessage(str(exc),10000)
            return None

    def add(self,op):
        if op in PARAMS:
            value=self.filter_values(op)
            if value is not None:
                if self.command(lambda s:s.add(op,value),"Add "+str(op)+" layer"):
                    self.parameter_memory[op]=value
                    self.widget.setCurrentRow(0)
            return
        value,ok=QInputDialog.getDouble(self.window,"Add "+str(op),"Value:",
                                      1.0 if op is Operation.GAIN else 0.0,-1e12,1e12,6)
        if ok:
            self.command(lambda s:s.add(op,value),"Add "+str(op)+" layer")
            self.widget.setCurrentRow(0)

    def edit(self):
        l=self.selected()
        if l is None or l.locked:return
        if l.operation in PARAMS:
            value=self.filter_values(l.operation,l.value)
            if value is not None and self.command(lambda s:s.properties(l.id,value=value),"Edit "+str(l.operation)+" layer"):
                self.parameter_memory[l.operation]=value
            return
        value,ok=QInputDialog.getDouble(self.window,"Edit "+str(l.operation),"Value:",l.value,-1e12,1e12,6)
        if ok:self.command(lambda s:s.properties(l.id,value=value),"Edit "+str(l.operation)+" layer")

    def paste_sources(self):
        p=self.window.session.project
        return [] if p is None else [e for e in p.entries if e.id!=p.active_id and e.profile.modality is Modality.SEISMICS and e.processing.layers]

    def paste_filters(self):
        if self.window.plot.picking_tool.mode is not None:
            self.window.statusBar().showMessage("Commit or cancel the current picking before changing layers.",10000)
            return
        sources=self.paste_sources()
        if not sources:return
        names=[f"{e.path.name} [{e.id}]" for e in sources]
        name,ok=QInputDialog.getItem(self.window,"Paste filters from","Select a source profile:",names,0,False)
        if ok:
            source=sources[names.index(name)]
            self.command(lambda s:s.paste(source.processing),"Paste filters from "+source.path.name)

    def properties(self,key):
        l=self.selected()
        if l:self.command(lambda s:s.properties(l.id,**{key:not getattr(l,key)}),"Change layer "+key)

    def delete(self):
        l=self.selected()
        if l:self.command(lambda s:s.remove(l.id),"Delete "+str(l.operation)+" layer")

    def move(self,delta):
        l=self.selected()
        if l:self.command(lambda s:s.move(l.id,delta),"Move "+str(l.operation)+" layer")
