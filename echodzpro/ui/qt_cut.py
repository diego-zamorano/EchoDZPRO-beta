"""Map-based split and reversible interval cut for seismic profiles."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
)
from pyproj import Transformer
from pyproj.exceptions import ProjError

from echodzpro.readers.io import Cancelled
from .map_model import visible_window
from .qt_export import ExportDialog
from .qt_merge import TrackOperationDialog


class CutDialog(TrackOperationDialog):
    def __init__(self, owner, entry):
        super().__init__(owner, "Cut", "#bd2a32")
        self.entry = entry
        self.count = entry.profile.shape[1]
        self.markers = ()
        self.undo = []
        self.redo = []
        self.result_options = None
        self.route, mapped = self._route(owner)
        self.base.setEnabled(mapped)
        self.base.setChecked(mapped and owner.track_plot.basemap)
        if self.route is not None:
            active_coordinates = entry.profile.coordinates
            for other in owner.session.project.entries:
                if other.id == entry.id or other.profile.coordinates is None:
                    continue
                coordinates = other.profile.coordinates
                reference = owner.track_plot.source_reference(other.profile)
                if mapped and reference:
                    try:
                        transform = Transformer.from_crs(reference, 3857, always_xy=True)
                        x, y = transform.transform(coordinates.x, coordinates.y)
                    except ProjError:
                        continue
                elif not mapped and not reference and (
                        (coordinates.x_unit, coordinates.y_unit, other.profile.source.stream) ==
                        (active_coordinates.x_unit, active_coordinates.y_unit, entry.profile.source.stream)
                        and entry.profile.source.stream == "bubbles:txt"):
                    x, y = coordinates.x, coordinates.y
                else:
                    continue
                self.map.plot(x, y, pen=pg.mkPen("#95a1b1", width=1), connect="finite")
                self.hover_routes.append((other.path.name, np.column_stack((x, y))))
            self.map.plot(*self.route.T, pen=pg.mkPen("#334155", width=2), connect="finite")
            self.hover_routes.insert(0, (entry.path.name, self.route))
            self.fit()
        self.marker_item = self.map.plot(symbol="o", symbolBrush="#d84246", symbolPen="w",
                                         symbolSize=9, pen=None)
        self.interval_item = self.map.plot(pen=pg.mkPen("#df861e", width=4), connect="finite")
        self.interval_points = self.map.plot(symbol="o", symbolBrush="#df861e", symbolPen="w",
                                             symbolSize=9, pen=None)
        self.map.scene().sigMouseClicked.connect(self._click)

        self.right.addWidget(QLabel(entry.path.name))
        instructions = QLabel("Select the interval endpoints on the active track, or mark split points."
                              if self.route is not None else
                              "No usable track. Enter trace numbers to split or keep an interval.")
        instructions.setWordWrap(True)
        self.right.addWidget(instructions)
        self.segments = QTableWidget(0, 3)
        self.segments.setHorizontalHeaderLabels(["First trace", "Last trace", "Trace count"])
        self.segments.horizontalHeader().setStretchLastSection(True)
        self.segments.cellClicked.connect(self._choose_segment)
        self.right.addWidget(self.segments, 1)
        marker_controls = QHBoxLayout()
        self.right.addLayout(marker_controls)
        self.pick_interval = QPushButton("Pick Interval")
        self.pick_interval.setCheckable(True)
        self.pick_interval.setEnabled(self.route is not None)
        self.pick_interval.setChecked(self.route is not None)
        self.pick_interval.toggled.connect(self._start_interval)
        self.interval_start = None
        marker_controls.addWidget(self.pick_interval)
        self.mark_split = QPushButton("Mark Split")
        self.mark_split.setCheckable(True)
        self.mark_split.setEnabled(self.route is not None)
        self.mark_split.toggled.connect(self._start_split)
        marker_controls.addWidget(self.mark_split)
        self.remove = QPushButton("Remove Cut")
        self.remove.setCheckable(True)
        self.remove.setEnabled(self.route is not None)
        self.remove.toggled.connect(self._start_removal)
        marker_controls.addWidget(self.remove)
        clear = QPushButton("Clear Cuts")
        clear.clicked.connect(lambda: self._set_markers(()))
        marker_controls.addWidget(clear)
        form = QFormLayout()
        self.right.addLayout(form)
        self.indices = QLineEdit()
        self.indices.setPlaceholderText("e.g. 120 340")
        self.indices.editingFinished.connect(self._read_indices)
        form.addRow("Split after trace(s)", self.indices)
        self.first = QSpinBox()
        self.last = QSpinBox()
        for spin in (self.first, self.last):
            spin.setRange(1, self.count)
            spin.valueChanged.connect(self._refresh)
        first, last = visible_window(owner.plot.display_geometry, owner.plot.getViewBox().viewRange()) or (0, self.count)
        self.first.setValue(first + 1)
        self.last.setValue(last)
        form.addRow("First trace to keep", self.first)
        form.addRow("Last trace to keep", self.last)
        self.mode = QComboBox()
        self.previously_processed = any(s["baked"] is not None for s in
                                        owner.session.project._cuts.get(entry.id, {}).get("stages", ()))
        self.mode.addItems(["Current samples (previous processing applied)" if self.previously_processed else "Original samples",
                            "Processed samples (visible layers)"])
        self.mode.currentIndexChanged.connect(self._formats)
        form.addRow("Samples", self.mode)
        self.format = QComboBox()
        form.addRow("Output format", self.format)
        self._formats()

        if entry.profile.segy_delays_ms is not None:
            notice = QLabel("SEG-Y segments retain native trace delays and original trace headers. "
                            "Trace IDs are renumbered when reopened; the source ID range is recorded "
                            "in the textual header. Samples use IEEE Float32; original samples must be exactly "
                            "representable. The filter recipe and coordinate system chosen in Settings "
                            "are not embedded.")
            notice.setWordWrap(True)
            self.right.addWidget(notice)
        elif self.previously_processed:
            notice = QLabel("The current samples include previous processing. The earlier filter recipe "
                            "is not embedded in the exported SEG-Y.")
            notice.setWordWrap(True)
            self.right.addWidget(notice)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.right.addWidget(self.status)
        self.split = QPushButton("Split Track and Export Segments...")
        self.split.clicked.connect(self._save)
        self.right.addWidget(self.split)
        self.apply = QPushButton("Keep Interval in Project")
        self.apply.clicked.connect(self._keep)
        self.right.addWidget(self.apply)
        close = QPushButton("Close")
        close.clicked.connect(self.reject)
        self.right.addWidget(close)
        for key, action in (("Ctrl+Z", self._undo), ("Ctrl+Shift+Z", self._redo)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.activated.connect(action)
        self._refresh()

    def _start_interval(self, enabled):
        self.interval_start = None
        self._refresh()
        if enabled:
            self.remove.setChecked(False)
            self.mark_split.setChecked(False)
            self.status.setText("Select either endpoint of the interval on the map.")

    def _start_split(self, enabled):
        if enabled:
            self.pick_interval.setChecked(False)
            self.remove.setChecked(False)

    def _start_removal(self, enabled):
        if enabled:
            self.pick_interval.setChecked(False)
            self.mark_split.setChecked(False)

    def _route(self, owner):
        profile = self.entry.profile
        c = profile.coordinates
        if c is None:
            return None, False
        route = np.column_stack((c.x, c.y))
        crs = owner.track_plot.source_reference(profile)
        if crs:
            try:
                transform = Transformer.from_crs(crs, 3857, always_xy=True)
                mapped = np.column_stack(transform.transform(c.x, c.y))
                if np.isfinite(mapped).all(axis=1).sum() >= 2:
                    return mapped, True
            except ProjError:
                pass
        valid = np.isfinite(route).all(axis=1)
        return (route, False) if valid.sum() >= 2 else (None, False)

    def _formats(self):
        self.format.clear()
        baked = self.previously_processed
        if self.mode.currentIndex() == 0 and self.entry.profile.source.stream == "bubbles:txt" and not baked:
            self.format.addItem("Bubbles TXT", ".txt")
        self.format.addItem("SEG-Y", ".sgy")

    def _read_indices(self):
        try:
            values = tuple(sorted(int(v) for v in self.indices.text().replace(",", " ").split()))
            if len(set(values)) != len(values) or any(not 1 <= v < self.count for v in values):
                raise ValueError
        except ValueError:
            self.status.setText("Use distinct integer trace numbers before the final trace.")
            self.split.setEnabled(False)
            return False
        self._set_markers(values)
        return True

    def _set_markers(self, values, record=True):
        if record and values != self.markers:
            self.undo.append(self.markers)
            self.redo.clear()
        self.markers = values
        self.indices.setText(" ".join(map(str, self.markers)))
        self._refresh()

    def _undo(self):
        if self.undo:
            self.redo.append(self.markers)
            self._set_markers(self.undo.pop(), record=False)

    def _redo(self):
        if self.redo:
            self.undo.append(self.markers)
            self._set_markers(self.redo.pop(), record=False)

    def _refresh(self):
        if not hasattr(self, "apply"):
            return
        first, last = self.first.value(), self.last.value()
        self.apply.setEnabled(self.interval_start is None and first <= last
                              and (first != 1 or last != self.count))
        self.split.setEnabled(bool(self.markers))
        self.status.setText(f"{len(self.markers)} cut point(s) | "
                            f"{max(0, last-first+1)} of {self.count} traces in interval")
        edges = (0, *self.markers, self.count)
        self.segments.setRowCount(len(edges)-1)
        for row, (a, b) in enumerate(zip(edges, edges[1:])):
            for col, value in enumerate((a+1, b, b-a)):
                item = QTableWidgetItem(str(value))
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.segments.setItem(row, col, item)
        if self.route is not None:
            points = self.route[np.asarray(self.markers, dtype=int) - 1]
            self.marker_item.setData(*points.T)
            self.interval_item.setData(*self.route[first-1:last].T)
            indices = [self.interval_start-1] if self.interval_start is not None else [first-1, last-1]
            self.interval_points.setData(*self.route[indices].T)

    def _choose_segment(self, row, _column):
        edges = (0, *self.markers, self.count)
        with QSignalBlocker(self.first), QSignalBlocker(self.last):
            self.first.setValue(edges[row] + 1)
            self.last.setValue(edges[row + 1])
        self._refresh()

    def _click(self, event):
        if self.route is None or event.button() != Qt.MouseButton.LeftButton:
            return
        view = self.map.getViewBox()
        if not view.sceneBoundingRect().contains(event.scenePos()):
            return
        point = view.mapSceneToView(event.scenePos())
        scale = np.abs(view.viewPixelSize())
        if np.any(scale == 0):
            return
        candidates = (np.asarray(self.markers) - 1 if self.remove.isChecked() else
                      np.arange(self.count-1))
        if not len(candidates):
            return
        delta = (self.route[candidates] - [point.x(), point.y()]) / scale
        if not self.remove.isChecked():
            # Snap clicks between GPS vertices to the closest endpoint of
            # that measured segment. A GPS gap must never be bridged.
            step = (self.route[candidates + 1] - self.route[candidates]) / scale
            step_squared = np.einsum("ij,ij->i", step, step)
            fraction = np.divide(-np.einsum("ij,ij->i", delta, step), step_squared,
                                 out=np.zeros_like(step_squared), where=step_squared > 0)
            fraction = np.clip(fraction, 0., 1.)
            projected = delta + fraction[:, None] * step
            nearest = candidates + (fraction > .5)
            delta = np.where(np.isfinite(projected).all(axis=1)[:, None], projected, delta)
            candidates = nearest
        distance = np.linalg.norm(delta, axis=1)
        near = np.flatnonzero(np.isfinite(distance) & (distance <= 12.))
        if not len(near):
            return
        best = float(distance[near].min())
        choices = np.unique(candidates[near[distance[near] <= best + .05]]) + 1
        if not self.pick_interval.isChecked():
            choices = choices[choices < self.count]
        if not len(choices):
            return
        if len(choices) > 1:
            from PySide6.QtWidgets import QInputDialog
            value, ok = QInputDialog.getItem(self, "Track crossing", "Choose measured trace:",
                                             list(map(str, choices)), editable=False)
            if not ok:
                return
            trace = int(value)
        else:
            trace = int(choices[0])
        if self.pick_interval.isChecked():
            if self.interval_start is None:
                self.interval_start = trace
                self._refresh()
                self.status.setText(f"Trace {trace} selected. Select the other endpoint.")
            else:
                first, last = sorted((self.interval_start, trace))
                self.interval_start = None
                with QSignalBlocker(self.first), QSignalBlocker(self.last):
                    self.first.setValue(first)
                    self.last.setValue(last)
                self._refresh()
            return
        markers = set(self.markers)
        if self.remove.isChecked():
            markers.discard(trace)
        else:
            markers.add(trace)
        self._set_markers(tuple(sorted(markers)))

    def _keep(self):
        if self.apply.isEnabled():
            self.result_options = (self.first.value(), self.last.value(), bool(self.mode.currentIndex()))
            self.accept()

    def _save(self):
        if not self._read_indices() or not self.markers:
            return
        from echodzpro.projects.cut_export import export_segments
        from .qt_export import _export_source_reference
        target = QFileDialog.getExistingDirectory(self, "Export cut segments", str(self.entry.path.parent))
        if not target:
            return
        boundaries = self.markers
        suffix = self.format.currentData()
        filtered = bool(self.mode.currentIndex())
        crs = _export_source_reference(self.parent(), self.entry.profile)
        if suffix == '.sgy' and self.entry.profile.segy_delays_ms is None:
            from echodzpro.segy_export import seismic_export_revision
            try:revision=seismic_export_revision(self.entry.profile)
            except ValueError as exc:
                QMessageBox.warning(self,'Export SEG-Y',str(exc));return
            if revision==2:
                QMessageBox.information(self,'SEG-Y Rev 2.1',
                    'This sampling requires SEG-Y Rev 2.1. Some external programs may not support it.')

        import os
        from echodzpro.readers.rsd_project import retained
        budget = max(0, int(os.environ.get("ECHODZPRO_MEMORY_MIB", "1024")) * 1024**2
                     - retained(self.parent().session.project))
        cache_directory = os.environ.get("ECHODZPRO_CACHE_DIRECTORY") or None
        state=None
        if suffix == '.sgy':
            from pathlib import Path
            from .qt_overwrite import confirm_outputs
            outputs=[Path(target)/f'{self.entry.path.stem}_cut{index:03d}.sgy' for index in range(1,len(boundaries)+2)]
            try:state=confirm_outputs(self,outputs+[p.with_suffix('.epick') for p in outputs],
                                      [e.path for e in self.parent().session.project.entries])
            except (OSError,ValueError) as exc:
                QMessageBox.warning(self,'Cut export failed',str(exc));return
            if state is None:return
        def job(token, progress):
            if state is None:
                return export_segments(self.entry, boundaries, target, suffix=suffix,
                                   filtered=filtered, previous_processing=self.previously_processed,
                                   crs=crs, token=token, progress=progress,
                                   budget=budget, cache_directory=cache_directory)
            import tempfile
            from .qt_overwrite import publish_outputs
            with tempfile.TemporaryDirectory(prefix='.echo-cut-publish-',dir=target) as tmp:
                stages=export_segments(self.entry,boundaries,tmp,suffix=suffix,filtered=filtered,
                    previous_processing=self.previously_processed,crs=crs,token=token,progress=progress,
                    budget=budget,cache_directory=cache_directory)
                pairs=[]
                for stage,dest in zip(stages,outputs):
                    pick=stage.with_suffix('.epick')
                    if pick.exists():pairs.append((pick,dest.with_suffix('.epick')))
                    pairs.append((stage,dest))
                publish_outputs(pairs,state,tmp,token)
            return tuple(outputs)

        dialog = ExportDialog(job, self)
        try:
            result = dialog.execute()
            self.status.setText(f"Exported {len(result)} segments.")
            if result and QMessageBox.question(self,'Cut segments',
                    'Import the exported segments into the project and display the first one?',
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
                self.parent()._import_transaction([str(p) for p in result],'append',focus_imported=True)
        except Cancelled:
            self.status.setText("Export cancelled.")
        except (OSError, RuntimeError, ValueError, MemoryError) as exc:
            QMessageBox.warning(self, "Cut export failed", str(exc))
        finally:
            dialog.deleteLater()


class RSDCutDialog(CutDialog):
    """Select an acquisition interval and export all its native channels."""
    def __init__(self, owner, entry):
        super().__init__(owner, entry)
        self.setWindowTitle('Cut RSD')
        for label in self.findChildren(QLabel):
            if label.text() == 'Cut Seismics Mode':
                label.setText('Cut RSD Mode')
        for widget in (self.mark_split, self.remove, self.split, self.indices,
                       self.mode, self.format, self.segments):
            widget.hide()
        for button in self.findChildren(QPushButton):
            if button.text() == 'Clear Cuts':
                button.hide()
        for label in self.findChildren(QLabel):
            if label.text().startswith('Select the interval endpoints'):
                label.setText('Select both endpoints on the track, or enter trace numbers below.')
            elif label.text().startswith('No usable track.'):
                label.setText('No usable track. Enter the first and last trace to export.')
        # The seismic-only fields and actions must not imply filtered RSD export.
        for form in self.findChildren(QFormLayout):
            for field in (self.indices, self.mode, self.format):
                label = form.labelForField(field)
                if label is not None:
                    label.hide()
        notice = QLabel('Exports the original records of all channels in the selected time interval. '
                        'Filters, pickings and annotations are not embedded in the RSD.')
        notice.setWordWrap(True)
        self.right.insertWidget(1, notice)
        self.apply.setText('Export selected interval...')
        self.apply.setToolTip('Export original RSD records from all channels in this time interval.')

    def _keep(self):
        if not self.apply.isEnabled():
            return
        profile = self.entry.profile
        axis = next((a for a in profile.trace_axes if a.kind == 'acquisition_time' and a.unit == 'ms'), None)
        if axis is None:
            QMessageBox.warning(self, 'Cut RSD', 'This channel has no acquisition times.')
            return
        first, last = self.first.value() - 1, self.last.value() - 1
        times = np.asarray(axis.values[first:last + 1], dtype=float)
        if not len(times) or not np.isfinite(times).all() or np.any(np.diff(times) < 0):
            QMessageBox.warning(self, 'Cut RSD', 'The selected interval has missing or unordered acquisition times.')
            return
        start, stop = int(times[0]), int(times[-1]) + 1
        suggested = str(self.entry.path.with_name(self.entry.path.stem + '_cut.RSD'))
        path, _ = QFileDialog.getSaveFileName(self, 'Export RSD interval', suggested, 'RSD recordings (*.RSD)')
        if not path:
            return
        from echodzpro.projects.rsd_cut_experimental import export_interval
        def job(token, progress):
            return export_interval(self.entry.path, path, start, stop, token=token)
        dialog = ExportDialog(job, self)
        dialog.bar.setRange(0, 0)
        try:
            result = dialog.execute()
            self.status.setText(f'Saved {result.name}.')
            if QMessageBox.question(self,'Cut RSD',f'Saved {result.name}. Import and display it?',
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
                self.parent()._import_transaction([str(result)],'append',focus_imported=True)
        except Cancelled:
            self.status.setText('Export cancelled.')
        except Exception as exc:
            QMessageBox.warning(self, 'Cut RSD failed', str(exc))
        finally:
            dialog.deleteLater()


class RadarCutDialog(RSDCutDialog):
    """Export a radar interval to an EchoDZPRO-readable radar SEG-Y."""
    def __init__(self, owner, entry):
        super().__init__(owner, entry)
        self.setWindowTitle('Cut radar')
        for label in self.findChildren(QLabel):
            if label.text() == 'Cut RSD Mode':
                label.setText('Cut Radar Mode')
        self.apply.setText('Export radar interval...')
        self.apply.setToolTip('Export original radar samples as SEG-Y.')
        for label in self.findChildren(QLabel):
            if label.text().startswith('Exports the original records'):
                label.setText('Exports original radar samples to SEG-Y. Filters, pickings and annotations are not included.')

    def _keep(self):
        if not self.apply.isEnabled():
            return
        from pathlib import Path
        from .qt_export import _export_source_reference
        profile = self.entry.profile
        first, last = self.first.value()-1, self.last.value()
        suggested = str(self.entry.path.with_name(self.entry.path.stem + '_cut.sgy'))
        path, _ = QFileDialog.getSaveFileName(self, 'Export radar interval', suggested, 'SEG-Y (*.sgy)',
                                             options=QFileDialog.Option.DontConfirmOverwrite)
        if not path:
            return
        source_crs = _export_source_reference(self.parent(), profile)
        from .qt_overwrite import confirm_outputs
        try:state=confirm_outputs(self,[Path(path)],[e.path for e in self.parent().session.project.entries])
        except (OSError,ValueError) as exc:
            QMessageBox.warning(self,'Cut radar failed',str(exc));return
        if state is None:return
        def job(token, progress):
            import os, tempfile
            from echodzpro.radar_products import export_radar
            from echodzpro.radar_segy import read_radar_segy
            destination = Path(path).absolute()
            if profile.segy_delays_ms is not None:
                raise ValueError('Variable-delay SEG-Y cannot be exported safely by this radar writer.')
            q = profile.take_traces(range(first, last))
            with tempfile.TemporaryDirectory(prefix='.radar-cut-', dir=destination.parent) as tmp:
                stage = Path(tmp) / 'interval.sgy'
                export_radar(q, stage, source_crs=source_crs, token=token, progress=progress)
                reread = read_radar_segy(stage, token=token)
                if (reread.shape != q.shape or not np.array_equal(reread.valid_mask, q.valid_mask)
                    or not np.array_equal(reread.amplitudes[q.valid_mask], q.amplitudes[q.valid_mask])
                    or not np.array_equal(reread.record_ids, q.record_ids)
                    or not np.array_equal(reread.sample_axes[0].values, q.sample_axes[0].values)
                    or reread.trace_headers != q.trace_headers
                    or reread.trace_header_sources != q.trace_header_sources
                    or reread.companion_sha256 != q.companion_sha256
                    or ((q.coordinates is None) != (reread.coordinates is None))
                    or (q.coordinates is not None and not (
                        np.array_equal(q.coordinates.x, reread.coordinates.x, equal_nan=True)
                        and np.array_equal(q.coordinates.y, reread.coordinates.y, equal_nan=True)))):
                    raise ValueError('Radar SEG-Y readback differs from the selected interval.')
                if (len(reread.trace_axes) != len(q.trace_axes) or
                    any(not np.array_equal(a.values, b.values, equal_nan=True)
                        for a, b in zip(reread.trace_axes, q.trace_axes))):
                    raise ValueError('Radar SEG-Y readback has different trace axes.')
                if q.coordinates is not None:
                    a, b = q.coordinates.z, reread.coordinates.z
                    if (a is None) != (b is None) or (a is not None and not np.array_equal(a, b, equal_nan=True)):
                        raise ValueError('Radar SEG-Y readback has different elevations.')
                token.check()
                from .qt_overwrite import publish_outputs
                publish_outputs([(stage,destination)],state,tmp,token)
            return destination
        dialog = ExportDialog(job, self)
        try:
            result = dialog.execute()
            self.status.setText(f'Saved {result.name}.')
            if QMessageBox.question(self,'Cut radar',f'Saved {result.name}. Import and display it?',
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes:
                self.parent()._import_transaction([str(result)],'append',focus_imported=True)
        except Cancelled:
            self.status.setText('Export cancelled.')
        except Exception as exc:
            QMessageBox.warning(self, 'Cut radar failed', str(exc))
        finally:
            dialog.deleteLater()
