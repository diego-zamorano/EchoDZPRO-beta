"""Non-modal native picking; Qt only adapts the scientific model."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QObject,Qt,QThread,Signal,Slot,QPoint,QPointF
from PySide6.QtGui import QPainter,QPen,QColor,QCursor
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QProgressBar,QPushButton,QWidget
from echodzpro.picking.rsd import detect_bottom,Detection
from echodzpro.domain import Modality
from echodzpro.picking.unified import native_pick,manual_segment,smart_anchors,display_factor,SeismicDetection,RadarDetection,radar_smart,GPR_DETECTION
from echodzpro.picking.catalog import Provenance
from echodzpro.readers.io import CancellationToken, Cancelled
from .viewer import native_value


class EraserCursor(QWidget):
    """Circular cursor sized in viewport logical pixels, independent of zoom."""
    def __init__(self, parent):
        super().__init__(parent)
        self.radius = 15
        self.center = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.hide()

    def place(self, center):
        self.center = QPoint(center)
        self.setFixedSize(2 * self.radius + 6, 2 * self.radius + 6)
        self.move(self.center.x() - self.radius - 3, self.center.y() - self.radius - 3)
        self.show()
        self.raise_()
        self.update()

    def resize_radius(self, change):
        self.radius = max(5, min(200, self.radius + change))
        if self.center is not None and self.isVisible():
            self.place(self.center)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for color, width in ((QColor("black"), 3), (QColor("white"), 1)):
            painter.setPen(QPen(color, width))
            painter.drawEllipse(QPoint(self.radius + 3, self.radius + 3), self.radius, self.radius)


class BottomWorker(QThread):
    progress=Signal(int)
    def __init__(self,profile,config,parent):
        super().__init__(parent)
        self.profile=profile; self.config=config; self.token=CancellationToken()
        self.result=None; self.error=None
    def run(self):
        try:
            self.result=detect_bottom(self.profile,config=self.config,token=self.token,
                progress=lambda d,t:self.progress.emit(int(100*d/max(1,t))))
        except Exception as e: self.error=e

class BottomDialog(QDialog):
    def __init__(self,profile,config,parent):
        super().__init__(parent)
        self.setWindowTitle("Automatic bottom detection")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        layout=QVBoxLayout(self)
        self.label=QLabel("Searching native echoes...")
        self.bar=QProgressBar(); self.bar.setRange(0,100)
        self.cancel=QPushButton("Cancel")
        for w in (self.label,self.bar,self.cancel):layout.addWidget(w)
        self.worker=BottomWorker(profile,config,self)
        self.worker.progress.connect(self.bar.setValue)
        self.worker.finished.connect(self.accept)
        self.cancel.clicked.connect(self.reject)
    def reject(self):
        self.worker.token.cancel()
        self.cancel.setEnabled(False); self.label.setText("Cancelling...")
    def execute(self):
        self.worker.start()
        self.exec()
        self.worker.wait()
        self.worker.token.check()
        if self.worker.error is not None: raise self.worker.error
        return self.worker.result

class RecordedBottomWorker(QThread):
    progress=Signal(int)
    def __init__(self,catalog,parent):
        super().__init__(parent)
        self.catalog=catalog;self.token=CancellationToken();self.result=None;self.error=None
    def run(self):
        from echodzpro.picking.rsd import recorded_bottom_updates
        try:
            self.result=recorded_bottom_updates(self.catalog,token=self.token,
                progress=lambda done,total:self.progress.emit(int(100*done/max(total,1))))
        except Exception as exc:self.error=exc

class RecordedBottomDialog(BottomDialog):
    def __init__(self,catalog,parent):
        QDialog.__init__(self,parent)
        self.setWindowTitle('Load automatic picking')
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        layout=QVBoxLayout(self)
        self.label=QLabel('Loading recorded bottom...')
        self.bar=QProgressBar();self.bar.setRange(0,100)
        self.cancel=QPushButton('Cancel')
        for widget in (self.label,self.bar,self.cancel):layout.addWidget(widget)
        self.worker=RecordedBottomWorker(catalog,self)
        self.worker.progress.connect(self.bar.setValue)
        self.worker.finished.connect(self.accept)
        self.cancel.clicked.connect(self.reject)

class SmartPreviewWorker(QThread):
    def __init__(self, plot, anchors, context, seismic, radar, sonar):
        super().__init__(plot)
        self.profile = plot.profile
        self.geometry = plot.display_geometry
        self.processing = plot.processing
        self.anchors = tuple(anchors)
        self.context = context
        self.seismic = seismic
        self.radar = radar
        self.sonar = sonar
        self.interpolation = plot.picking_tool.smart_interpolation
        cache = plot._preview_cache
        self.radar_samples = (cache.radar_result if cache.profile is self.profile and
                              cache.stack == self.processing else None)
        self.token = CancellationToken()
        self.result = None
        self.error = None

    def run(self):
        from echodzpro.picking.unified import reflector_segment, seismic_smart
        from .viewer import sample_grid

        profile = self.profile
        check = self.token.check
        try:
            check()
            if profile.modality in (Modality.TRADITIONAL, Modality.CLEARVU):
                from echodzpro.picking.rsd import smart_anchors as sonar_smart
                from .sidevu import display_counts
                from .viewer import sonar_filtered_samples
                def read(cols):
                    check()
                    samples = np.arange(profile.shape[0])[:, None]
                    valid = profile.valid_mask[:, cols]
                    if self.processing is not None and self.processing.layers:
                        indices = np.broadcast_to(samples, valid.shape)
                        return sonar_filtered_samples(profile, self.processing, indices, cols,
                                                      valid, check=check)
                    raw = display_counts(profile, samples, cols)
                    return np.where(valid, raw, np.nan)
                result = sonar_smart(profile, self.anchors, config=self.sonar,
                                     read_columns=read, check=check)
            elif str(profile.modality) in ("GPR", "Airborne radar"):
                def read(cols):
                    check()
                    if self.radar_samples is not None:
                        return self.radar_samples[:, cols]
                    return sample_grid(profile, self.geometry, np.arange(profile.shape[0]), cols,
                                       self.processing, check=check)
                result = radar_smart(profile, self.anchors, config=self.radar,
                                     read_columns=read, check=check)
            elif self.seismic.polarity == "Reflector":
                result = reflector_segment(profile, self.anchors, self.seismic, self.processing, check=check)
            else:
                def read(cols):
                    check()
                    return sample_grid(profile, self.geometry, np.arange(profile.shape[0]), cols,
                                       self.processing, check=check)
                result = seismic_smart(profile, self.anchors, config=self.seismic,
                                       read_columns=read, check=check)
            check()
            from echodzpro.picking.interpolation import smooth_smart
            result=smooth_smart(profile,result,self.anchors,self.interpolation,check=check)
            self.result = result
        except Cancelled:
            pass
        except Exception as exc:
            self.error = str(exc)


class PickingTool(QObject):
    def __init__(self,plot):
        super().__init__(plot)
        self.plot=plot; self.mode=None; self.context=None; self.anchors=[]; self.pending=None
        self._smart_worker = None
        self.busy_changed = None
        self.smart_failed = None
        from PySide6.QtWidgets import QGraphicsPathItem
        self.bands=[]
        for color in ((5,217,158,55),(255,135,20,85)):
            band=QGraphicsPathItem()
            band.setPen(pg.mkPen(None))
            band.setBrush(pg.mkBrush(*color))
            band.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            plot.addItem(band,ignoreBounds=True)
            band.setZValue(34)
            band.hide()
            self.bands.append(band)
        self.anchor_history = {"undo": [], "redo": []}
        self.history_changed = None
        self._radar_configs = {Modality.GPR: GPR_DETECTION, Modality.AIRBORNE: RadarDetection()}
        self.manual_interpolation='Linear';self.smart_interpolation='Linear'
        self.config=Detection(); self.seismic_config=SeismicDetection(polarity="Reflector",contrast=.30,corridor_ms=5.)
        self.read_context=None; self.commit=None; self.notice=None
        self.curves={}
        self.dots={}
        self.preview=pg.PlotDataItem(pen=pg.mkPen("#ffed66",width=2,style=Qt.PenStyle.DashLine),connect="finite")
        self.markers=pg.PlotDataItem(pen=None,symbol="o",symbolSize=8,symbolBrush="#ffed66")
        self.eraser_cursor=EraserCursor(plot.viewport())
        self._erase_keys=set()
        self._erase_last=None
        self._erase_preview=None
        for item in (self.preview,self.markers):
            plot.addItem(item,ignoreBounds=True); item.setZValue(40); item.hide()
        plot.scene().sigMouseClicked.connect(self.click)

    def say(self,text):
        if self.notice: self.notice(text)

    @property
    def radar_config(self):
        return self._radar_configs[self.plot.profile.modality]

    @radar_config.setter
    def radar_config(self, config):
        self._radar_configs[self.plot.profile.modality] = config

    @property
    def busy(self):
        return self._smart_worker is not None

    def clear(self):
        if self.busy:
            self._smart_worker.token.cancel()
        if self._erase_preview is not None:
            self._restore_erase_preview()
        self._erase_keys.clear()
        self._erase_last=None
        self.eraser_cursor.hide()
        self.eraser_cursor.center=None
        was=self.mode is not None
        old_mode=self.mode
        self.mode=None; self.context=None; self.anchors=[]; self.pending=None
        self.preview.hide(); self.markers.hide()
        for band in self.bands:band.hide()
        for stack in self.anchor_history.values():
            stack.clear()
        if was:
            self.plot.unsetCursor()
            if old_mode in ('manual','smart'):self.plot.viewport().unsetCursor()
            if self.history_changed:
                self.history_changed()

    def refresh(self,catalog):
        current=self.read_context() if self.read_context else None
        if self.context is not None and current!=self.context: self.clear()
        if current is not None and catalog is not None:
            color = catalog.get(current[1]).color
            self.preview.setPen(pg.mkPen(color, width=2, style=Qt.PenStyle.DashLine))
            self.preview.setShadowPen(None)
            self.markers.setSymbolBrush(color)
            self.markers.setSymbolPen(None)
        g=self.plot.display_geometry
        active=set()
        if catalog is not None and not self.plot.airborne_surface_active and display_factor(catalog.profile,g) is not None:
            p=catalog.profile
            x=g.x.trace_coordinate(np.arange(p.shape[1]))
            factor=display_factor(p,g)
            for h in catalog.horizons:
                if not h.visible: continue
                active.add(h.id)
                if h.id not in self.curves:
                    curve=pg.PlotDataItem(connect="finite")
                    self.plot.addItem(curve,ignoreBounds=True); curve.setZValue(20)
                    self.curves[h.id]=curve
                    dots=pg.ScatterPlotItem()
                    self.plot.addItem(dots,ignoreBounds=True);dots.setZValue(21)
                    self.dots[h.id]=dots
                y=np.full(p.shape[1],np.nan)
                for key,pick in h.picks.items():
                    j=p.position_of(key)
                    if j is not None:y[j]=pick.value/factor
                curve=self.curves[h.id]
                curve.setPen(pg.mkPen(h.color,width=1.7))
                curve.setShadowPen(None)
                finite=np.isfinite(x)&np.isfinite(y)
                # Keep NaN gaps for lines; never hand NaN locations to ScatterPlotItem.
                curve.setData(x,y,connect=self._connections(p, x, y, p.record_ids),symbol=None)
                dots=self.dots[h.id]
                dots.setData(x=x[finite],y=y[finite],symbol="o",size=3,brush=h.color,pen=None)
                dots.setVisible(bool(finite.any()))
        for k in set(self.curves)-active:
            self.plot.removeItem(self.curves.pop(k))
            self.plot.removeItem(self.dots.pop(k))

    def start(self,mode):
        if self.plot.annotation_tool:self.plot.annotation_tool.clear()
        self.clear()
        context=self.read_context() if self.read_context else None
        if context is None:return
        self.plot.measurement.clear()
        self.context=context; self.mode=mode
        self.plot.setFocus()
        if mode in ('manual','smart'):
            self.plot._update_picking_cursor(self.plot.viewport().mapFromGlobal(QCursor.pos()))
        else:
            self.plot.setCursor(Qt.CursorShape.CrossCursor)
        if mode == "gap":
            self.eraser_hover(self.plot.viewport().mapFromGlobal(QCursor.pos()))
        if self.history_changed:
            self.history_changed()
        self.say({"manual":f"Click anchors; Enter commits {self.manual_interpolation.lower()} segments; Esc cancels.",
                  "gap":"Click or drag to erase the active horizon. + / - changes circle size; Esc exits.",
                  "smart":"Select two or more anchors on the same reflector. Enter to continue. Esc cancels."}[mode]
                 + (" Instrument time (ns)." if str(self.plot.profile.modality)=="Airborne radar" else "")
                 + (" Recorded bottom may guide matching anchors; gaps remain where echoes are absent."
                    if mode=="smart" and self.plot.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU) else ""))

    def click(self,event):
        if self.mode is None or event.button()!=Qt.MouseButton.LeftButton:return
        vb=self.plot.getViewBox()
        if not vb.sceneBoundingRect().contains(event.scenePos()):return
        v=vb.mapSceneToView(event.scenePos()); event.accept()
        self.select(v.x(),v.y())

    def _xy(self,updates):
        p,g=self.plot.profile,self.plot.display_geometry
        factor=display_factor(p,g)
        return ([float(g.x.trace_coordinate(p.position_of(k))) for k,_ in updates],
                [np.nan if v is None else v.value/factor for _,v in updates])

    @staticmethod
    def _connections(profile, x, y, records):
        if profile.modality not in (Modality.GPR, Modality.AIRBORNE):
            return "finite"
        valid = np.isfinite(x) & np.isfinite(y)
        if not valid.size:
            return "finite"
        return np.r_[valid[:-1] & valid[1:] & (np.diff(records) == 1), False]

    def _show_preview(self):
        profile = self.plot.profile
        x, y = self._xy(self.pending)
        records = [key.record for key, _ in self.pending]
        self.preview.setData(x, y, connect=self._connections(profile, x, y, records))

    def select(self,x,y):
        if self.mode is None:return
        if self.read_context()!=self.context:
            self.clear(); self.say("Picking context changed.");return
        p,g=self.plot.profile,self.plot.display_geometry
        try:
            if self.mode=="gap":
                center=self.plot.mapFromScene(self.plot.getViewBox().mapViewToScene(QPointF(x,y)))
                if self.begin_erase(center):
                    self.end_erase(center)
                return
            v=native_value(p,g,x,y)
            if v is None:raise ValueError("Select a valid native sample.")
            j,i=v[:2]
            # New click on the same ping replaces its previous anchor.
            updated = sorted([a for a in self.anchors if a[0]!=j]+[(j,i)])
            if updated == self.anchors:
                return
            self._remember("undo")
            self.anchor_history["redo"].clear()
            self.anchors = updated
            self._redraw_anchors()
        except (ValueError,TypeError,IndexError,RuntimeError) as e:
            self.say(str(e))

    def eraser_hover(self, position):
        if self.mode != "gap":
            return
        scene=self.plot.mapToScene(position)
        if self.plot.getViewBox().sceneBoundingRect().contains(scene):
            self.eraser_cursor.place(position)
        else:
            self.eraser_cursor.hide()

    def resize_eraser(self, change):
        self.eraser_cursor.resize_radius(change)
        self.say(f"Eraser diameter: {self.eraser_cursor.radius * 2} px. Click or drag; Esc exits.")

    def begin_erase(self, position):
        if self.mode != "gap" or self.read_context()!=self.context:
            return False
        if not self.plot.getViewBox().sceneBoundingRect().contains(self.plot.mapToScene(position)):
            return False
        self._erase_keys.clear()
        self._erase_last=QPoint(position)
        curve=self.curves.get(self.context[1])
        if curve is not None:
            x,y=curve.getData()
            if x is not None and y is not None and len(x)==len(y)==self.plot.profile.shape[1]:
                self._erase_preview=(np.array(x,copy=True),np.array(y,copy=True))
        self.eraser_hover(position)
        self._erase_at(position)
        return True

    def _erase_at(self, position, previous=None):
        if self._erase_last is None or self.read_context()!=self.context:
            return
        p,g=self.plot.profile,self.plot.display_geometry
        factor=display_factor(p,g)
        if factor is None:
            return
        view=self.plot.getViewBox()
        radius=self.eraser_cursor.radius
        previous=position if previous is None else previous
        start=QPointF(previous)
        delta=np.array((position.x()-previous.x(),position.y()-previous.y()),dtype=float)
        length2=float(delta@delta)
        left_pixel=min(previous.x(),position.x())-radius
        right_pixel=max(previous.x(),position.x())+radius
        left=view.mapSceneToView(self.plot.mapToScene(QPoint(left_pixel,position.y()))).x()
        right=view.mapSceneToView(self.plot.mapToScene(QPoint(right_pixel,position.y()))).x()
        bounds=np.asarray(g.x.position([min(left,right),max(left,right)]),dtype=float)
        if not np.isfinite(bounds).all():
            return
        first=max(0,int(np.floor(min(bounds)))-1)
        last=min(p.shape[1],int(np.ceil(max(bounds)))+2)
        horizon=self.context[2].get(self.context[1])
        added=False
        for j in range(first,last):
            key=p.key_at(j)
            pick=horizon.picks.get(key)
            if pick is None or key in self._erase_keys:
                continue
            x=float(g.x.trace_coordinate(j))
            if not np.isfinite(x):
                continue
            point=view.mapViewToScene(QPointF(x,pick.value/factor))
            if not view.sceneBoundingRect().contains(point):
                continue
            point=self.plot.viewportTransform().map(point)
            offset=np.array((point.x()-start.x(),point.y()-start.y()))
            fraction=0. if length2 == 0 else float(np.clip((offset@delta)/length2,0.,1.))
            residual=offset-fraction*delta
            if float(residual@residual) <= radius**2:
                self._erase_keys.add(key)
                added=True
        if added and self._erase_preview is not None:
            self._draw_erase_preview()

    def _draw_erase_preview(self):
        x,y=self._erase_preview
        y=y.copy()
        p=self.plot.profile
        for key in self._erase_keys:
            j=p.position_of(key)
            if j is not None and j < len(y):y[j]=np.nan
        curve=self.curves.get(self.context[1])
        dots=self.dots.get(self.context[1])
        if curve is None or dots is None:
            return
        curve.setData(x,y,connect=self._connections(p,x,y,p.record_ids),symbol=None)
        finite=np.isfinite(x)&np.isfinite(y)
        dots.setData(x=x[finite],y=y[finite],symbol="o",size=3,
                     brush=self.context[2].get(self.context[1]).color,pen=None)
        dots.setVisible(bool(finite.any()))

    def _restore_erase_preview(self):
        saved=self._erase_preview
        self._erase_preview=None
        if saved is not None and self.context is not None:
            self.refresh(self.context[2])

    def move_erase(self, position):
        self.eraser_hover(position)
        if self._erase_last is None:
            return
        previous=self._erase_last
        self._erase_at(position,previous)
        self._erase_last=QPoint(position)

    def end_erase(self, position):
        if self._erase_last is None:
            return
        self.move_erase(position)
        if self.read_context()!=self.context:
            self.clear()
            self.say("Picking context changed; eraser stroke discarded.")
            return
        updates=tuple((key,None) for key in self._erase_keys)
        if updates:
            try:
                self._commit(updates,"Erase picks",repeat=True)
                self.eraser_hover(position)
            except (ValueError,TypeError,RuntimeError,MemoryError) as exc:
                self.say("Eraser stroke failed: " + str(exc))
        else:
            self._restore_erase_preview()
            self._erase_last=None

    def _remember(self, op):
        stack = self.anchor_history[op]
        stack.append(tuple(self.anchors))
        del stack[:-100]

    def anchor_step(self, op):
        if self.mode not in ("manual", "smart") or not any(self.anchor_history.values()):
            return False
        if self.read_context() != self.context:
            self.clear()
            return True
        if self.anchor_history[op]:
            self._remember("redo" if op == "undo" else "undo")
            self.anchors = list(self.anchor_history[op].pop())
            self._redraw_anchors()
        return True

    def _band(self):
        from PySide6.QtGui import QPainterPath
        from echodzpro.picking.unified import axis
        x,y=self._xy(self.pending)
        factor=display_factor(self.plot.profile,self.plot.display_geometry)
        time=axis(self.plot.profile)
        radius = 5.
        if str(self.plot.profile.modality) in ("GPR", "Airborne radar"):
            radius = self.radar_config.radius_ns(self.plot.profile)
            positions, samples = zip(*self.anchors)
            columns = np.arange(positions[0], positions[-1] + 1)
            if self.plot.profile.modality is Modality.GPR and self.radar_config.polarity == "Auto":
                from echodzpro.picking.radar_reflector import guide
                y = guide(positions, time[list(samples)], columns) / factor
            else:
                y = np.interp(columns, positions, time[list(samples)]) / factor
        top=np.maximum(min(time),np.asarray(y)*factor-radius)/factor
        bottom=np.minimum(max(time),np.asarray(y)*factor+radius)/factor
        paths=[QPainterPath(),QPainterPath()]
        for j in range(1,len(x)):
            picks=[self.pending[k][1] for k in (j-1,j)]
            if None in picks or not np.isfinite(x[j-1:j+1]).all():continue
            if (self.plot.profile.modality in (Modality.GPR, Modality.AIRBORNE) and
                    self.pending[j][0].record - self.pending[j-1][0].record != 1):
                continue
            weak=any(v.provenance==Provenance.INTERPOLATED for v in picks)
            path=paths[int(weak)]
            path.moveTo(x[j-1],top[j-1])
            path.lineTo(x[j],top[j])
            path.lineTo(x[j],bottom[j])
            path.lineTo(x[j-1],bottom[j-1])
            path.closeSubpath()
        for band,path in zip(self.bands,paths):
            band.setPath(path)
            band.show()

    def reposition(self):
        self.refresh(self.plot._catalog)
        if not self.anchors:
            return
        points = tuple(native_pick(self.plot.profile, *anchor) for anchor in self.anchors)
        self.markers.setData(*self._xy(points))
        if self.pending is not None:
            self._show_preview()
            if self.mode == "smart" and self.plot.profile.modality in (Modality.SEISMICS, Modality.GPR, Modality.AIRBORNE):
                self._band()

    def _redraw_anchors(self):
        if self.busy:
            self._smart_worker.token.cancel()
        for band in self.bands:band.hide()
        if self.history_changed:
            self.history_changed()
        p = self.plot.profile
        if not self.anchors:
            self.pending = None
            self.preview.hide()
            self.markers.hide()
            self.say("No anchors. Click to start or redo to restore.")
            return
        try:
            self.pending=None;self.preview.hide()
            points=tuple(native_pick(p,*a) for a in self.anchors)
            self.markers.setData(*self._xy(points));self.markers.show()
            if self.mode=="manual":
                self.pending=manual_segment(p,self.anchors,bottom=self.context[1]==1,
                                            interpolation=self.manual_interpolation)
            elif str(p.modality) in ("GPR", "Airborne radar"):
                self.say(f"Enter previews the +/-{self.radar_config.radius_ns(p):g} ns band. Enter again accepts.")
                return
            elif str(p.modality)=="Seismics":
                self.say("Enter previews the +/-5 ms band. Enter again accepts. Esc cancels.")
                return
            else:
                self.say("Select at least two anchors; Enter calculates the preview. Enter again accepts.")
                return
            if self.pending is not None:
                self._show_preview();self.preview.show()
                n=sum(v is not None for _,v in self.pending)
                self.say(f"{len(self.anchors)} anchors | {n}/{len(self.pending)} supported picks. Enter applies; Esc discards.")
        except (ValueError, TypeError, IndexError, RuntimeError) as exc:
            self.say(str(exc))

    def _commit(self,updates,label,repeat=False):
        mode=self.mode; expected=self.context
        # Clear before publishing, because refresh invalidates stale context.
        self.clear()
        self.commit(updates,label,expected)
        if repeat:self.start(mode)

    def accept(self):
        if self.mode=="smart" and self.pending is None:
            if len(self.anchors)<2:
                self.say("Select at least two anchors.")
                return True
            if not self.busy:
                radar_config = self._radar_configs.get(self.plot.profile.modality)
                self._smart_worker = SmartPreviewWorker(self.plot, self.anchors, self.context,
                                                        self.seismic_config, radar_config, self.config)
                self._smart_worker.finished.connect(self._smart_finished)
                self._smart_worker.start()
                self._update_busy()
                self.say("Calculating Smart Picking preview. Esc cancels.")
            return True
        if self.mode not in ("manual","smart") or self.pending is None:return False
        # Unsupported proposals never erase earlier manual interpretation.
        label="Smart picking segment" if self.mode=="smart" else "Manual picking segment"
        try:self._commit(tuple((k,v) for k,v in self.pending if v is not None),label,repeat=self.mode=="manual")
        except (ValueError,TypeError,RuntimeError) as e:self.say(str(e))
        return True

    def _update_busy(self):
        if self.busy_changed:
            self.busy_changed(self.busy)
        if self.history_changed:
            self.history_changed()

    @Slot()
    def _smart_finished(self):
        worker = self._smart_worker
        if worker is None or self.sender() is not worker:
            return
        self._smart_worker = None
        worker.deleteLater()
        self._update_busy()
        try:
            worker.token.check()
        except Cancelled:
            return
        if (self.mode != "smart" or self.read_context() != worker.context or
                tuple(self.anchors) != worker.anchors or self.plot.profile is not worker.profile or
                self.plot.processing != worker.processing):
            return
        if worker.result is None:
            message=worker.error or "Smart Picking did not produce a preview."
            self.say(message)
            if self.smart_failed is not None:self.smart_failed(message)
            return
        self.pending = worker.result
        if worker.profile.modality not in (Modality.TRADITIONAL, Modality.CLEARVU):
            self._band()
        self._show_preview()
        self.preview.show()
        self.say("+/-5 ms preview. Orange indicates inferred intervals. Enter accepts. Esc cancels."
                 if str(worker.profile.modality) == "Seismics" else "Smart Picking preview. Enter accepts. Esc cancels.")

    def stop(self):
        self.clear()
        if self.busy:
            worker = self._smart_worker
            worker.wait()
            self._smart_worker = None
            worker.deleteLater()
            self._update_busy()
