"""Qt adapter: explicit per-channel processing controls and independent undo."""
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QMenu, QInputDialog, QListWidgetItem, QWidget, QLabel, QSizePolicy
from echodzpro.processing import Operation, PARAMS
from echodzpro import radar_filters as radar
from echodzpro.horizon_layers import Frozen, MUTES
from echodzpro.trace_qc import Selection, QC
from echodzpro import filters1d, gains, spatial, migration
from echodzpro.domain import Modality
from echodzpro.readers.io import Cancelled
from .icons import tool_icon
from .qt_filter_form import parameters


def check_airborne_processing(window, profile, stack):
    from .qt_export import ExportDialog

    samples, traces = profile.shape
    width = max(1, min(32, 1_000_000 // samples))
    fs = filters1d.sample_rate(profile)

    def job(token, progress):
        for start in range(0, traces, width):
            token.check()
            columns = slice(start, start + width)
            stack.evaluate(profile.amplitudes[:, columns], profile.valid_mask[:, columns],
                           fs=fs, records=profile.record_ids[columns], check=token.check)
            progress(min(start + width, traces), traces)

    dialog = ExportDialog(job, window)
    dialog.setWindowTitle("Airborne radar processing")
    dialog.label.setText("Checking processing on native traces...")
    try:
        dialog.execute()
        dialog.worker.token.check()
    finally:
        dialog.deleteLater()


class ProcessingPanel:
    def __init__(self, widget, layout, window):
        self.widget=widget
        self.window=window
        self.buttons={}
        self.parameter_memory={}
        self.airborne_parameter_memory={}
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
        menu=self.menu=QMenu("P&rocessing",window)
        self.filter_menu=menu.addMenu("1D Filter")
        self.spatial_menu=menu.addMenu("2D Filter")
        self.gain_menu=menu.addMenu("Gain")
        self.horizon_menu = menu.addMenu("Horizon filters")
        self.horizon_menu.addAction("Flatten preview...", self.flatten_preview)
        self.qc_menu = menu.addMenu("Trace QC")
        for method in QC:
            self.qc_menu.addAction(method+"...", lambda checked=False,m=method:self.exclude(m))
        self.migration_menu = menu.addMenu("Time migration")
        self.radar_actions = []
        self.seismic_actions = list(self.qc_menu.actions())
        for op in Operation:
            if op in radar.PARAMS:
                target = (self.gain_menu if op in radar.GAINS else self.qc_menu if op in radar.QC
                          else self.spatial_menu if op in radar.GRID else self.filter_menu)
                action = target.addAction(str(op),lambda checked=False,o=op:self.add(o))
                self.radar_actions.append(action)
                continue
            if op in migration.PARAMS:
                self.migration_menu.addAction(str(op)+"...",lambda checked=False,o=op:self.add(o))
                continue
            if op in spatial.PARAMS:
                target = self.qc_menu if op in spatial.DROPOUT else self.spatial_menu
                self.seismic_actions.append(target.addAction(str(op),lambda checked=False,o=op:self.add(o)))
                continue
            if op is Operation.EXCLUDE:continue
            if op in MUTES:
                self.horizon_menu.addAction(str(op)+"...", lambda checked=False,o=op:self.add(o))
                continue
            target=self.filter_menu if op in filters1d.PARAMS else self.gain_menu if op in gains.PARAMS else menu
            action = target.addAction("Gain (scalar)" if op is Operation.GAIN else str(op),lambda checked=False,o=op:self.add(o))
            if op in PARAMS or op is Operation.GAIN:
                self.seismic_actions.append(action)
            if op is Operation.OFFSET:
                self.offset_action = action
        menu.addSeparator()
        from .qt_filter_info import show_info
        self.info_action=menu.addAction("Filter Info...",lambda:show_info(window))
        self.paste_action=menu.addAction("Paste filters from...",self.paste_filters)
        self.save_preset = menu.addAction("Save filter preset...",lambda: self.preset(True))
        self.load_preset = menu.addAction("Append filter preset...",lambda: self.preset(False))
        self.compare_action = menu.addAction("Before / after last visible filter...", self.compare)
        # Keep submenu QAction wrappers alive in PySide6.
        self.menu_actions=menu.actions()
        add.setMenu(menu)
        add.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        button("rename","Edit layer parameter",self.edit)
        button("delete","Delete layer",self.delete)
        row.addStretch(1)
        self.widget.currentItemChanged.connect(lambda *_:self.enable())
        self.widget.itemSelectionChanged.connect(self.highlight)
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
        self.highlight()

    def highlight(self):
        for i in range(self.widget.count()):
            item=self.widget.item(i)
            row=self.widget.itemWidget(item)
            if row is None:continue
            selected=item.isSelected()
            hidden=row.property("hiddenLayer")
            background="#b7dcff" if selected else "#fbe8dc" if hidden else "transparent"
            border="#1765ad" if selected else "transparent"
            text="#843912" if hidden else "#12324c" if selected else "palette(text)"
            row.setStyleSheet(
                f"QWidget#layerRow {{background:{background}; border-left:3px solid {border};}}"
                f"QLabel {{color:{text}; font-weight:{600 if selected else 400};}}"
            )

    @staticmethod
    def layer_label(layer):
        value=layer.value
        if isinstance(value, Selection):
            return f"Exclude {len(value.records)} traces ({value.method}, ORIGINAL)"
        if layer.operation in migration.PARAMS:
            return (f"{layer.operation} {value[0]:g} m/s, aperture +/-{value[1]:g} m, "
                    f"{migration.MODELS[int(value[3])]}, offset {value[4]:g} m")
        if layer.operation is Operation.TOP:
            state="awaiting picking" if value.waiting else "frozen"
            return f"Top Mute P{value.ids[0]} ({state}, {value.shape}, {value.taper:g} ms)"
        if isinstance(value,Frozen):
            ids = ", ".join(f"P{i}" for i in value.ids)
            return f"{layer.operation} {ids} (frozen, taper {value.taper:g} ms, width {value.width:g} ms)"
        if layer.operation in radar.PARAMS:
            units = ("MHz","MHz","MHz") if layer.operation==radar.BAND else tuple(
                "ns" if "(ns)" in label else "MHz" if "(MHz)" in label else "%" if "%" in label else ""
                for label in radar.PARAMS[layer.operation])
            details = ", ".join(f"{x:g} {unit}".strip() for x,unit in zip(value,units))
            return f"{layer.operation} {details}".strip()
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
        row.setObjectName("layerRow")
        row.setProperty("hiddenLayer",not visible)
        layout=QHBoxLayout(row);layout.setContentsMargins(2,1,2,1);layout.setSpacing(3)
        def control(key,icon,enabled):
            button=QToolButton(row)
            button.setObjectName(key+"LayerButton")
            button.setIcon(tool_icon(icon))
            button.setToolTip("Toggle layer "+key)
            if icon in ("unlock","hidden"):
                color="#8ce0b9" if icon=="unlock" else "#ffad78"
                button.setStyleSheet(f"QToolButton {{background:{color}; border-radius:3px; padding:2px;}}")
                button.setToolTip("Unlocked - click to lock" if icon=="unlock" else "Hidden - click to show")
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
        self.menu.setEnabled(h is not None)
        self.buttons["add"].setEnabled(h is not None)
        p=self.profile()
        seismic=p is not None and p.modality is Modality.SEISMICS
        ground = p is not None and p.modality is Modality.GPR
        airborne = p is not None and p.modality is Modality.AIRBORNE
        for action in self.radar_actions:
            action.setVisible(ground or (airborne and action.text() in radar.AIRBORNE_OPERATIONS))
        for action in self.seismic_actions:
            action.setVisible(not (ground or airborne))
        self.offset_action.setVisible(not airborne)
        for menu in (self.spatial_menu, self.horizon_menu, self.qc_menu, self.migration_menu):
            menu.menuAction().setVisible(not airborne)
        self.filter_menu.setEnabled(seismic or ground or airborne)
        self.gain_menu.setEnabled(seismic or ground or airborne)
        self.horizon_menu.setEnabled(seismic)
        self.qc_menu.setEnabled(seismic or ground)
        self.spatial_menu.setEnabled(seismic or ground)
        self.migration_menu.setEnabled(seismic)
        self.paste_action.setEnabled(seismic and bool(self.paste_sources()))
        self.save_preset.setEnabled(seismic and bool(h.current.layers))
        self.load_preset.setEnabled(seismic)
        self.compare_action.setEnabled((seismic or ground) and any(l.visible for l in h.current.layers))
        for key in ("rename","delete"): self.buttons[key].setEnabled(l is not None and not l.locked)

    def preset(self, saving):
        from PySide6.QtCore import QSaveFile, QIODevice
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from echodzpro import filter_presets
        pattern = "EchoDZPRO filter preset (*.efilters.json)"
        try:
            if saving:
                data = filter_presets.encode(self.history().current)
                name,_ = QFileDialog.getSaveFileName(self.window,"Save filter preset","filters.efilters.json",pattern)
                if not name:
                    return
                if not name.lower().endswith(".efilters.json"):
                    name += ".efilters.json"
                    from pathlib import Path
                    if Path(name).exists() and QMessageBox.question(
                            self.window,"Replace preset?",name,defaultButton=QMessageBox.No) != QMessageBox.Yes:
                        return
                target = QSaveFile(name)
                if not target.open(QIODevice.WriteOnly) or target.write(data) != len(data) or not target.commit():
                    raise OSError(target.errorString())
                self.window.statusBar().showMessage("Filter preset saved.",5000)
            else:
                if self.window.plot.picking_tool.mode is not None:
                    raise ValueError("Commit or cancel picking before appending filters.")
                name,_ = QFileDialog.getOpenFileName(self.window,"Append filter preset","",pattern)
                if name:
                    recipe = filter_presets.read(name)
                    self.command(lambda s:s.paste(recipe),"Append filter preset")
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self.window,"Filter preset",str(exc))

    def compare(self):
        from PySide6.QtCore import QRectF
        from PySide6.QtWidgets import QDialog, QVBoxLayout, QDialogButtonBox
        import pyqtgraph as pg
        from echodzpro.processing import Stack
        from .viewer import render_frame
        plot = self.window.plot
        stack = self.history().current
        last = next((i for i in reversed(range(len(stack.layers))) if stack.layers[i].visible),None)
        if last is None:
            return
        ranges = plot.getViewBox().viewRange()
        dialog = QDialog(self.window)
        dialog.resize(1000,650)
        dialog.setWindowTitle("Compare — " + self.layer_label(stack.layers[last]))
        layout = QVBoxLayout(dialog)
        try:
            for label,recipe in (("Before",Stack(stack.layers[:last],stack.next_id)),("After",stack)):
                frame = render_frame(plot.profile,plot.display_geometry,ranges,processing=recipe)
                if frame is None:
                    raise ValueError("No samples in this viewport.")
                layout.addWidget(QLabel(label + (" (reduced preview)" if frame.reduced else "")))
                view = pg.PlotWidget()
                layout.addWidget(view)
                view.hideAxis("bottom")
                view.hideAxis("left")
                view.setMouseEnabled(x=False,y=False)
                view.setMenuEnabled(False)
                view.hideButtons()
                view.invertY(True)
                image = pg.ImageItem(axisOrder="row-major")
                view.addItem(image)
                image.setLookupTable(plot.image.lut)
                image.setImage(-frame.data if plot.seismic_display.reverse_polarity else frame.data,
                               autoLevels=False,levels=plot.image.levels)
                image.setRect(QRectF(*frame.rect))
                view.setRange(xRange=ranges[0],yRange=ranges[1],padding=0)
            close = QDialogButtonBox(QDialogButtonBox.Close)
            close.rejected.connect(dialog.reject)
            layout.addWidget(close)
            dialog.exec()
        except (ValueError,RuntimeError,MemoryError) as exc:
            self.window.statusBar().showMessage(str(exc),10000)
        finally:
            dialog.deleteLater()

    def command(self,op,label="Edit processing layer"):
        if isinstance(op,str):
            self.window._history_step(op)
            return
        h=self.history()
        if h is None:return
        try:
            before=h.current
            profile = self.profile()
            def checked(s):
                result=op(s)
                result.validate_profile(profile)
                if profile.modality is Modality.AIRBORNE and any(l.visible for l in result.layers):
                    check_airborne_processing(self.window, profile, result)
                    if self.profile() is not profile or self.history() is not h:
                        raise ValueError("Profile changed. Reopen the filter.")
                if profile.modality is Modality.GPR and any(l.visible for l in result.layers):
                    from .qt_gpr import compute_radar
                    output = compute_radar(self.window,profile,result)
                    if self.profile() is not profile or self.history() is not h:
                        raise ValueError("Profile changed. Reopen the filter.")
                    cache = self.window.plot._preview_cache
                    if output.nbytes <= cache.max_bytes:
                        cache.bind(profile,result)
                        output.setflags(write=False)
                        cache.radar_result = output
                        cache.used = output.nbytes
                return result
            after=h.apply(checked)
            if after is not before:
                self.window._record_change(label,h,before,after,picking=False)
                self.window._dirty=True
                self.window.refresh()
                return True
        except Cancelled:
            self.window.statusBar().showMessage("Radar processing cancelled. Layers unchanged.",10000)
        except (ValueError,TypeError,KeyError,RuntimeError,MemoryError,ArithmeticError) as exc:
            self.window.statusBar().showMessage(str(exc),10000)

    def _publisher(self,op,previous):
        p=self.profile()
        target=self.selected().id if previous is not None else None
        history=self.history()

        def publish(values):
            nonlocal target
            if history is not self.history() or p is not self.profile():
                raise ValueError("Profile changed. Reopen the filter.")
            if target is None:
                changed=self.command(lambda stack:stack.add(op,values),"Add "+str(op))
            else:
                if history.current.get(target).value==values:
                    return
                changed=self.command(lambda stack:stack.properties(target,value=values),"Edit "+str(op))
            if not changed:
                raise ValueError(self.window.statusBar().currentMessage() or "Filter could not be applied.")
            if target is None:
                target=history.current.layers[-1].id
                self.widget.setCurrentRow(0)
            if op in PARAMS:self._memory()[op]=values

        return publish

    def _memory(self):
        if self.profile().modality is Modality.AIRBORNE:
            return self.airborne_parameter_memory
        return self.parameter_memory

    def filter_values(self,op,previous=None):
        if op in migration.PARAMS:
            from .qt_migration import configure
            return configure(self,op,previous)
        try:
            p=self.profile();fs=filters1d.sample_rate(p)
            module=radar if op in radar.PARAMS else spatial if op in spatial.PARAMS else gains if op in gains.PARAMS else filters1d
            choose_band = p.modality is Modality.AIRBORNE and op in (radar.BAND, radar.BUTTER)
            defaults = (0., 0., 4 if op == radar.BUTTER else 0.) if choose_band else module.defaults(op,fs,p.shape[0])
            initial=self._memory().get(op,defaults) if previous is None else previous
            if previous is None:
                try:module.validate(op,initial,fs,p.shape[0])
                except ValueError:initial=defaults
            if op==gains.HORIZONTAL:gains.profile_distance(p)
            lo,hi=gains.BOUNDS[op] if op in gains.PARAMS else ((0.,)*len(initial),(1e12,)*len(initial))
            publish=self._publisher(op,previous)
            note = (f"Interval {1e9/fs:g} ns   |   Nyquist {fs/2e6:g} MHz" if op in radar.PARAMS
                    else f"Sample rate {fs:g} Hz   |   Nyquist {fs/2:g} Hz")
            if choose_band:
                note += "\nEnter the low and high frequencies for this acquisition."
            return parameters(self.window,op,list(zip(PARAMS[op],initial,lo,hi)),note,
                              lambda values:module.validate(op,values,fs,p.shape[0]),on_apply=publish,example_rate=fs)
        except (ValueError,TypeError) as exc:
            self.window.statusBar().showMessage(str(exc),10000)
            return None

    def exclude(self, method):
        from PySide6.QtWidgets import QMessageBox
        p = self.profile()
        if p is None or p.modality is not Modality.SEISMICS:return
        fields=[]
        if method in ("Similar waveform","Exclude record"):
            fields.append(("Trace position (0-based)",0,0,p.shape[1]-1,int))
        if method != "Exclude record":
            corr = method == "Similar waveform"
            label = {"Weak RMS":"Maximum RMS", "High RMS":"Minimum RMS",
                     "Clipping":"Absolute clipping threshold", "Similar waveform":"Minimum signed correlation"}[method]
            fields.append((label,.95 if corr else 0.,0.,1. if corr else 1e12))
        values=parameters(self.window,method,fields,"Trace QC | ORIGINAL")
        if values is None:return
        example=values[0] if method in ("Similar waveform","Exclude record") else None
        threshold=values[-1] if method!="Exclude record" else 0.
        try:
            value = Selection.select(p,method,threshold,example)
        except ValueError as exc:
            self.window.statusBar().showMessage(str(exc),10000)
            return
        summary = ", ".join(map(str,value.records[:10]))
        answer = QMessageBox.question(self.window, "Trace QC",
            f"Mask {len(value.records)} of {p.shape[1]} traces as NoData?\n"
            f"First record IDs: {summary}\nNo samples will be interpolated.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel)
        if answer == QMessageBox.StandardButton.Yes:
            self.command(lambda s:s.add(Operation.EXCLUDE,value),"Exclude traces")

    def top_values(self,previous=None):
        catalog=self.window.session.active.catalog
        options={f"P{h.id} {h.name}":h.id for h in catalog.horizons}
        shapes={k:k for k in ("linear","exponential","cosine")}
        values=parameters(self.window,"Top Mute",[
            ("Destination bottom horizon",options,previous.ids[0] if previous else next(iter(options))),
            ("Transition",shapes,previous.shape if previous else "exponential"),
            ("Transition width (ms)",previous.taper if previous else 5.,0.,1e6)])
        if values is None:return
        bottom,shape,width=values
        return Frozen.capture(catalog,[bottom],width,shape=shape)

    def horizon_values(self, op):
        if op is Operation.TOP:return self.top_values()
        catalog=self.window.session.active.catalog
        ids=[self.window.session.selected_horizon.id]
        fields=[]
        if op is Operation.BETWEEN:
            options={f"P{h.id} {h.name}":h.id for h in catalog.horizons if h.id!=ids[0]}
            if not options:raise ValueError("Pick a second horizon first.")
            fields.append(("Lower horizon",options,next(iter(options))))
        if op is Operation.BAND:fields.append(("Half-width (ms)",1.,.000001,1e6))
        fields.append(("Cosine taper (ms)",0.,0.,1e6))
        values=parameters(self.window,op,fields,
                          f"Freeze P{ids[0]}. Missing or crossed picks leave traces unchanged.")
        if values is None:return
        if op is Operation.BETWEEN:ids.append(values[0])
        return Frozen.capture(catalog,ids,values[-1],values[0] if op is Operation.BAND else 0.)

    def flatten_preview(self):
        import numpy as np
        import pyqtgraph as pg
        from PySide6.QtWidgets import QDialog, QVBoxLayout
        from PySide6.QtCore import QRectF
        e = self.window.session.active
        if not e or e.profile.modality is not Modality.SEISMICS:return
        try:
            ref = Frozen.capture(e.catalog, [self.window.session.selected_horizon.id])
            ns, nt = e.profile.shape
            cols = np.linspace(0,nt-1,min(nt,1500),dtype=int)
            samples = np.linspace(0,ns-1,min(ns,1024),dtype=int)
            result = ref.flatten(e.profile, cols, samples)
            if not np.isfinite(result).any():raise ValueError("No supported picks at preview resolution.")
        except ValueError as exc:
            self.window.statusBar().showMessage(str(exc),10000)
            return
        dialog = QDialog(self.window)
        dialog.setWindowTitle(f"Flatten preview | ORIGINAL | P{ref.ids[0]}")
        dialog.resize(900,500)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Relative TWT below horizon. Blank columns indicate missing picks. Preview only."))
        plot = pg.PlotWidget()
        layout.addWidget(plot)
        plot.invertY()
        plot.setLabel("bottom","Trace position (0-based)")
        plot.setLabel("left","Relative TWT",units="ms")
        image = pg.ImageItem(result,axisOrder="row-major")
        dx = (nt-1)/max(1,len(cols)-1) if nt>1 else 1
        dy = (ns-1)*ref.dt/(len(samples)-1)
        image.setRect(QRectF(-dx/2,-dy/2,len(cols)*dx,len(samples)*dy))
        plot.addItem(image)
        try:dialog.exec()
        finally:dialog.deleteLater()

    def add(self,op):
        if op in MUTES:
            try:value = self.horizon_values(op)
            except ValueError as exc:
                self.window.statusBar().showMessage(str(exc),10000)
                return
            if value is not None and self.command(lambda s:s.add(op,value),"Add "+str(op)):
                self.widget.setCurrentRow(0)
            return
        if op in PARAMS:
            value=self.filter_values(op)
            if value is not None:
                if self.command(lambda s:s.add(op,value),"Add "+str(op)+" layer"):
                    self._memory()[op]=value
                    self.widget.setCurrentRow(0)
            return
        publish=self._publisher(op,None)
        initial=1. if op is Operation.GAIN else 0.
        parameters(self.window,op,[("Value",initial,-1e12,1e12)],on_apply=lambda values:publish(values[0]))

    def edit(self):
        l=self.selected()
        if l is None or l.locked:return
        if l.operation in PARAMS and not PARAMS[l.operation]:return
        if l.operation is Operation.EXCLUDE:
            self.window.statusBar().showMessage("Frozen QC selection. Remove and select again to change IDs.",10000)
            return
        if l.operation is Operation.TOP:
            try:value=self.top_values(l.value)
            except ValueError as exc:
                self.window.statusBar().showMessage(str(exc),10000)
                return
            if value is not None:self.command(lambda s:s.properties(l.id,value=value),"Edit Top Mute")
            return
        if l.operation in MUTES:
            from dataclasses import replace
            taper, ok = QInputDialog.getDouble(self.window, str(l.operation), "Cosine taper (ms)",
                                                l.value.taper, 0., 1e6, 6)
            if ok:self.command(lambda s:s.properties(l.id,value=replace(l.value,taper=taper)),"Edit taper")
            return
        if l.operation in PARAMS:
            value=self.filter_values(l.operation,l.value)
            if value is not None and self.command(lambda s:s.properties(l.id,value=value),"Edit "+str(l.operation)+" layer"):
                self._memory()[l.operation]=value
            return
        publish=self._publisher(l.operation,l.value)
        parameters(self.window,l.operation,[("Value",l.value,-1e12,1e12)],on_apply=lambda values:publish(values[0]))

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
        catalog=self.window.session.active.catalog
        fields=[("Source profile",dict(zip(names,range(len(names)))),0)]
        if any(l.operation is Operation.TOP for e in sources for l in e.processing.layers):
            options={f"P{h.id} {h.name}":h.id for h in catalog.horizons}
            fields.append(("Destination bottom (Top Mute only)",options,next(iter(options))))
        values=parameters(self.window,"Paste filters",fields)
        if values is None:return
        source=sources[values[0]]
        bottom=values[1] if any(l.operation is Operation.TOP for l in source.processing.layers) else None
        self.command(lambda s:s.paste(source.processing,destination=catalog,bottom_id=bottom),
                     "Paste filters from "+source.path.name)

    def properties(self,key):
        l=self.selected()
        if l and key=="visible" and l.operation is Operation.TOP and l.value.waiting:
            def activate(stack):
                value=Frozen.capture(self.window.session.active.catalog,l.value.ids,l.value.taper,
                                     shape=l.value.shape)
                return stack.properties(l.id,value=value,visible=True)
            self.command(activate,"Activate Top Mute on destination picks")
        elif l:self.command(lambda s:s.properties(l.id,**{key:not getattr(l,key)}),"Change layer "+key)

    def delete(self):
        l=self.selected()
        if l:self.command(lambda s:s.remove(l.id),"Delete "+str(l.operation)+" layer")

    def move(self,delta):
        l=self.selected()
        if l:self.command(lambda s:s.move(l.id,delta),"Move "+str(l.operation)+" layer")
