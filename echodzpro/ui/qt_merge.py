"""Merge dialog, following the SonarDZPRO selection and interval workflow."""
import numpy as np
from PySide6.QtCore import QEvent,Qt,QThread,Signal,QSignalBlocker
from PySide6.QtGui import QKeySequence,QShortcut
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QTableWidget,
    QTableWidgetItem,QFormLayout,QPushButton,QMessageBox,QFileDialog,
    QApplication,QInputDialog,QProgressBar,QCheckBox,QGridLayout,QToolButton,QSpinBox,QHeaderView)
import pyqtgraph as pg
from pyproj import Transformer
from echodzpro.projects.merge import make_ordered_plan,write_merge
from echodzpro.readers.io import CancellationToken,Cancelled
from echodzpro.readers.rsd_project import retained,DEFAULT_BUDGET
from .qt_tiles import TileLayer
from .basemap import BASEMAP_CREDITS
from .icons import tool_icon


class TableScrollSpinBox(QSpinBox):
    """Wheel over a table editor scrolls the table, never edits its value."""
    def __init__(self,table):
        super().__init__(table)
        self._table=table
        self.lineEdit().installEventFilter(self)

    def wheelEvent(self,event):
        QApplication.sendEvent(self._table.viewport(),event)
        event.accept()

    def eventFilter(self,watched,event):
        if watched is self.lineEdit() and event.type()==QEvent.Type.Wheel:
            QApplication.sendEvent(self._table.viewport(),event)
            event.accept()
            return True
        return super().eventFilter(watched,event)

class DirectionButton(QToolButton):
    def __init__(self, table):
        super().__init__(table)
        self._table = table
        self.setCheckable(True)
        self.setAutoRaise(True)
        self.toggled.connect(self._sync_direction)
        self._sync_direction(False)

    def _sync_direction(self, reverse):
        self.setText('←' if reverse else '→')
        self.setStyleSheet('QToolButton { color: %s; font-size: 20px; font-weight: bold; }' %
                           ('#c62828' if reverse else '#1565c0'))
        label = 'Reverse' if reverse else 'Forward'
        self.setToolTip(label + ' — click to change direction')
        self.setAccessibleName(label + ' direction')

    def wheelEvent(self, event):
        QApplication.sendEvent(self._table.viewport(), event)
        event.accept()

