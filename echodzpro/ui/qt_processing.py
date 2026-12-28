"""Qt adapter: explicit per-channel processing controls and independent undo."""
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QHBoxLayout, QToolButton, QMenu, QInputDialog, QListWidgetItem, QWidget, QLabel, QSizePolicy
from echodzpro.processing import Operation, PARAMS
from echodzpro import radar_filters as radar
from echodzpro.horizon_layers import Frozen, MUTES
from echodzpro.trace_qc import Selection, QC
from echodzpro import filters1d, gains, spatial, migration, sonar_filters
from echodzpro.domain import AxisKind, Modality
from echodzpro.readers.io import Cancelled
from .icons import tool_icon
from .qt_filter_form import parameters


def check_airborne_processing(window, profile, stack):
    from .qt_export import ExportDialog

    samples, traces = profile.shape
    width = max(1, min(32, 1_000_000 // samples))
    fs = filters1d.sample_rate(profile)
    distance = stack.distance(profile)

    def job(token, progress):
        if stack.spatial_grid:
            import numpy as np
            from echodzpro import spatial
            for start in range(0,traces,width):
                token.check()
                end=min(start+width,traces)
                spatial.grid(stack,profile,np.arange(samples),np.arange(start,end),check=token.check)
                progress(end,traces)
            return
        for start in range(0, traces, width):
            token.check()
            columns = slice(start, start + width)
            stack.evaluate(profile.amplitudes[:, columns], profile.valid_mask[:, columns],
                           fs=fs, records=profile.record_ids[columns], check=token.check,
                           distance=None if distance is None else distance[columns])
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
        widget.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Expanding)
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
        self.spatial_menu.setToolTipsVisible(True)
        self.equidistant_action=self.spatial_menu.addAction('Make equidistant traces...',self.make_equidistant_traces)
        self.equidistant_action.setObjectName('makeEquidistantTraces')
        self.gain_menu=menu.addMenu("Gain")
        self.gain_menu.setToolTipsVisible(True)
        self.horizon_menu = menu.addMenu("Horizon filters")
        self.horizon_menu.addAction("Flatten preview...", self.flatten_preview)
        self.qc_menu = menu.addMenu("Trace QC")
        self.qc_menu.setToolTipsVisible(True)
        self.radar_dropout_notes = []
        for op in spatial.DROPOUT:
            note = self.qc_menu.addAction(op)
            note.setEnabled(False)
            note.setToolTip("Requires seismic zero-run or RMS dropout calibration. Radar NoData is preserved.")
            self.radar_dropout_notes.append(note)
        for method in QC:
            if method == "Similar waveform":
                self.qc_menu.addAction("Remove Trace By — Waveform Similarity...", self.remove_similar_traces)
            else:
                self.qc_menu.addAction(method+"...", lambda checked=False,m=method:self.exclude(m))
        self.migration_menu = menu.addMenu("Time migration")
        self.migration_actions = {}
        self.airborne_migration_note = self.migration_menu.addAction(
            "Requires a calibrated air/ground travel-time and surface model")
        self.airborne_migration_note.setEnabled(False)
        self.radar_actions = []
        self.sonar_actions = []
        self.segmented_actions = {}
        self.standard_segmentable_actions = {}
        self.radar_spatial_note = self.spatial_menu.addAction("Airborne: GPS-segmented filters require zero header delays")
        self.radar_spatial_note.setEnabled(False)
        self.seismic_actions = [action for action in self.qc_menu.actions() if action not in self.radar_dropout_notes]
        for op in Operation:
            if op in (Operation.TOP,Operation.REFERENCED_DISTANCE,Operation.TIMED_ENERGY,Operation.TIMED_FUNCTION):
                continue
            if op in migration.SIGNED_OPERATIONS:
                continue
            if op is Operation.AIRBORNE_MIGRATION:
                self.migration_actions[op] = self.migration_menu.addAction(
                    str(op)+"...", lambda checked=False, o=op: self.add(o))
                continue
            if op in sonar_filters.PARAMS:
                action = self.filter_menu.addAction(sonar_filters.NAMES[op], lambda checked=False,o=op:self.add(o))
                action.setData(str(op))
                self.sonar_actions.append(action)
                continue
            if op in radar.PARAMS:
                if op in radar.SUPERSEDED:
                    continue
                target = (self.gain_menu if op in radar.GAINS else self.qc_menu if op in radar.QC
                          else self.spatial_menu if op in radar.GRID else self.filter_menu)
                action = target.addAction(radar.DISPLAY_NAMES.get(op, str(op)),lambda checked=False,o=op:self.add(o))
                action.setData(str(op))
                self.radar_actions.append(action)
                continue
            if op in migration.PARAMS:
                self.migration_actions[op] = self.migration_menu.addAction(
                    str(op)+"...", lambda checked=False, o=op: self.add(o))
                continue
            if op in spatial.PARAMS or op in spatial.SEG_PARAMS:
                target = self.qc_menu if op in spatial.DROPOUT else self.spatial_menu
                label={spatial.SEG_MEAN:'Running mean X (GPS segments)',
                       spatial.SEG_SUB:'Subtract running mean X (GPS segments)',
                       spatial.SEG_DIFF:'Trace difference (GPS segments)'}.get(op,str(op))
                action=target.addAction(label,lambda checked=False,o=op:self.add(o))
                self.seismic_actions.append(action)
                if op in spatial.SEG_PARAMS:self.segmented_actions[op]=action
                if op in (spatial.MEAN,spatial.SUB,spatial.DIFF):self.standard_segmentable_actions[op]=action
                continue
            if op is Operation.EXCLUDE:continue
            if op in MUTES:
                self.horizon_menu.addAction(str(op)+"...", lambda checked=False,o=op:self.add(o))
                continue
            target=self.filter_menu if op in filters1d.PARAMS else self.gain_menu if op in gains.PARAMS else menu
            action = target.addAction("Gain (scalar)" if op is Operation.GAIN else str(op),lambda checked=False,o=op:self.add(o))
            action.setData(str(op))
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
        row.addStretch(1)
        button("delete","Delete layer",self.delete)
        self.widget.currentItemChanged.connect(lambda *_:self.enable())
        self.widget.itemSelectionChanged.connect(self.highlight)
        self.widget.itemDoubleClicked.connect(lambda *_:self.edit())
        self.widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.widget.customContextMenuRequested.connect(self.layer_menu)
        self.entry_id=None

    def layer_menu(self, position):
        item = self.widget.itemAt(position)
        entry = self.window.session.active
        if item is None or entry is None:
            return
        layer_id = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self.widget)
        action = menu.addAction("Export", lambda: self.export_layer(entry, layer_id))
        action.setEnabled(entry.profile.modality in (Modality.SEISMICS, Modality.GPR, Modality.AIRBORNE,
                                                     Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU))
        try:
            menu.exec(self.widget.viewport().mapToGlobal(position))
        finally:
            menu.deleteLater()

    def export_layer(self, entry, layer_id):
        from pathlib import Path
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        from echodzpro.layer_export import export_layer
        from .qt_export import ExportDialog, _export_source_reference, variable_segy_notice

        profile = entry.profile
        if profile.modality in (Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU):
            from echodzpro.exports import export_profile_png
            from echodzpro.layer_export import stack_at_layer
            suggested=entry.path.with_name(f"{entry.path.stem}_{'original' if layer_id == 0 else f'layer_{layer_id}'}.png")
            filename,_=QFileDialog.getSaveFileName(self.window,'Export selected RSD channel as PNG',str(suggested),'PNG (*.png)')
            if not filename:return
            path=Path(filename)
            if not path.suffix:path=path.with_suffix('.png')
            try:
                if path.suffix.lower()!='.png':raise ValueError('Choose a PNG filename.')
                if profile.modality is Modality.SIDEVU and profile.amplitude_unit.startswith('raw 3-byte'):
                    if QMessageBox.question(self.window,'Provisional SideVu amplitudes',
                        'This exports one selected SideVu channel using the unvalidated legacy 16-bit interpretation. Continue?',
                        QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,
                        QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
                stack=stack_at_layer(entry.processing,layer_id)
                plot=self.window.plot
                dialog=ExportDialog(lambda token,progress:export_profile_png(
                    profile,path,palette_name=plot._palette,display_levels=plot._levels,
                    inverse=plot._palette_inverse,token=token,processing=stack),self.window)
                try:result=dialog.execute()
                finally:dialog.deleteLater()
                self.window.statusBar().showMessage(f'Export saved: {result}')
            except Cancelled:
                self.window.statusBar().showMessage('Export cancelled.')
            except (OSError,ValueError,RuntimeError) as exc:
                QMessageBox.warning(self.window,'Export failed',str(exc))
            return

        formats = {"SEG-Y (*.sgy)": ".sgy"}
        radar_profile = profile.modality in (Modality.GPR, Modality.AIRBORNE)
        if radar_profile:
            formats = {"Radar SEG-Y Rev 2.1 (*.sgy)": ".sgy", "Radar TXT table (*.txt)": ".txt",
                       "Native radar NPZ (*.npz)": ".npz"}
        if profile.source.stream == "bubbles:txt":
            formats["Bubbles TXT (*.txt)"] = ".txt"
        if profile.source.stream.startswith(("reflex:", "air:reflex:")):
            suffix = entry.path.suffix.lower()
            formats[f"ReflexW (*{suffix})"] = suffix
        default = next(iter(formats.values()))
        name = f"{entry.path.stem}_{'original' if layer_id == 0 else f'layer_{layer_id}'}{default}"
        title = "Export radar layer (preserves ns and NoData)" if radar_profile else "Export layer"
        file, choice = QFileDialog.getSaveFileName(self.window, title, name, ";;".join(formats))
        if not file:
            return
        suffix = formats.get(choice, default)
        path = Path(file)
        if not path.suffix or (path.name == name and suffix != default):
            path = path.with_suffix(suffix)
        try:
            if path.suffix.lower() != suffix:
                raise ValueError("Output filename extension does not match the chosen format.")
            precision = ("IEEE Float64 and a fractional sample interval. Use a reader that "
                         "supports SEG-Y Rev 2.1. The exact radar time origin and CRS are stored in "
                         "EchoDZPRO metadata." if radar_profile else "IEEE Float32.")
            variable=profile.segy_delays_ms is not None
            if suffix == '.sgy' and not radar_profile and not variable:
                from echodzpro.segy_export import seismic_export_revision
                if seismic_export_revision(profile)==2:
                    precision += ' This sampling requires SEG-Y Rev 2.1; external compatibility varies.'
            message=(variable_segy_notice(layer_id==0) if variable else
                     f"The layer is written as {precision} External readers that ignore the extended validity mask will display missing samples as zeros.")
            if suffix == ".sgy" and QMessageBox.question(
                self.window, "Export SEG-Y", message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            ) != QMessageBox.StandardButton.Yes:
                return
            crs = _export_source_reference(self.window, profile)
            if suffix == ".txt" and not radar_profile and profile.coordinates is not None and profile.coordinates.crs is None:
                from .coordinate_settings import key
                if not self.window.track_plot.map_settings.contains(key(profile)):
                    # Preserve the native TXT geometry and its usual map interpretation.
                    crs = None
            dialog = ExportDialog(lambda token, progress: export_layer(
                entry, layer_id, path, source_crs=crs, token=token, progress=progress), self.window)
            try:
                result = dialog.execute()
            finally:
                dialog.deleteLater()
            self.window.statusBar().showMessage(f"Export saved: {result}")
        except Cancelled:
            self.window.statusBar().showMessage("Export cancelled.")
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.warning(self.window, "Export failed", str(exc))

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
        label=ProcessingPanel._layer_label_base(layer)
        if layer.trace_range is not None:
            label+=f' [traces {layer.trace_range.first}–{layer.trace_range.last}]'
        return label

    @staticmethod
    def _layer_label_base(layer):
        value=layer.value
        if layer.operation is Operation.REFERENCED_DISTANCE:
            return f"X-distance decay {value[0]:g} dB/100 m"
        if layer.operation in (Operation.TIMED_ENERGY,Operation.TIMED_FUNCTION):
            label='Energy decay' if layer.operation is Operation.TIMED_ENERGY else 'Gain function'
            return f"{label} {', '.join(f'{x:g}' for x in value)}"
        if layer.operation is Operation.AIRBORNE_MIGRATION:
            return f"{layer.operation} P{value.horizon_id}, {value.velocity:g} m/ns, aperture ±{value.aperture:g} m"
        if isinstance(value, Selection):
            return f"Exclude {len(value.records)} traces ({value.method}, ORIGINAL)"
        if layer.operation in migration.GPR_OPERATIONS:
            return f"{layer.operation} {value[0]:g} m/ns, aperture ±{value[3]:g} m"
        if layer.operation in migration.PARAMS:
            return (f"{layer.operation} {value[0]:g} m/s, aperture +/-{value[1]:g} m, "
                    f"{migration.MODELS[int(value[3])]}, offset {value[4]:g} m")
        if layer.operation is Operation.TOP:
            state="awaiting picking" if value.waiting else "frozen"
            return f"Top Mute P{value.ids[0]} ({state}, {value.shape}, {value.taper:g} ms)"
        if isinstance(value,Frozen):
            if layer.operation in (Operation.ABOVE,Operation.BELOW) and getattr(value,'fixed_time',None) is not None:
                return f"{layer.operation} {value.fixed_time:g} ms ({value.shape}, {value.taper:g} ms)"
            ids = ", ".join(f"P{i}" for i in value.ids)
            return f"{layer.operation} {ids} (frozen, taper {value.taper:g} ms, width {value.width:g} ms)"
        if layer.operation in radar.PARAMS:
            units = ("MHz","MHz","MHz") if layer.operation==radar.BAND else tuple(
                "ns" if "(ns)" in label else "MHz" if "(MHz)" in label else "%" if "%" in label
                else "dB/µs" if "(dB / µs)" in label else "dB" if "(dB)" in label else ""
                for label in radar.PARAMS[layer.operation])
            details = ", ".join(f"{x:g} {unit}".strip() for x,unit in zip(value,units))
            return f"{radar.DISPLAY_NAMES.get(layer.operation, layer.operation)} {details}".strip()
        if layer.operation in sonar_filters.PARAMS:
            return f"{sonar_filters.NAMES[layer.operation]} {value[0]:g}"
        detail=", ".join(f"{x:g}" for x in value) if isinstance(value,tuple) else f"{value:g}"
        return f"{layer.operation} {detail}".strip()

    def profile(self):
        p=self.window.session.project
        return None if p is None else next(e.profile for e in p.entries if e.id==p.active_id)

    def make_equidistant_traces(self):
        from .qt_equidistant_controller import run_equidistant
        run_equidistant(self.window)

    def remove_similar_traces(self):
        """Visual waveform selection against the currently visible processing."""
        import os
        import tempfile
        from PySide6.QtWidgets import QDialog, QMessageBox
        from echodzpro.projects.cut import prepare_remove_traces,commit_remove_traces,install
        from echodzpro.similar_traces import select_similar
        from .qt_export import ExportDialog
        from .qt_similar_traces import SimilarTracesDialog
        from .viewer import geometry,render_frame
        project=self.window.session.project
        entry=self.window.session.active
        if project is None or entry is None or entry.profile.modality is not Modality.SEISMICS:return
        p=entry.profile;history=project.processing_history(entry.id);stack=history.current
        def is_current():
            return (self.window.session.project is project and project.active_id==entry.id and
                    self.profile() is p and project.processing_history(entry.id) is history and history.current is stack)
        def prepare_preview(token,progress):
            progress(0,1)
            result=render_frame(p,geometry(p),max_samples=512,max_traces=1200,
                                processing=stack,check=token.check)
            token.check();progress(1,1)
            return result
        preview=ExportDialog(prepare_preview,self.window)
        preview.setWindowTitle('Remove Trace By');preview.label.setText('Preparing full-profile preview...')
        try:
            frame=preview.execute();preview.worker.token.check()
            if frame is None or not is_current():raise ValueError('The profile changed. Reopen this tool.')
        except Cancelled:
            return
        except (ValueError,RuntimeError,MemoryError,OSError) as exc:
            QMessageBox.warning(self.window,'Remove Trace By',str(exc));return
        finally:preview.deleteLater()
        def compute(examples,threshold,token,progress):
            return select_similar(p,stack,examples,.8 if threshold is None else threshold,
                                  auto=threshold is not None,check=token.check,progress=progress)
        dialog=SimilarTracesDialog(p,frame,compute,self.window,is_current=is_current)
        note=dialog.layout().itemAt(0).widget()
        note.setText(note.text()+' Removing traces closes the gaps and can be undone. '
                     'If filters are visible, their result becomes the new profile snapshot; undo restores the editable filters.')
        dialog.apply_button.setText('Remove selected traces')
        try:
            if dialog.exec()!=QDialog.DialogCode.Accepted or dialog.selection is None:return
            selection=dialog.selection
            provenance={'method':'Waveform Similarity','threshold':float(dialog.threshold.value()) if dialog.auto_match.isChecked() else None,
                        'examples':[int(p.record_ids[i]) for i in dialog.examples],
                        'automatic':bool(dialog.auto_match.isChecked()),'basis':'visible_processing'}
        finally:dialog.deleteLater()
        if not is_current():
            QMessageBox.warning(self.window,'Remove Trace By','The profile changed. Reopen this tool.');return
        filtered=any(layer.visible for layer in stack.layers)
        budget=int(os.environ.get('ECHODZPRO_MEMORY_MIB','1024'))*1024**2
        cache=os.environ.get('ECHODZPRO_CACHE_DIRECTORY') or tempfile.gettempdir()
        def prepare(token,progress):
            progress(0,1)
            value=prepare_remove_traces(project,entry.id,selection.records,filtered=filtered,
                                        budget=budget,cache_directory=cache,check=token.check,selection=provenance)
            token.check();progress(1,1)
            return value
        operation=ExportDialog(prepare,self.window)
        operation.setWindowTitle('Remove Trace By');operation.label.setText('Removing selected traces...')
        try:
            prepared=operation.execute();operation.worker.token.check()
            before,after=commit_remove_traces(project,prepared)
            self.window.history.record('Remove traces: '+entry.path.name,
                lambda:install(project,before,after),lambda:install(project,after,before))
            self.window._dirty=True;self.window.refresh()
            self.window.statusBar().showMessage(f'Removed {len(selection.records)} trace(s); original file unchanged.',20000)
        except Cancelled:
            self.window.statusBar().showMessage('Trace removal cancelled; project unchanged.',10000)
        except (ValueError,TypeError,KeyError,RuntimeError,MemoryError,OSError) as exc:
            QMessageBox.warning(self.window,'Remove Trace By',str(exc))
        finally:operation.deleteLater()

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
            symbol=tool_icon(icon,color='#c62828' if icon=='lock' else None)
            if icon=='lock' and not enabled:
                from PySide6.QtGui import QIcon
                symbol.addPixmap(symbol.pixmap(24,24),QIcon.Mode.Disabled)
            button.setIcon(symbol)
            button.setToolTip("Toggle layer "+key)
            if icon == "hidden":
                button.setStyleSheet("QToolButton {background:#ffad78; border-radius:3px; padding:2px;}")
                button.setToolTip("Hidden - click to show")
            elif icon in ("lock","unlock"):
                button.setToolTip("Locked - click to unlock" if locked else "Unlocked - click to lock")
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
        sonar = p is not None and p.modality in (Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU)
        for action in self.sonar_actions:
            action.setVisible(sonar)
        for action in self.radar_actions:
            op = action.data()
            action.setVisible(ground or (airborne and op in radar.AIRBORNE_OPERATIONS))
            if op == radar.SHARED_DISTANCE and (ground or airborne):
                try:
                    self.radar_distance_crs(p)
                except (ValueError, RuntimeError) as exc:
                    action.setEnabled(False)
                    action.setToolTip(str(exc))
                else:
                    action.setEnabled(True)
                    action.setToolTip("Apply gain from calibrated distance along the profile.")
        for action in self.seismic_actions:
            action.setVisible(not (ground or airborne) and (not sonar or action.data() in (Operation.GAIN, Operation.OFFSET)))
        variable_delay=bool(seismic and getattr(p,'segy_delays_ms',None) is not None)
        for action in self.segmented_actions.values():action.setVisible(variable_delay or airborne)
        for action in self.standard_segmentable_actions.values():action.setVisible(seismic and not variable_delay)
        self.offset_action.setVisible(not airborne)
        for menu in (self.horizon_menu, self.qc_menu):
            menu.menuAction().setVisible(not airborne)
        self.radar_spatial_note.setVisible(airborne)
        for action in self.radar_dropout_notes:
            action.setVisible(ground)
        for op, action in self.migration_actions.items():
            action.setVisible(airborne if op is Operation.AIRBORNE_MIGRATION else ground if op in migration.GPR_OPERATIONS else seismic)
        self.migration_menu.menuAction().setVisible(seismic or ground or airborne)
        self.airborne_migration_note.setVisible(False)
        self.filter_menu.setEnabled(seismic or ground or airborne or sonar)
        self.gain_menu.setEnabled(seismic or ground or airborne or sonar)
        self.horizon_menu.setEnabled(seismic)
        self.qc_menu.setEnabled(seismic or ground)
        self.spatial_menu.setEnabled(seismic or ground or airborne)
        self.equidistant_action.setVisible(seismic or ground or airborne)
        self.equidistant_action.setEnabled(bool((seismic or ground or airborne) and p.coordinates is not None and not self.window.session.demo))
        self.equidistant_action.setToolTip('Create a new profile at the requested distance spacing; GPS gaps remain NoData.')
        self.migration_menu.setEnabled(seismic or ground or airborne)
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
                entry=self.window.session.active
                suggested=str(entry.path.with_name(entry.path.stem+'_filters.efilters.json')) if entry else 'filters.efilters.json'
                name,_ = QFileDialog.getSaveFileName(self.window,"Save filter preset",suggested,pattern)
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
        if not isinstance(op,str) and label.startswith(('Add ','Edit ','Append filter','Exclude ')):
            from .qt_filter_progress import apply_with_progress
            return apply_with_progress(self.window,lambda:self._command_impl(op,label))
        return self._command_impl(op,label)

    def _command_impl(self,op,label):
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
                if profile.modality is Modality.AIRBORNE and not result.radar_grid and any(l.visible for l in result.layers):
                    check_airborne_processing(self.window, profile, result)
                    if self.profile() is not profile or self.history() is not h:
                        raise ValueError("Profile changed. Reopen the filter.")
                if (profile.modality is Modality.GPR or (profile.modality is Modality.AIRBORNE and result.radar_grid)) and any(l.visible for l in result.layers):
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
                plot=self.window.plot
                plot._preserve_next_processing_contrast=label.startswith('Edit ')
                try:self.window.refresh()
                finally:plot._preserve_next_processing_contrast=False
                if plot._hold_processing_contrast:
                    self.window.statusBar().showMessage('Contrast held for comparison; toggle Auto contrast off and on in Palette to recalculate.',12000)
                return True
        except Cancelled:
            self.window.statusBar().showMessage("Radar processing cancelled. Layers unchanged.",10000)
        except (ValueError,TypeError,KeyError,RuntimeError,MemoryError,ArithmeticError) as exc:
            self.window.statusBar().showMessage(str(exc),10000)

    def _publisher(self,op,previous):
        p=self.profile()
        target=self.selected().id if previous is not None else None
        history=self.history()
        project=self.window.session.project
        active=project.active_id
        targets={}

        def publish(values, ids=None):
            from .qt_filter_progress import apply_with_progress
            return apply_with_progress(self.window,lambda:publish_impl(values,ids))

        def publish_impl(values, ids=None):
            nonlocal target
            if history is not self.history() or p is not self.profile():
                raise ValueError("Profile changed. Reopen the filter.")
            ids,selected_range=self._resolve_trace_scope(ids,op)
            if ids is not None and (ids != (active,) or targets):
                try:
                    updated = self._publish_group(project, active, op, values, ids, targets, selected_range=selected_range)
                except Cancelled as exc:
                    raise ValueError("Processing cancelled. No destination layers changed.") from exc
                except (OSError, MemoryError, ArithmeticError) as exc:
                    raise ValueError(str(exc)) from exc
                targets.update(updated)
                if active in updated:
                    self.widget.setCurrentRow(0)
                if op in PARAMS:
                    self._memory()[op] = values
                return
            if target is None:
                changed=self.command(lambda stack:stack.add(op,values,trace_range=selected_range),"Add "+str(op))
            else:
                old=history.current.get(target)
                wanted=old.trace_range if ids is None else selected_range
                if old.value==values and old.trace_range==wanted:
                    return
                changed=self.command(lambda stack:stack.properties(target,value=values,trace_range=wanted),"Edit "+str(op))
            if not changed:
                raise ValueError(self.window.statusBar().currentMessage() or "Filter could not be applied.")
            if target is None:
                target=history.current.layers[-1].id
                targets[active] = target
                self.widget.setCurrentRow(0)
            if op in PARAMS:self._memory()[op]=values

        return publish

    def _resolve_trace_scope(self,ids,operation):
        from .qt_filter_trace_range import TraceRangeSelection
        if not isinstance(ids,TraceRangeSelection):return ids,None
        entry=self.window.session.active
        ids.validate(entry)
        from echodzpro.processing import trace_range_supported
        if not trace_range_supported(operation):
            raise ValueError('Trace-range processing is not validated for this filter or modality.')
        from echodzpro.trace_range import TraceRange
        return (entry.id,),TraceRange.capture(entry.profile,ids.first,ids.last)

    def scope_options(self, operation, previous=None, *, include_unpicked=False):
        project = self.window.session.project
        if previous is not None or project is None:
            return None
        def compatible(profile):
            mode = profile.modality
            if operation is Operation.AIRBORNE_MIGRATION:
                return profile is self.profile()
            if operation in (spatial.SEG_MEAN,spatial.SEG_SUB,spatial.SEG_DIFF):
                return (mode is self.profile().modality and
                        (mode is Modality.AIRBORNE or
                         (mode is Modality.SEISMICS and profile.segy_delays_ms is not None)))
            if operation in (Operation.TIMED_ENERGY,Operation.TIMED_FUNCTION):
                return mode is Modality.SEISMICS and profile.segy_delays_ms is not None
            if operation in sonar_filters.PARAMS:
                return mode is self.profile().modality
            if operation in (Operation.GAIN, Operation.OFFSET) and self.profile().modality in (Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU):
                return mode is self.profile().modality
            if mode is Modality.AIRBORNE:
                return operation in (*radar.AIRBORNE_OPERATIONS,*spatial.SEG_PARAMS)
            if operation in radar.PARAMS or operation in migration.GPR_OPERATIONS:
                return mode is Modality.GPR
            if operation in (Operation.GAIN, Operation.OFFSET):
                return True
            return mode is Modality.SEISMICS
        entries = tuple((entry.id, f"{entry.path.name} — {self.window.session.compact_label(entry)}")
                        for entry in project.entries if compatible(entry.profile) and (
                            include_unpicked or operation not in MUTES or entry.id == project.active_id or
                            sum(bool(h.picks) for h in entry.catalog.horizons) >= (2 if operation is Operation.BETWEEN else 1)
                        ))
        if not entries:return None
        from echodzpro.processing import trace_range_supported
        allowed=trace_range_supported(operation)
        reason=('Limit this independently evaluated filter to a range in the current profile.' if allowed else
                'Trace ranges are not yet validated for this filter or modality.')
        return project.active_id,entries,{'enabled':allowed,'reason':reason}

    def _publish_group(self, project, active, op, values, ids, targets, *, selected_range=None):
        import os
        from .session_history import record_processing_group
        from .qt_gpr import compute_radar
        from echodzpro.processing import LayerHistory

        entries = {entry.id: entry for entry in project.entries}
        prepared = []
        output = None
        updated = {}
        for id in ids:
            entry = entries.get(id)
            if entry is None:
                raise ValueError("A destination is no longer in the project.")
            h = project.processing_history(id)
            before, draft = h.current, h.draft
            value = values[id] if isinstance(values, dict) else values
            if op is Operation.RADAR_SHARED_DISTANCE and id != active:
                try:
                    value = (value[0], self.radar_distance_crs(entry.profile))
                except (ValueError, RuntimeError) as exc:
                    raise ValueError(f"{entry.path.name}: {exc}") from exc
            if op is Operation.REFERENCED_DISTANCE and id != active:
                try:
                    value=(value[0],self.seismic_distance_crs(entry.profile))
                except (ValueError,RuntimeError) as exc:
                    raise ValueError(f"{entry.path.name}: {exc}") from exc
            if op in (spatial.SEG_MEAN,spatial.SEG_SUB,spatial.SEG_DIFF) and id != active:
                from pyproj import CRS
                reference=self.window.track_plot.source_reference(entry.profile)
                crs=CRS.from_user_input(reference) if reference else None
                epsg=crs.to_epsg(min_confidence=100) if crs else None
                if epsg is None:
                    raise ValueError(f"{entry.path.name}: select its coordinate reference in Settings before processing.")
                value=(*value[:-1],epsg)
            if op in migration.SIGNED_OPERATIONS and id != active:
                from pyproj import CRS
                reference=self.window.track_plot.source_reference(entry.profile)
                crs=CRS.from_user_input(reference) if reference else None
                epsg=crs.to_epsg(min_confidence=100) if crs else 0
                if epsg is None:raise ValueError(f"{entry.path.name}: select its coordinate reference in Settings.")
                value=(*value[:8],epsg)
            if op in migration.GPR_OPERATIONS and id != active:
                from pyproj import CRS
                coords = entry.profile.coordinates
                epsg = 0
                if coords is not None and (coords.x_unit, coords.y_unit) == ("deg", "deg"):
                    reference = self.window.track_plot.source_reference(entry.profile)
                    crs = CRS.from_user_input(reference) if reference else None
                    epsg = crs.to_epsg(min_confidence=100) if crs and crs.is_geographic else None
                    if epsg is None:
                        raise ValueError(f"{entry.path.name}: select its geographic coordinate system in Settings before migration.")
                value = (*value[:6], epsg, *value[7:])
            if id not in targets:
                result = draft.add(op, value,trace_range=selected_range if id==active else None)
                layer_id = result.layers[-1].id
            else:
                layer_id = targets[id]
                try:
                    old=before.get(layer_id)
                    wanted=selected_range if id==active else None
                    if old.value == value and old.trace_range==wanted:
                        continue
                    result = draft.properties(layer_id, value=value,trace_range=wanted)
                except KeyError as exc:
                    raise ValueError("A layer created by this dialog was removed.") from exc
            try:
                result.validate_profile(entry.profile)
                if op in migration.METHODS:
                    migration.validate_block_budget(entry.profile, value)
            except ValueError as exc:
                raise ValueError(f"{entry.path.name}: {exc}") from exc
            updated[id] = layer_id
            prepared.append((entry, h, before, result))
        budget = int(os.environ.get("ECHODZPRO_MEMORY_MIB", "1024")) * 1024**2
        for entry, _, _, result in prepared:
            profile = entry.profile
            if profile.modality is Modality.AIRBORNE:
                check_airborne_processing(self.window, profile, result)
            elif profile.modality is Modality.GPR:
                if profile.shape[0] * profile.shape[1] * 64 > budget:
                    raise ValueError(f"{entry.path.name}: the radar calculation exceeds the memory budget.")
                candidate = compute_radar(self.window, profile, result)
                if entry.id == active and candidate.nbytes <= self.window.plot._preview_cache.max_bytes:
                    output = profile, result, candidate
                del candidate
        if self.window.session.project is not project or project.active_id != active:
            raise ValueError("Profile changed. Reopen the filter.")
        current_entries = {entry.id: entry.profile for entry in project.entries}
        for entry, h, _, _ in prepared:
            if current_entries.get(entry.id) is not entry.profile or project.processing_history(entry.id) is not h:
                raise ValueError("A destination changed. Reopen the filter.")
        cache = self.window.plot._preview_cache
        def show():
            if output is not None:
                profile, result, candidate = output
                cache.bind(profile, result)
                candidate.setflags(write=False)
                cache.radar_result = candidate
                cache.used = candidate.nbytes
            plot=self.window.plot
            plot._preserve_next_processing_contrast=active in targets and active in ids
            try:self.window.refresh()
            finally:plot._preserve_next_processing_contrast=False

        try:
            changes = LayerHistory.apply_many(((h, before, result) for _, h, before, result in prepared),
                                               verify=show)
        except Exception:
            cache.clear()
            self.window._rendered_stack = None
            try:
                self.window.refresh()
            except (ValueError, RuntimeError, OSError, MemoryError, ArithmeticError):
                pass  # Keep the original failure, with all recipes restored.
            raise
        if not changes:
            return updated
        label = radar.DISPLAY_NAMES.get(op, str(op))
        record_processing_group(self.window.history, f"Apply {label} — {len(changes)} profile(s)", changes)
        self.window._dirty = True
        self.window._history_refresh()
        self.window._refresh_undo()
        if self.window.plot._hold_processing_contrast:
            self.window.statusBar().showMessage('Contrast held for comparison; toggle Auto contrast off and on in Palette to recalculate.',12000)
        return updated

    def _memory(self):
        if self.profile().modality is Modality.AIRBORNE:
            return self.airborne_parameter_memory
        return self.parameter_memory

    def radar_distance_crs(self, profile):
        from pyproj import CRS

        if any(axis.kind == AxisKind.DISTANCE for axis in profile.trace_axes):
            radar.distance(profile, 0)
            return 0
        reference = self.window.track_plot.source_reference(profile)
        if not reference:
            raise ValueError("Set the track CRS in Settings and provide measured distance for every trace.")
        crs = CRS.from_user_input(reference)
        epsg = crs.to_epsg(min_confidence=100)
        if epsg is None:
            raise ValueError("X-distance decay requires a recognized track coordinate system.")
        radar.distance(profile, epsg)
        return epsg

    def seismic_distance_crs(self, profile):
        from pyproj import CRS
        reference=self.window.track_plot.source_reference(profile)
        if not reference:
            raise ValueError('Set the track coordinate reference in Settings.')
        epsg=CRS.from_user_input(reference).to_epsg(min_confidence=100)
        if epsg is None:
            raise ValueError('Select a recognized track coordinate reference in Settings.')
        gains.profile_distance(profile,f'EPSG:{epsg}')
        return epsg

    def filter_values(self,op,previous=None):
        if op in (spatial.SEG_MEAN,spatial.SEG_SUB,spatial.SEG_DIFF):
            try:
                from pyproj import CRS
                p=self.profile();fs=filters1d.sample_rate(p)
                if previous is not None:
                    initial=previous;epsg=int(previous[-1])
                else:
                    reference=self.window.track_plot.source_reference(p)
                    if not reference:raise ValueError('Set a coordinate reference in Settings before using GPS segments.')
                    epsg=CRS.from_user_input(reference).to_epsg(min_confidence=100)
                    if epsg is None:raise ValueError('Select a recognized coordinate reference in Settings.')
                    default_gap=0. if p.modality is Modality.AIRBORNE else 50.
                    initial=self._memory().get(op,(default_gap,epsg) if op==spatial.SEG_DIFF else (5.,default_gap,epsg))
                    initial=(*initial[:-1],epsg)
                if initial[-2]>0:
                    spatial.navigation_segments(p,initial[-2],f'EPSG:{epsg}')
                publish=self._publisher(op,previous)
                scope=self.scope_options(op,previous)
                def publish_segments(values,ids=None):return publish((*values,epsg),ids)
                def validate_segments(values):
                    spatial.validate(op,(*values,epsg),fs,p.shape[0])
                    spatial.navigation_segments(p,values[-1],f'EPSG:{epsg}')
                note=(f'Coordinate reference: {CRS.from_epsg(epsg).name}. '
                      'Enter a positive maximum gap appropriate for this survey. '
                      'Traces without GPS remain empty; neighbouring traces are separated when their distance exceeds the selected limit.')
                fields=([( "Window (traces)",int(initial[0]),1,4096,int)] if op!=spatial.SEG_DIFF else [])
                fields.append(("Maximum GPS gap (m)",float(initial[-2]),0.,1e8))
                return parameters(self.window,str(op),fields,note,
                                  validate_segments,on_apply=publish_segments,example_rate=fs,
                                  **({'scope':scope} if scope else {}))
            except (ValueError,TypeError) as exc:
                self.window.statusBar().showMessage(str(exc),10000)
                return None
        if op in sonar_filters.PARAMS:
            profile = self.profile()
            initial = self._memory().get(op, (min(3, profile.shape[0] if profile.shape[0] % 2 else profile.shape[0]-1),)) if previous is None else previous
            scope = self.scope_options(op, previous)
            note = ("Window in original samples of each ping, before range resampling. "
                    "Missing spans stay missing; smoothing can obscure small targets. "
                    "SideVu three-byte decoding remains provisional.")
            return parameters(self.window, op, [("Window (samples)", int(initial[0]), 1, min(101, profile.shape[0]), int)], note,
                              lambda values: sonar_filters.validate(op,values,profile.shape[0]),
                              on_apply=self._publisher(op,previous), **({"scope":scope} if scope else {}))
        if op in migration.PARAMS:
            from .qt_migration import configure
            scope = self.scope_options(op, previous)
            kwargs = {"scope": scope, "publish": self._publisher(op, previous)} if scope else {}
            return configure(self,op,previous,**kwargs)
        try:
            p=self.profile();fs=filters1d.sample_rate(p)
            module=radar if op in radar.PARAMS else spatial if op in spatial.PARAMS else gains if op in gains.PARAMS else filters1d
            airborne_fft = (radar.BAND, Operation.RADAR_SHARED_FFT_BP)
            airborne_butter = (radar.BUTTER, Operation.RADAR_SHARED_BUTTER_BP)
            choose_band = p.modality is Modality.AIRBORNE and op in (*airborne_fft, *airborne_butter)
            defaults = (0., 0., 4 if op in airborne_butter else 0.) if choose_band else module.defaults(op,fs,p.shape[0])
            if op is Operation.WINDOW_NORMALIZE:
                axis=next(a for a in p.sample_axes if a.kind==AxisKind.TWO_WAY_TIME)
                scale={'s':1000.,'ms':1.,'us':.001,'ns':.000001}[axis.unit]
                start,end=float(axis.values[0])*scale,float(axis.values[-1])*scale
                defaults=(start,min(end,start+400.),1000.,20.)
            initial=self._memory().get(op,defaults) if previous is None else previous
            if previous is None:
                try:module.validate(op,initial,fs,p.shape[0])
                except ValueError:initial=defaults
            if op==gains.HORIZONTAL:gains.profile_distance(p)
            lo, hi = (radar.BOUNDS.get(op) or gains.BOUNDS.get(op)
                      or ((0.,)*len(initial),(1e12,)*len(initial)))
            publish=self._publisher(op,previous)
            note = (f"Interval {1e9/fs:g} ns   |   Nyquist {fs/2e6:g} MHz" if op in radar.PARAMS
                    else f"Sample rate {fs:g} Hz   |   Nyquist {fs/2:g} Hz")
            if previous is not None:
                note += ('\nContrast remains fixed when editing this layer for comparison. '
                         'Toggle Auto contrast off and on in Palette to recalculate it. '
                         'Window-relative contrast resumes when the view moves.')
            if op in (radar.ENERGY_DECAY, radar.SHARED_GAIN):
                note += ('\nTime is measured from the first stored sample of each trace. '
                         'Instrument time origin and per-trace ReflexW delays are not applied; '
                         'this is not a gain referenced to original physical travel time.')
            if op in (Operation.TIMED_ENERGY,Operation.TIMED_FUNCTION):
                note+='\nUses the recorded time axis; before zero the gain factor is 1. This does not verify time-zero calibration.'
            if op is Operation.WINDOW_NORMALIZE:
                note+='\nEach trace uses RMS inside the chosen time window; that factor scales the full trace. Missing or zero-energy windows remain unchanged. This may enhance noise and removes relative amplitude information.'
            if choose_band:
                note += "\nEnter the low and high frequencies for this acquisition."
            scope = self.scope_options(op, previous)
            scope_argument = {"scope": scope} if scope is not None else {}
            if op is Operation.RADAR_SHARED_DISTANCE:
                from pyproj import CRS
                epsg = int(previous[1]) if previous is not None else self.radar_distance_crs(p)
                def publish_distance(values, ids=None):
                    return publish((*values, epsg), ids)
                note = ("Uses the complete measured track distance. "
                        + (f"Current profile CRS: {CRS.from_epsg(epsg).name}." if epsg else "Uses the calibrated distance axis."))
                return parameters(self.window, op, [(PARAMS[op][0], initial[0], -60., 60.)], note,
                                  lambda values: module.validate(op, (*values, epsg), fs, p.shape[0]),
                                  on_apply=publish_distance, example_rate=fs, **scope_argument)
            if op is Operation.REFERENCED_DISTANCE:
                from pyproj import CRS
                epsg=int(previous[1]) if previous is not None else self.seismic_distance_crs(p)
                def publish_distance(values,ids=None):return publish((*values,epsg),ids)
                note=f'Uses the complete measured track distance. Coordinate reference: {CRS.from_epsg(epsg).name}.'
                return parameters(self.window,'X-distance decay',[(PARAMS[op][0],initial[0],-60.,60.)],note,
                                  lambda values:module.validate(op,(*values,epsg),fs,p.shape[0]),
                                  on_apply=publish_distance,example_rate=fs,**scope_argument)
            title=('Energy decay' if op is Operation.TIMED_ENERGY else
                   'Gain function' if op is Operation.TIMED_FUNCTION else op)
            return parameters(self.window,title,list(zip(PARAMS[op],initial,lo,hi)),note,
                              lambda values:module.validate(op,values,fs,p.shape[0]),on_apply=publish,example_rate=fs,
                              **scope_argument)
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
        scope = self.scope_options(Operation.EXCLUDE)
        if scope is not None:
            return self._exclude_group(method, fields, scope)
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

    def _exclude_group(self, method, fields, scope):
        from PySide6.QtWidgets import QMessageBox
        from .qt_export import ExportDialog
        project = self.window.session.project
        active = project.active_id
        targets = {}
        examples = {}
        requires_example = method in ("Similar waveform", "Exclude record")

        def publish(values, ids):
            if self.window.session.project is not project or project.active_id != active:
                raise ValueError("Profile changed. Reopen Trace QC.")
            ids,selected_range=self._resolve_trace_scope(ids,Operation.EXCLUDE)
            entries = {entry.id: entry for entry in project.entries}
            jobs = []
            chosen = {}
            for id in ids:
                entry = entries.get(id)
                if entry is None:
                    raise ValueError("A destination is no longer in the project.")
                position = None
                if requires_example:
                    if id == active:
                        position = values[0]
                    else:
                        position, ok = QInputDialog.getInt(
                            self.window, "Destination trace",
                            f"{entry.path.name} — select the trace position (0-based)",
                            examples.get(id, 0), 0, entry.profile.shape[1] - 1)
                        if not ok:
                            raise ValueError("Processing cancelled. No destination layers changed.")
                    chosen[id] = position
                jobs.append((id, entry, position))
            threshold = values[-1] if method != "Exclude record" else 0.

            def prepare(token, progress):
                result = {}
                for index, (id, entry, position) in enumerate(jobs):
                    try:
                        result[id] = Selection.select(entry.profile, method, threshold, position,
                                                      check=token.check,
                                                      trace_range=selected_range if id==active else None)
                    except ValueError as exc:
                        raise ValueError(f"{entry.path.name}: {exc}") from exc
                    progress(index + 1, len(jobs))
                token.check()
                return result

            dialog = ExportDialog(prepare, self.window)
            dialog.setWindowTitle("Trace QC")
            dialog.label.setText("Checking original traces in selected profiles...")
            try:
                recipes = dialog.execute()
                dialog.worker.token.check()
            except Cancelled as exc:
                raise ValueError("Processing cancelled. No destination layers changed.") from exc
            finally:
                dialog.deleteLater()
            count = sum(len(value.records) for value in recipes.values())
            answer = QMessageBox.question(self.window, "Trace QC",
                f"Mask {count} original traces across {len(recipes)} profile(s)?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)
            if answer != QMessageBox.StandardButton.Yes:
                return
            targets.update(self._publish_group(project, active, Operation.EXCLUDE, recipes, ids, targets,
                                               selected_range=selected_range))
            examples.update(chosen)
            if active in ids:
                self.widget.setCurrentRow(0)

        parameters(self.window, method, fields, "Trace QC | ORIGINAL", on_apply=publish, scope=scope)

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

    def configure_mute_below(self,previous_layer=None,operation=Operation.BELOW):
        from PySide6.QtWidgets import QDialog,QInputDialog
        from .qt_mute_below import MuteBelowDialog
        project=self.window.session.project;entry=self.window.session.active
        if project is None or entry is None or entry.profile.modality is not Modality.SEISMICS:return
        active=entry.id;profile=entry.profile
        selected=self.window.session.selected_horizon
        selected_id=selected.id if selected is not None else 1
        targets={active:previous_layer.id} if previous_layer is not None else {}
        references={}
        scope=self.scope_options(operation,include_unpicked=True) if previous_layer is None else None
        def publish(settings,ids):
            if self.window.session.project is not project or project.active_id!=active or self.profile() is not profile:
                raise ValueError('Profile changed. Reopen the filter.')
            ids,selected_range=self._resolve_trace_scope(ids,operation)
            if ids is None and previous_layer is not None:selected_range=previous_layer.trace_range
            ids=(active,) if ids is None else ids
            entries={e.id:e for e in project.entries};recipes={};chosen={}
            for id in ids:
                target=entries.get(id)
                if target is None:raise ValueError('A selected profile is no longer in the project.')
                try:
                    if settings['mode']=='time':
                        recipes[id]=Frozen.capture_fixed(target.profile,settings['time'],settings['width'],shape=settings['shape'])
                    else:
                        source_id=settings['horizon'];target_id=source_id
                        if id!=active:
                            previous=references.get((id,source_id))
                            if previous is None:
                                available={f'P{h.id} {h.name}':h.id for h in target.catalog.horizons if h.picks}
                                if not available:raise ValueError('No picked horizon is available.')
                                source_name=entry.catalog.get(source_id).name
                                matches=[h.id for h in target.catalog.horizons if h.picks and h.name==source_name]
                                if len(matches)==1:target_id=matches[0]
                                else:
                                    name,ok=QInputDialog.getItem(self.window,'Destination horizon',
                                        f'{target.path.name}: choose the corresponding picking.',tuple(available),0,False)
                                    if not ok:raise ValueError('Processing cancelled. No destination layers changed.')
                                    target_id=available[name]
                            else:target_id=previous
                            chosen[(id,source_id)]=target_id
                        recipes[id]=Frozen.capture(target.catalog,[target_id],settings['width'],shape=settings['shape'])
                except (ValueError,KeyError) as exc:
                    raise ValueError(f'{target.path.name}: {exc}') from exc
            targets.update(self._publish_group(project,active,operation,recipes,ids,targets,selected_range=selected_range))
            references.update(chosen)
            if active in ids:self.widget.setCurrentRow(0)
        dialog=MuteBelowDialog(self.window,entry.catalog,selected_id,publish,scope=scope,
                               previous=previous_layer.value if previous_layer else None,above=operation is Operation.ABOVE)
        try:dialog.exec()
        finally:dialog.deleteLater()

    def horizon_values(self, op):
        scope = self.scope_options(op)
        if scope is not None:
            return self._horizon_group_dialog(op, scope)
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

    def _horizon_group_dialog(self, op, scope):
        project = self.window.session.project
        active = project.active_id
        source = self.window.session.active.catalog
        source_horizon = self.window.session.selected_horizon.id
        names = {f"P{h.id} {h.name}": h.id for h in source.horizons}
        fields = []
        if op is Operation.TOP:
            fields = [("Destination bottom horizon", names, next(iter(names.values()))),
                      ("Transition", {name: name for name in ("linear","exponential","cosine")}, "exponential"),
                      ("Transition width (ms)", 5., 0., 1e6)]
        else:
            if op is Operation.BETWEEN:
                other = {name: id for name, id in names.items() if id != source_horizon}
                if not other:
                    raise ValueError("Pick a second horizon first.")
                fields.append(("Lower horizon", other, next(iter(other.values()))))
            if op is Operation.BAND:
                fields.append(("Half-width (ms)", 1., .000001, 1e6))
            fields.append(("Cosine taper (ms)", 0., 0., 1e6))
        targets = {}
        references = {}

        def publish(values, ids):
            if self.window.session.project is not project or project.active_id != active:
                raise ValueError("Profile changed. Reopen the filter.")
            ids,selected_range=self._resolve_trace_scope(ids,op)
            entries = {entry.id: entry for entry in project.entries}
            op_ids = ([values[0]] if op is Operation.TOP else
                      [source_horizon, values[0]] if op is Operation.BETWEEN else [source_horizon])
            shape = values[1] if op is Operation.TOP else "cosine"
            width = values[0] if op is Operation.BAND else 0.
            recipes = {}
            chosen = {}
            for id in ids:
                entry = entries.get(id)
                if entry is None:
                    raise ValueError("A destination is no longer in the project.")
                if id == active:
                    picks = op_ids
                else:
                    mapped = references.get(id)
                    if mapped is not None and mapped[0] == tuple(op_ids):
                        picks = list(mapped[1])
                    else:
                        picks = []
                        for source_id in op_ids:
                            choices = {f"P{h.id} {h.name}": h.id for h in entry.catalog.horizons
                                       if h.picks and h.id not in picks}
                            if not choices:
                                raise ValueError(f"{entry.path.name}: no compatible picked horizon.")
                            name, ok = QInputDialog.getItem(
                                self.window, "Destination horizon",
                                f"{entry.path.name} — choose a horizon for P{source_id} {source.get(source_id).name}",
                                tuple(choices), 0, False)
                            if not ok:
                                raise ValueError("Processing cancelled. No destination layers changed.")
                            picks.append(choices[name])
                recipes[id] = Frozen.capture(entry.catalog, picks, values[-1], width, shape=shape)
                chosen[id] = (tuple(op_ids), tuple(picks))
            targets.update(self._publish_group(project, active, op, recipes, ids, targets,selected_range=selected_range))
            references.update(chosen)
            if active in ids:
                self.widget.setCurrentRow(0)

        parameters(self.window, op, fields,
                   "Choose each destination's picked horizon before applying. Missing or crossed picks leave traces unchanged.",
                   on_apply=publish, scope=scope)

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
        if self.profile() is not None and self.profile().segy_delays_ms is not None:
            op={Operation.KIRCHHOFF:Operation.SIGNED_KIRCHHOFF,
                Operation.DIFFRACTION:Operation.SIGNED_DIFFRACTION,
                Operation.EXP:Operation.TIMED_ENERGY,
                Operation.POWER:Operation.TIMED_FUNCTION}.get(op,op)
        if op is Operation.HORIZONTAL and self.profile() is not None:
            p=self.profile()
            if p.modality is Modality.SEISMICS and self.window.track_plot.source_reference(p):
                op=Operation.REFERENCED_DISTANCE
        if op is Operation.AIRBORNE_MIGRATION:
            from .qt_airborne_migration import configure
            configure(self, self._publisher(op, None))
            return
        if op in (Operation.ABOVE,Operation.BELOW):
            self.configure_mute_below(operation=op)
            return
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
        scope = self.scope_options(op)
        parameters(self.window,op,[("Value",initial,-1e12,1e12)],
                   on_apply=lambda values, ids=None:publish(values[0], ids), scope=scope)

    def edit(self):
        l=self.selected()
        if l is None or l.locked:return
        if l.operation is Operation.AIRBORNE_MIGRATION:
            from .qt_airborne_migration import configure
            configure(self, self._publisher(l.operation, l.value), previous=l.value)
            return
        if l.operation in PARAMS and not PARAMS[l.operation]:return
        if l.operation is Operation.EXCLUDE:
            self.window.statusBar().showMessage("Frozen QC selection. Remove and select again to change IDs.",10000)
            return
        if l.operation in (Operation.ABOVE,Operation.BELOW):
            self.configure_mute_below(l,operation=l.operation)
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
