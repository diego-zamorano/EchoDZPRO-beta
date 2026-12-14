"""Worker-backed active-channel export; explicit CRS and depth selection."""
from PySide6.QtCore import QThread,Signal,Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QProgressBar,QPushButton,QFileDialog,QInputDialog,QMessageBox
from echodzpro.exports import export_profile_png,export_track,project_sidevu,export_plan
from echodzpro.readers.io import CancellationToken,Cancelled
from echodzpro.domain import Modality
from echodzpro.radar_products import RADAR_LABELS, export_radar

class ExportWorker(QThread):
    progress=Signal(int)
    def __init__(self,job,parent):
        super().__init__(parent);self.job=job;self.token=CancellationToken();self.result=None;self.error=None
    def run(self):
        try:self.result=self.job(self.token,lambda d,t:self.progress.emit(int(100*d/max(1,t))))
        except Exception as exc:self.error=exc

class ExportDialog(QDialog):
    def __init__(self,job,parent):
        super().__init__(parent);self.setWindowTitle('Export profile');self.setWindowModality(Qt.WindowModality.ApplicationModal)
        layout=QVBoxLayout(self);self.label=QLabel('Preparing export...');self.bar=QProgressBar();self.cancel=QPushButton('Cancel')
        for w in (self.label,self.bar,self.cancel):layout.addWidget(w)
        self.worker=ExportWorker(job,self);self.worker.progress.connect(self.bar.setValue);self.worker.finished.connect(self.accept);self.cancel.clicked.connect(self.reject)
    def reject(self):
        self.worker.token.cancel();self.cancel.setEnabled(False);self.label.setText('Cancelling...')
    def execute(self):
        self.worker.start();self.exec();self.worker.wait()
        if self.worker.error is not None:raise self.worker.error
        return self.worker.result

def _export_source_reference(window, p):
    c = p.coordinates
    if c is None:
        return None
    if p.modality is Modality.AIRBORNE:
        from .coordinate_settings import key
        if c.crs or not window.track_plot.map_settings.contains(key(p)):
            return c.crs
    return window.track_plot.source_reference(p)


def _crs(window,p):
    if p.coordinates is None:raise ValueError('No coordinates.')
    s=_export_source_reference(window,p)
    if s:return s
    s,ok=QInputDialog.getText(window,'Source CRS','No source CRS assigned. Enter a verified horizontal CRS for this export only:')
    if not ok or not s.strip():raise Cancelled('No source CRS supplied.')
    return s.strip()