class TrackOperationDialog(QDialog):
    """Common map and controls for selecting, cutting and joining traces."""

    def __init__(self, owner, mode, color):
        super().__init__(owner)
        self.setWindowTitle(f"EchoDZPRO | {mode} Seismics")
        self.resize(1050, 680)
        root = QVBoxLayout(self)
        row = QHBoxLayout()
        root.addLayout(row, 1)
        left = QVBoxLayout()
        row.addLayout(left, 2)
        self.right = QVBoxLayout()
        row.addLayout(self.right, 1)
        self.map = pg.PlotWidget(background="#dfe7ec")
        self.map.setAspectLocked(True)
        self.map.setMenuEnabled(False)
        self.map.getViewBox().setMouseMode(pg.ViewBox.PanMode)
        self.map.hideAxis("left")
        self.map.hideAxis("bottom")
        self.map.setStyleSheet(f"border: 2px solid {color};")
        left.addWidget(QLabel(f"{mode} Seismics Mode"))
        left.addWidget(self.map, 1)
        self.hover_label = QLabel(" ")
        self.hover_label.setAccessibleName("Track under cursor")
        self.hover_label.setTextFormat(Qt.TextFormat.PlainText)
        left.addWidget(self.hover_label)
        self.hover_routes = []
        self.map.scene().sigMouseMoved.connect(self._hover_track)
        controls = QHBoxLayout()
        left.addLayout(controls)
        navigation = QGridLayout()
        navigation.setSpacing(2)
        controls.addLayout(navigation)
        for row, col, arrow, label, dx, dy in (
            (0, 1, Qt.ArrowType.UpArrow, "Pan up", 0, 1),
            (1, 0, Qt.ArrowType.LeftArrow, "Pan left", -1, 0),
            (1, 1, None, "Fit tracks", 0, 0),
            (1, 2, Qt.ArrowType.RightArrow, "Pan right", 1, 0),
            (2, 1, Qt.ArrowType.DownArrow, "Pan down", 0, -1),
        ):
            button = QToolButton()
            button.setToolTip(label)
            button.setAccessibleName(label)
            if arrow is None:
                button.setIcon(tool_icon("reset_view"))
                button.clicked.connect(self.fit)
            else:
                button.setArrowType(arrow)
                button.clicked.connect(lambda _, x=dx, y=dy: self.pan(x, y))
            navigation.addWidget(button, row, col)
        self.base = QCheckBox("Satellite")
        controls.addWidget(self.base)
        credit = QLabel(BASEMAP_CREDITS["satellite"])
        credit.setOpenExternalLinks(True)
        credit.setWordWrap(True)
        credit.hide()
        left.addWidget(credit)
        self.tiles = TileLayer(self.map)
        self.base.toggled.connect(lambda enabled: (
            self.tiles.start() if enabled else self.tiles.stop(), credit.setVisible(enabled)))

    def _hover_track(self, position):
        view = self.map.getViewBox()
        if not view.sceneBoundingRect().contains(position):
            self.hover_label.setText(" ")
            return
        point = view.mapSceneToView(position)
        scale = np.abs(view.viewPixelSize())
        if not np.isfinite(scale).all() or np.any(scale == 0):
            self.hover_label.setText(" ")
            return
        best = None
        for name, route in self.hover_routes:
            delta = (route - [point.x(), point.y()]) / scale
            distances = np.linalg.norm(delta, axis=1)
            indices = np.arange(len(route))
            if len(route) > 1:
                step = np.diff(delta, axis=0)
                squared = np.einsum('ij,ij->i', step, step)
                fraction = np.divide(-np.einsum('ij,ij->i', delta[:-1], step), squared,
                                     out=np.zeros_like(squared), where=squared > 0)
                fraction = np.clip(fraction, 0., 1.)
                distances = np.r_[distances, np.linalg.norm(delta[:-1] + fraction[:, None] * step, axis=1)]
                indices = np.r_[indices, indices[:-1] + (fraction > .5)]
            finite = np.flatnonzero(np.isfinite(distances) & (distances <= 12.))
            if finite.size:
                hit = finite[np.argmin(distances[finite])]
                candidate = (float(distances[hit]), name, int(indices[hit]) + 1)
                if best is None or candidate[0] < best[0]:
                    best = candidate
        self.hover_label.setText(f"{best[1]} | Trace {best[2]}" if best else " ")

    def fit(self):
        self.map.autoRange(padding=.1)

    def pan(self, dx, dy):
        view = self.map.getViewBox()
        (left, right), (bottom, top) = view.viewRange()
        view.translateBy(x=dx * (right-left)*.2, y=dy * (top-bottom)*.2)

    def done(self, result):
        self.tiles.stop()
        super().done(result)

class MergeWorker(QThread):
    progress=Signal(str,int)
    def __init__(self,plan,path,options,parent):
        super().__init__(parent);self.plan=plan;self.path=path;self.options=options
        self.token=CancellationToken();self.result=None;self.error=None
    def run(self):
        try:self.result=write_merge(self.plan,self.path,token=self.token,progress=lambda s,d,t:self.progress.emit(s,int(100*d/max(t,1))),**self.options)
        except Exception as exc:self.error=exc

class MergeProgress(QDialog):
    def __init__(self,plan,path,options,parent):
        super().__init__(parent);self.setWindowTitle("Merge Seismics")
        layout=QVBoxLayout(self);self.label=QLabel("Verifying sources...");self.bar=QProgressBar();self.cancel=QPushButton("Cancel")
        for w in (self.label,self.bar,self.cancel):layout.addWidget(w)
        self.worker=MergeWorker(plan,path,options,self)
        self.worker.progress.connect(self.update_progress);self.worker.finished.connect(self.accept);self.cancel.clicked.connect(self.reject)
    def update_progress(self,s,n):
        if self.cancel.isEnabled():self.label.setText(s);self.bar.setValue(n)
    def reject(self):
        self.worker.token.cancel();self.cancel.setEnabled(False);self.label.setText("Cancelling...")
    def execute(self):
        self.worker.start();self.exec();self.worker.wait()
        if self.worker.error:raise self.worker.error
        return self.worker.result

class MergeDialog(TrackOperationDialog):
    def __init__(self, owner):
        super().__init__(owner, "Cut and Merge", "#16943b")
        self.project = owner.session.project
        self.entries = self.available_entries(owner)
        self.destination = None
        self.plan = None
        self.endpoint = None
        self.undo = []
        self.redo = []
        self._last_selection = None
        self._restoring = False
        self.routes = {}
        self.lines = {}
        self.references = {}
        self.highlighted = []
        transformer = Transformer.from_crs(4326, 3857, always_xy=True)
        for row, entry in enumerate(self.entries):
            coordinates = entry.profile.coordinates
            crs = owner.track_plot.source_reference(entry.profile)
            self.references[entry.id] = crs
            if coordinates is None or (crs is None and entry.profile.source.stream != "bubbles:txt"):
                continue
            try:
                geographic_transform = Transformer.from_crs(crs, 4326, always_xy=True) if crs else None
                x, y = coordinates.x, coordinates.y
                if geographic_transform:
                    x, y = geographic_transform.transform(x, y)
                x, y = transformer.transform(x, y)
                route = np.column_stack((x, y))
                if not np.isfinite(route).all(axis=1).any():
                    continue
                self.routes[row] = route
                self.hover_routes.append((entry.path.name, route))
                self.lines[row] = self.map.plot(x, y, pen=pg.mkPen("#64748b", width=2), connect="finite")
            except (ValueError, RuntimeError):
                continue
        self.map.scene().sigMouseClicked.connect(self.clicked)

        self.right.addWidget(QLabel("Choose profiles, order and trace intervals."))
        self.table = QTableWidget(len(self.entries), 6)
        self.table.setHorizontalHeaderLabels(["Join", "Order", "First", "Last", "Direction", "Source file"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.right.addWidget(self.table, 1)
        self.values = []
        self.directions = []
        active = owner.session.active
        for row, entry in enumerate(self.entries):
            item = QTableWidgetItem()
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if active and active.id == entry.id else Qt.CheckState.Unchecked)
            self.table.setItem(row, 0, item)
            controls = []
            for col, maximum, value in ((1, 500, 1 if active and active.id == entry.id else 0), (2, entry.profile.shape[1], 1),
                                        (3, entry.profile.shape[1], entry.profile.shape[1])):
                spin = TableScrollSpinBox(self.table)
                spin.setRange(0 if col == 1 else 1, maximum)
                if col == 1: spin.setSpecialValueText('—')
                spin.setValue(value)
                spin.valueChanged.connect(self.replan)
                self.table.setCellWidget(row, col, spin)
                controls.append(spin)
            self.values.append(controls)
            direction = DirectionButton(self.table)
            if getattr(self, 'is_rsd', False):
                direction.setEnabled(False)
                direction.setToolTip('RSD reversal is unavailable: acquisition times and channels must remain synchronized.')
            direction.toggled.connect(self.replan)
            self.table.setCellWidget(row, 4, direction)
            self.directions.append(direction)
            name = QTableWidgetItem(entry.path.name)
            name.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            name.setToolTip(entry.path.name)
            self.table.setItem(row, 5, name)
        self.table.resizeColumnsToContents()
        # Prefer a readable filename column while respecting the current screen.
        screen=self.screen() or QApplication.primaryScreen()
        if screen is not None:
            area=screen.availableGeometry()
            width=sum(self.table.columnWidth(i) for i in range(self.table.columnCount()))
            width+=self.table.verticalHeader().sizeHint().width()+self.table.verticalScrollBar().sizeHint().width()+8
            self.table.setMinimumWidth(min(width,int(area.width()*.50)))
            self.resize(min(area.width()-24,max(1050,self.table.minimumWidth()+560)),
                        min(area.height()-24,max(680,min(860,100+len(self.entries)*28))))
        self.table.itemChanged.connect(self._selection_changed)
        controls = QHBoxLayout()
        self.right.addLayout(controls)
        for label, value in (("Select all", True), ("Clear", False)):
            button = QPushButton(label)
            button.clicked.connect(lambda _, checked=value: self.select_all(checked))
            controls.addWidget(button)
        self.interval = QPushButton("Pick Interval on Map")
        self.interval.setCheckable(True)
        self.interval.setChecked(True)
        self.interval.toggled.connect(self._reset_endpoint)
        self.right.addWidget(self.interval)
        form = QFormLayout()
        self.right.addLayout(form)
        from .qt_filter_form import CompactNumber
        self.spacing = CompactNumber()
        self.spacing.setRange(0., 1e7)
        self.spacing.setDecimals(4)
        self.spacing.setSpecialValueText("Automatic")
        self.spacing.valueChanged.connect(self.replan)
        form.addRow("Gap trace spacing (m)", self.spacing)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.right.addWidget(self.status)
        self.export = QPushButton("Merge and Save...")
        self.export.clicked.connect(self.save)
        self.right.addWidget(self.export)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        self.right.addWidget(close)
        for sequence, action in (("Ctrl+Z", self.undo_selection), ("Ctrl+Shift+Z", self.redo_selection)):
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.activated.connect(action)
        self.replan()
        self.fit()
        self.base.setEnabled(bool(self.routes))
        self.base.setChecked(bool(self.routes) and owner.track_plot.basemap)

    def available_entries(self, owner):
        return [e for e in self.project.entries if str(e.profile.modality) == "Seismics"]

    def make_plan(self, entries, intervals, directions):
        return make_ordered_plan(entries, intervals, gap_spacing=self.spacing.value() or None,
                                 references=self.references, reverse=directions)

    def plan_description(self):
        return (f"{self.plan.count} output traces | "
                f"{sum(self.plan.gap_counts)} silent gap traces. {self.plan.note}")

    def _reset_endpoint(self, _):
        self.endpoint = None
        self.replan()

    def select_all(self, checked):
        with QSignalBlocker(self.table):
            for row in range(len(self.entries)):
                item=self.table.item(row, 0)
                target=Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
                if item.checkState()!=target:
                    item.setCheckState(target)
                    self._assign_order(row, checked)
        self.endpoint = None
        self.replan()

    def _assign_order(self, row, checked):
        selected=[i for i in range(len(self.entries)) if i != row and
                  self.table.item(i,0).checkState() == Qt.CheckState.Checked]
        selected.sort(key=lambda i:self.values[i][0].value())
        if checked: selected.append(row)
        for index in range(len(self.entries)):
            value=selected.index(index)+1 if index in selected else 0
            with QSignalBlocker(self.values[index][0]): self.values[index][0].setValue(value)

    def _selection_changed(self, item):
        if item.column()==0:
            self._assign_order(item.row(),item.checkState()==Qt.CheckState.Checked)
        self.replan()

    def undo_selection(self):
        if self.endpoint is not None:
            self.endpoint = None
            self.replan()
        elif self.undo:
            self.redo.append(self._last_selection)
            self._restore_selection(self.undo.pop())

    def redo_selection(self):
        if self.redo:
            self.undo.append(self._last_selection)
            self._restore_selection(self.redo.pop())

    def _restore_selection(self, state):
        self.endpoint = None
        self._restoring = True
        try:
            with QSignalBlocker(self.table):
                for row, (checked, order, first, last, direction) in enumerate(state):
                    self.table.item(row, 0).setCheckState(checked)
                    for spin, value in zip(self.values[row], (order,first,last)):
                        with QSignalBlocker(spin):
                            spin.setValue(value)
                    with QSignalBlocker(self.directions[row]): self.directions[row].setChecked(bool(direction))
                    self.directions[row]._sync_direction(bool(direction))
            self.replan()
        finally:
            self._restoring = False

    def replan(self, *_):
        selection = tuple((self.table.item(row, 0).checkState(),
                           *(spin.value() for spin in self.values[row]),int(self.directions[row].isChecked()))
                          for row in range(len(self.entries)))
        if self._last_selection is not None and self._last_selection != selection and not self._restoring:
            self.undo = (self.undo + [self._last_selection])[-20:]
            self.redo.clear()
        self._last_selection = selection
        rows = [row for row in range(len(self.entries))
                if self.table.item(row, 0).checkState() == Qt.CheckState.Checked]
        order = {row: self.values[row][0].value() for row in rows}
        rows.sort(key=order.__getitem__)
        intervals = [(self.values[row][1].value()-1, self.values[row][2].value()) for row in rows]
        directions = [self.directions[row].isChecked() for row in rows]
        self.plan = None
        for item in self.highlighted:
            self.map.removeItem(item)
        self.highlighted.clear()
        ends = []
        for row, (first, stop), reverse in zip(rows, intervals, directions):
            if row in self.routes and first < stop:
                route = self.routes[row][first:stop]
                if reverse: route = route[::-1]
                self.highlighted.append(self.map.plot(*route.T, pen=pg.mkPen("#159958", width=4),
                                                      connect="finite"))
                self.highlighted.append(self.map.plot(*route[[0, -1]].T, pen=None, symbol="o",
                                                      symbolSize=7, symbolBrush="#159958"))
                ends.append((route[0], route[-1]))
            else:
                ends.append(None)
        if self.endpoint is not None:
            row, index = self.endpoint
            point = self.routes[row][index]
            self.highlighted.append(self.map.plot([point[0]], [point[1]], pen=None,
                                                  symbol="o", symbolSize=11, symbolBrush="#e48a32"))
        try:
            if len(order) != len(set(order.values())):
                raise ValueError("Assign a different order number to each selected profile.")
            for row in rows:
                cut = self.project._cuts.get(self.entries[row].id, {})
                if any(stage["baked"] is not None for stage in cut.get("stages", [])):
                    raise ValueError("Reopen the source before merging a filtered Cut.")
            self.plan = self.make_plan([self.entries[row] for row in rows], intervals, directions)
            for earlier, later in zip(ends, ends[1:]):
                if earlier is None or later is None:
                    continue
                connector = np.vstack((earlier[1], later[0]))
                self.highlighted.append(self.map.plot(*connector.T, pen=pg.mkPen(
                    "#df861e", width=2, style=Qt.PenStyle.DashLine), connect="finite"))
            self.status.setText(self.plan_description())
        except (ValueError, RuntimeError) as exc:
            self.status.setText(str(exc))
        if self.endpoint is not None:
            row, j = self.endpoint
            self.status.setText(f"{self.entries[row].path.name} | trace {j+1}: select the other endpoint.")
        self.export.setEnabled(self.plan is not None and self.endpoint is None)

    def clicked(self, event):
        view = self.map.getViewBox()
        if event.button() != Qt.MouseButton.LeftButton or not view.sceneBoundingRect().contains(event.scenePos()):
            return
        point = view.mapSceneToView(event.scenePos())
        scale = np.abs(view.viewPixelSize())
        if np.any(scale == 0):
            return
        rows = self.routes if self.endpoint is None else (self.endpoint[0],)
        hits = []
        for row in rows:
            route = self.routes[row]
            delta = (route - [point.x(), point.y()]) / scale
            distances = np.linalg.norm(delta, axis=1)
            indices = np.arange(len(route))
            if len(route) > 1:
                step = np.diff(delta, axis=0)
                squared = np.einsum("ij,ij->i", step, step)
                fraction = np.divide(-np.einsum("ij,ij->i", delta[:-1], step), squared,
                                     out=np.zeros_like(squared), where=squared > 0)
                fraction = np.clip(fraction, 0., 1.)
                projected = np.linalg.norm(delta[:-1] + fraction[:, None] * step, axis=1)
                distances = np.r_[distances, projected]
                indices = np.r_[indices, indices[:-1] + (fraction > .5)]
            near = np.flatnonzero(np.isfinite(distances) & (distances <= 12.))
            hits.extend((float(distances[j]), row, int(indices[j])) for j in near)
        if not hits:
            return
        best = min(hit[0] for hit in hits)
        chosen = sorted(set((row, j) for d, row, j in hits if d <= best + .2))
        if not self.interval.isChecked():
            chosen = list({row: (row, j) for row, j in chosen}.values())
        if len(chosen) > 1:
            choices = [f"{self.entries[row].path.name} | trace {j+1}" for row, j in chosen]
            value, ok = QInputDialog.getItem(self, "Track crossing", "Choose measured trace:",
                                            choices, editable=False)
            if not ok:
                return
            row, j = chosen[choices.index(value)]
        else:
            row, j = chosen[0]
        if not self.interval.isChecked():
            item = self.table.item(row, 0)
            item.setCheckState(Qt.CheckState.Unchecked if item.checkState() == Qt.CheckState.Checked
                               else Qt.CheckState.Checked)
            return
        if self.endpoint is None:
            self.endpoint = row, j
        else:
            first, last = sorted((self.endpoint[1], j))
            self.endpoint = None
            with QSignalBlocker(self.table), QSignalBlocker(self.values[row][1]), QSignalBlocker(self.values[row][2]):
                self.table.item(row, 0).setCheckState(Qt.CheckState.Checked)
                if self.values[row][0].value() == 0: self._assign_order(row, True)
                self.values[row][1].setValue(first + 1)
                self.values[row][2].setValue(last + 1)
        self.replan()

    def save(self):
        if self.plan is None or self.endpoint is not None:
            return
        units = {entry.profile.amplitude_unit for entry in self.plan.entries}
        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        if len(units) > 1 and QMessageBox.question(self, "Amplitude compatibility",
                "Confirm compatible amplitude units. Values will not be rescaled.", yes | no, no) != yes:
            return
        first = self.plan.entries[0].path
        allow_txt = (not any(self.plan.reverse) and self.plan.output_crs is None and self.plan.z_reference is None and not any(self.plan.gap_counts)
                     and not self.plan.mixed_sample_lengths and all(
            entry.profile.source.stream == "bubbles:txt" for entry in self.plan.entries)
                     and all(self.plan.entries[k].profile.valid_mask[:,a:b].all() for k,a,b in self.plan.selected))
        from echodzpro.segy_export import rev1_sampling_compatible,rev2_sampling_compatible
        rev1=rev1_sampling_compatible(self.plan.longest_profile)
        rev2=rev2_sampling_compatible(self.plan.longest_profile)
        if not rev1 and not rev2 and not allow_txt:
            QMessageBox.warning(self,'Merge format unavailable',
                'The native sample interval, start time or sample count cannot be represented exactly '
                'by the available seismic SEG-Y writers. A Bubbles TXT export is also unavailable '
                'for this selection because it would lose gaps or metadata. No file was created.')
            return
        formats = ('Bubbles TXT (*.txt)' if not rev1 and not rev2 else
                   'SEG-Y (*.sgy *.segy)' + (';;Bubbles TXT (*.txt)' if allow_txt else ''))
        if self.plan.mixed_sample_lengths:
            QMessageBox.information(self,'Different trace lengths',
                'The merged profile keeps the longest trace length. Samples not acquired in shorter traces '
                'are marked NoData. SEG-Y is required to preserve that mask in EchoDZPRO metadata. '
                'Other programs may display those missing samples as zeros.')
        if not rev1 and rev2:
            self.status.setText('SEG-Y Rev 2.1 preserves the fractional sample interval; compatibility with other software varies.')
            QMessageBox.information(self,'SEG-Y Rev 2.1',
                'This sampling requires SEG-Y Rev 2.1. Some external programs may not support it. '
                'EchoDZPRO stores exact coordinates and validity information in extended metadata; '
                'keep the accompanying merge archive with the file.')
        elif not rev1:
            self.status.setText('SEG-Y cannot preserve this sampling; use TXT to keep the exact samples and interval.')
        name, _ = QFileDialog.getSaveFileName(self, "Save merged recording",
            str(first.with_name(first.stem + ('_merged.sgy' if rev1 or rev2 else '_merged.txt'))), formats,
            options=QFileDialog.Option.DontConfirmOverwrite)
        if not name:
            return
        from pathlib import Path
        from .qt_overwrite import confirm_outputs, publish_outputs
        destination=Path(name).absolute()
        state=None
        if destination.suffix.lower() in ('.sgy','.segy'):
            try: state=confirm_outputs(self,[destination,Path(str(destination)+'.merge.json')],
                                       [e.path for e in self.project.entries])
            except (OSError,ValueError) as exc:
                QMessageBox.warning(self,'Merge failed',str(exc));return
            if state is None:return
        options = dict(annotations={e.id: self.project.marks(e.id) for e in self.plan.entries},
                       confirm_units=True, budget=max(0, DEFAULT_BUDGET - retained(self.project)))
        if state is not None:
            import tempfile
            class StagedMergeProgress(MergeProgress):
                def execute(inner):
                    with tempfile.TemporaryDirectory(prefix='.echo-merge-publish-',dir=destination.parent) as tmp:
                        stage=Path(tmp)/destination.name
                        inner.worker.path=stage
                        result=super(StagedMergeProgress,inner).execute()
                        if result:
                            publish_outputs([(stage,destination),(Path(str(stage)+'.merge.json'),Path(str(destination)+'.merge.json'))],state,tmp,inner.worker.token)
                        return destination if result else None
            dialog=StagedMergeProgress(self.plan,name,options,self)
        else:
            dialog = MergeProgress(self.plan, name, options, self)
        try:
            self.destination = dialog.execute()
            if self.destination:
                self.accept()
        except Cancelled:
            self.status.setText("Merge cancelled.")
        except Exception as exc:
            QMessageBox.warning(self, "Merge failed", str(exc))
        finally:
            dialog.deleteLater()


class AcquisitionMergeDialog(MergeDialog):
    """Map selection for radar and compatible RSD acquisitions."""
    def __init__(self, owner):
        self.modality = str(owner.session.active.profile.modality)
        self.is_rsd = owner.session.active.profile.source.stream.startswith('rsd:')
        super().__init__(owner)
        name = 'RSD' if self.is_rsd else self.modality
        self.setWindowTitle(f'EchoDZPRO | Cut and Merge {name}')
        for label in self.findChildren(QLabel):
            if label.text() == 'Cut and Merge Seismics Mode':
                label.setText(f'Cut and Merge {name} Mode')
        for form in self.findChildren(QFormLayout):
            label = form.labelForField(self.spacing)
            if label is not None:
                label.hide()
        self.spacing.hide()

    def available_entries(self, owner):
        active = owner.session.active
        if not self.is_rsd:
            return [e for e in self.project.entries if str(e.profile.modality) == self.modality]
        candidates = [e for e in self.project.entries if e.profile.source.stream.startswith('rsd:')]
        candidates.sort(key=lambda e: (e.id != active.id, str(e.profile.modality) != self.modality))
        seen = set(); result = []
        for entry in candidates:
            if entry.profile.source.sha256 not in seen:
                seen.add(entry.profile.source.sha256); result.append(entry)
        return result

    def make_plan(self, entries, intervals, directions):
        from types import SimpleNamespace
        if len(entries) < 2:
            raise ValueError('Select at least two recordings.')
        if any(not 0 <= a < b <= e.profile.shape[1] for e, (a, b) in zip(entries, intervals)):
            raise ValueError('Each interval must contain at least one trace.')
        if self.is_rsd and any(directions): raise ValueError('Reversing RSD acquisitions is not supported.')
        return SimpleNamespace(entries=tuple(entries), intervals=tuple(intervals), reverse=tuple(directions))

    def plan_description(self):
        if self.is_rsd:
            return 'RSD merge currently requires identical acquisition headers and non-overlapping times.'
        return 'Radar axes and coordinate systems must match. Gaps are not filled automatically.'

    def save(self):
        if self.plan is None or self.endpoint is not None:
            return
        from .qt_export import ExportDialog
        from pathlib import Path
        import tempfile
        suffix = '.RSD' if self.is_rsd else '.sgy'
        first = self.plan.entries[0].path
        filename, _ = QFileDialog.getSaveFileName(self, 'Save merged recording',
            str(first.with_name(first.stem + '_merged' + suffix)),
            'RSD recordings (*.RSD)' if self.is_rsd else 'Radar SEG-Y (*.sgy)',
            options=QFileDialog.Option.DontConfirmOverwrite if not self.is_rsd else QFileDialog.Option(0))
        if not filename:
            return
        entries, intervals = self.plan.entries, self.plan.intervals
        references = {self.references.get(entry.id) for entry in entries}
        if not self.is_rsd and len(references) > 1:
            QMessageBox.warning(self, 'Merge failed', 'The selected profiles have different or unspecified coordinate systems.')
            return
        source_crs = next(iter(references)) if references else None
        state=None
        if not self.is_rsd:
            from .qt_overwrite import confirm_outputs
            try:state=confirm_outputs(self,[Path(filename)],[e.path for e in self.project.entries])
            except (OSError,ValueError) as exc:
                QMessageBox.warning(self,'Merge failed',str(exc));return
            if state is None:return
        def job(token, progress):
            if not self.is_rsd:
                from echodzpro.projects.radar_merge import merge_radar
                from .qt_overwrite import publish_outputs
                destination=Path(filename).absolute()
                with tempfile.TemporaryDirectory(prefix='.radar-merge-publish-',dir=destination.parent) as tmp:
                    stage=Path(tmp)/destination.name
                    merge_radar(entries, intervals, stage, token=token, source_crs=source_crs, reverse=self.plan.reverse)
                    publish_outputs([(stage,destination)],state,tmp,token)
                return destination
            from echodzpro.projects.rsd_merge import merge_segments
            from echodzpro.projects.rsd_cut_experimental import export_interval
            from echodzpro.readers.io import ByteSource
            with tempfile.TemporaryDirectory(prefix='.rsd-merge-input-', dir=Path(filename).absolute().parent) as tmp:
                inputs = []
                for i, (entry, (a, b)) in enumerate(zip(entries, intervals)):
                    token.check()
                    if ByteSource(entry.path).sha256(token=token) != entry.profile.source.sha256:
                        raise ValueError('An RSD source changed after import.')
                    if a == 0 and b == entry.profile.shape[1]:
                        inputs.append(entry.path); continue
                    axis = next((axis for axis in entry.profile.trace_axes
                                 if axis.kind == 'acquisition_time' and axis.unit == 'ms'), None)
                    if axis is None:
                        raise ValueError('Selected RSD channel has no acquisition times.')
                    times = np.asarray(axis.values[a:b], dtype=float)
                    if not np.isfinite(times).all() or np.any(np.diff(times) < 0):
                        raise ValueError('Selected interval has missing or unordered times.')
                    path = Path(tmp) / f'part{i}.rsd'
                    export_interval(entry.path, path, int(times[0]), int(times[-1])+1, token=token)
                    inputs.append(path)
                return merge_segments(inputs, filename, token=token)
        dialog = ExportDialog(job, self)
        dialog.bar.setRange(0, 0)
        try:
            self.destination = dialog.execute()
            if self.destination:
                self.accept()
        except Cancelled:
            self.status.setText('Merge cancelled.')
        except Exception as exc:
            QMessageBox.warning(self, 'Merge failed', str(exc))
        finally:
            dialog.deleteLater()