def export_active(window):
    e=window.session.active
    if e is None:return
    pair=window.plot.pair
    if window.plot.pair is not None:
        pair=window.plot.pair
        candidates=[next(a for a in window.session.entries if a.profile is p) for p in pair.profiles]
        labels=["Port (native channel)","Starboard (native channel)"]
        side,ok=QInputDialog.getItem(window,"Export SideVu","Select native side to export:",labels,0,False)
        if not ok:return
        e=candidates[labels.index(side)]
    p=e.profile
    seismic=p.modality==Modality.SEISMICS
    products={"Interpretation CSV":".csv","Interpretation MAT (table)":".mat",
              "Interpretation Shapefile (ZIP)":".zip","Interpretation KMZ":".kmz"}
    kinds=["Seismic PNG (native grid)","Original SEG-Y"] if seismic else ["Acoustic display PNG"]
    if seismic and any(layer.visible for layer in e.processing.layers):
        kinds.append("Filtered SEG-Y")
    kinds+=["GPS Shapefile bundle (ZIP)","GPS KMZ",*products]
    if p.modality==Modality.SIDEVU:kinds+=['SideVu plan PNG','SideVu plan GeoTIFF','SideVu plan KMZ']
    radar_label = RADAR_LABELS.get(p.modality)
    native_products = ({f"{radar_label} PNG (native grid)": ".png",
                        f"{radar_label} arrays (NPZ)": ".npz"} if radar_label else {})
    if native_products:
        kinds = [*native_products, *kinds[1:]]
    title = f"Export {radar_label}" if radar_label else "Export seismic" if seismic else "Export RSD"
    kind,ok=QInputDialog.getItem(window,title,'Product:',kinds,0,False)
    if not ok:return
    try:
        pal=window.plot._palette;levels=window.plot._levels;inverse=window.plot._palette_inverse
        from echodzpro.rsd_crs import is_rsd
        source=_export_source_reference(window,p)
        origin=("project RSD "+window.session.project.rsd_crs_origin
                if source and is_rsd(p) and p.coordinates.crs is None else None)
        if source and p.modality is Modality.AIRBORNE and not p.coordinates.crs:
            origin="explicit profile settings"
        elif source and p.coordinates and not p.coordinates.crs and not is_rsd(p):
            origin="profile settings or WGS 84 default"
        target=None;catalog=None;resolution=.25;depth_grid=None
        marks=window.plot.annotation_tool.marks()
        reverse=window.plot.seismic_display.reverse_polarity
        if (kind.startswith("GPS") or kind.startswith("SideVu plan") or
                kind in ("Interpretation Shapefile (ZIP)","Interpretation KMZ")):
            source=_crs(window,p)
        if kind.startswith('SideVu plan'):
            if p.amplitude_unit.startswith('raw 3-byte') and QMessageBox.question(window,'Provisional amplitudes','SideVu uses the unvalidated legacy 16-bit interpretation of 3-byte payloads. Export provisional display counts?')!=QMessageBox.StandardButton.Yes:return
            target,ok=QInputDialog.getText(window,'Plan projection','Projected metre CRS (e.g. local UTM EPSG code):')
            if not ok or not target.strip():return
            resolution,ok=QInputDialog.getDouble(window,'Pixel size','Ground pixel size (m):',.25,.01,100,2)
            if not ok:return
            candidates=[a for a in window.session.entries if a.catalog is not None and a.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU) and a.profile.source.sha256==p.source.sha256]
            names=['Recorded RSD depth']+[f'P1: {window.session.compact_label(a)} [{a.profile.source.stream}]' for a in candidates]
            names.append("Bathymetry GeoTIFF (depth below transducer)")
            mode,ok=QInputDialog.getItem(window,'Bottom correction','Depth source (P1 requires exact time matches):',names,0,False)
            if not ok:return
            if mode==names[-1]:
                depth_grid,_=QFileDialog.getOpenFileName(window,"Depth in metres, DEPTH_REFERENCE=TRANSDUCER","","GeoTIFF (*.tif *.tiff)")
                if not depth_grid:return
            elif mode!=names[0]:catalog=candidates[names.index(mode)-1].catalog
        if kind.endswith("SEG-Y") and p.coordinates is not None and not source:
            source=_crs(window,p)
        if kind.endswith("SEG-Y") and QMessageBox.question(window,"SEG-Y Rev 1",
                "Export IEEE Float32? Missing values are written as zero with a validity mask in "
                "extended text. External readers ignoring the mask will see zeros.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
        ext={**products,**native_products,"Seismic PNG (native grid)":".png","Original SEG-Y":".sgy","Filtered SEG-Y":".sgy",'Acoustic display PNG':'.png','GPS Shapefile bundle (ZIP)':'.zip','GPS KMZ':'.kmz','SideVu plan PNG':'.png','SideVu plan GeoTIFF':'.tif','SideVu plan KMZ':'.kmz'}[kind]
        suggested=e.path.with_name(e.path.stem+'_'+p.source.stream.replace(':','_')+('_plan' if kind.startswith('SideVu plan') else '_gps' if kind.startswith('GPS') else '_interpretation' if kind in products else '_filtered' if kind=='Filtered SEG-Y' else '_original' if kind=='Original SEG-Y' else '')+ext)
        path,ok=QFileDialog.getSaveFileName(window,'Export to new file',str(suggested),f'{ext[1:].upper()} (*{ext})')
        if not path:return
        from pathlib import Path
        if not Path(path).suffix:path+=ext
        if Path(path).suffix.lower()!=ext:raise ValueError('Output filename extension does not match product.')
        def job(token,progress):
            if kind in native_products:
                return export_radar(p,path,stack=e.processing,palette=pal,levels=levels,inverse=inverse,
                                    token=token,progress=progress)
            if kind in products:
                from echodzpro.products import export_interpretation
                return export_interpretation(p,path,catalog=e.catalog,marks=marks,pair=pair,
                                             source_crs=source,crs_origin=origin,token=token)
            if kind.endswith("SEG-Y"):
                from echodzpro.segy_export import export_segy
                return export_segy(p,path,stack=e.processing if kind=="Filtered SEG-Y" else None,
                                   source_crs=source,token=token,progress=progress)
            if kind=="Seismic PNG (native grid)":
                from echodzpro.products import section_png
                return section_png(p,path,palette=pal,levels=levels,inverse=inverse,reverse=reverse,
                                   stack=e.processing if any(l.visible for l in e.processing.layers) else None,
                                   token=token,progress=progress)
            if kind=='Acoustic display PNG':return export_profile_png(p,path,palette_name=pal,display_levels=levels,inverse=inverse,token=token)
            if kind.startswith('GPS'):return export_track(p,path,source_crs=source,source_crs_origin=origin,token=token)
            plan=project_sidevu(p,target_crs=target.strip(),source_crs=source,source_crs_origin=origin,resolution=resolution,catalog=catalog,token=token,progress=progress,depth_grid=depth_grid)
            return export_plan(plan,path,palette_name=pal,inverse=inverse,token=token)
        dialog=ExportDialog(job,window)
        try:result=dialog.execute()
        finally:dialog.deleteLater()
        window.statusBar().showMessage(f'Export saved: {result}')
    except Cancelled:window.statusBar().showMessage('Export cancelled.')
    except Exception as exc:QMessageBox.warning(window,'Export failed',str(exc))


def export_picking(window):
    from .qt_filter_form import parameters
    from echodzpro.products import export_interpretation
    from pathlib import Path
    entry=window.session.active
    horizon=window.session.selected_horizon
    if entry is None or horizon is None:return
    p=entry.profile
    try:
        if p.coordinates is None:
            raise ValueError("Picking export requires horizontal coordinates.")
        if not horizon.picks:
            raise ValueError("Select a horizon with picks.")
        formats={"XYZ text (*.txt)":".txt","Google Earth (*.kmz)":".kmz",
                 "Shapefile bundle (*.zip)":".zip"}
        vertical={"ns":"instrument two-way time (ns)","ms":"two-way time (ms)","m":"acoustic depth (m)"}[entry.catalog.unit]
        result=parameters(window,f"Export Picking | P{horizon.id} {horizon.name}",[
            ("Format",formats,".txt"),("Points to keep (%)",100.,.1,100.)],
            f"Z represents {vertical}. 100% keeps every located pick. "
            "Lower values evenly sample the located picks in trace order (minimum 0.1%).")
        if result is None:return
        suffix,percent=result
        source=_crs(window,p)
        target=entry.path.with_name(f"{entry.path.stem}_P{horizon.id}{suffix}")
        path,_=QFileDialog.getSaveFileName(window,"Export Picking",str(target),
                                            next(k for k,v in formats.items() if v==suffix))
        if not path:return
        if not Path(path).suffix:path+=suffix
        if Path(path).suffix.lower()!=suffix:raise ValueError("Check output extension.")
        def job(token,progress):
            return export_interpretation(p,path,catalog=entry.catalog,horizon_id=horizon.id,
                                         percent=percent,source_crs=source,token=token)
        dialog=ExportDialog(job,window)
        try:dialog.execute()
        finally:dialog.deleteLater()
        window.statusBar().showMessage(f"Picking exported to {path}")
    except Cancelled:window.statusBar().showMessage("Picking export cancelled.")
    except Exception as exc:QMessageBox.warning(window,"Export Picking",str(exc))
