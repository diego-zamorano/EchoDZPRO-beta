"""Worker-backed active-channel export; explicit CRS and depth selection."""
from PySide6.QtCore import QThread,Signal,Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QProgressBar,QPushButton,QFileDialog,QInputDialog,QMessageBox,QFormLayout,QComboBox,QDoubleSpinBox,QCheckBox,QDialogButtonBox
from echodzpro.exports import export_profile_png,export_pair_png,export_track,project_sidevu,export_plan,combine_sidevu_plans,automatic_plan_crs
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
    c=p.coordinates
    if c.x_unit==c.y_unit=='deg':
        kind='geographic'
    elif c.x_unit==c.y_unit=='m':
        kind='projected'
    else:raise ValueError('No supported named coordinate reference for these coordinate units.')
    from .coordinate_settings import choose_named_crs
    source,ok=choose_named_crs(window,'Source coordinates','Select the coordinate system for this export:',kind=kind,allow_unassigned=False)
    if not ok or not source:raise Cancelled('No source coordinate system selected.')
    return source


def variable_segy_notice(original):
    reference = ("The coordinate reference selected in Settings is not embedded; "
                 "the original coordinate headers are preserved.")
    if original:
        return "The original recording will be copied exactly. " + reference
    return ("The layer is written as IEEE Float32 with original trace delays. "
            "Missing samples within a trace cannot be exported. " + reference)

def _side_export_options(window,p,pair):
    """One form for SideVu output and optional plan parameters."""
    dialog=QDialog(window);dialog.setWindowTitle('Export SideVu')
    form=QFormLayout(dialog)
    product=QComboBox();product.addItems(['Acoustic display PNG — original','Acoustic display PNG — processed','SideVu plan KMZ','SideVu plan PNG','SideVu plan GeoTIFF',
        'GPS Shapefile bundle (ZIP)','GPS KMZ','Interpretation CSV','Interpretation MAT (table)','Interpretation Shapefile (ZIP)','Interpretation KMZ'])
    product.setObjectName('sideExportProduct');form.addRow('Product',product)
    sides=QComboBox();sides.setObjectName('sideExportSides')
    if pair is not None:
        sides.addItem('Both sides — Port and Starboard','both')
        sides.addItem('Port only','port');sides.addItem('Starboard only','starboard')
    else:sides.addItem('Current channel','current')
    form.addRow('SideVu sides',sides)
    resolution=QDoubleSpinBox();resolution.setRange(.01,100);resolution.setDecimals(2);resolution.setValue(.25);resolution.setSuffix(' m')
    form.addRow('Plan pixel size',resolution)
    candidates=[a for a in window.session.entries if a.catalog is not None and a.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU) and a.profile.source.sha256==p.source.sha256]
    bottom=QComboBox();bottom.setObjectName('sideExportBottom');bottom.addItem('Recorded RSD depth',None)
    for a in candidates:
        for h in a.catalog.horizons:
            current='Current — ' if h.id==a.catalog.active_id else ''
            bottom.addItem(f'{current}P{h.id} {h.name}: {window.session.compact_label(a)} [{a.profile.source.stream}]',(a,h.id))
    if candidates:bottom.addItem('Choose picking file (.epick)...','file')
    bottom.addItem('Bathymetry GeoTIFF (depth below transducer)','grid');form.addRow('Plan depth source',bottom)
    tolerance=QDoubleSpinBox();tolerance.setObjectName('sidePickingTolerance');tolerance.setRange(0,1000);tolerance.setDecimals(1);tolerance.setValue(40);tolerance.setSuffix(' ms')
    form.addRow('Picking time tolerance',tolerance)
    plan_processing=QCheckBox('Apply visible processing to plan');plan_processing.setObjectName('sidePlanProcessing');form.addRow(plan_processing)
    note=QLabel('Both sides can be exported together. Pickings must belong to a downward channel of this recording. Nearest unambiguous times within the tolerance are matched; missing picks and unmatched pings remain empty. Plans use original amplitudes unless visible processing is selected.')
    note.setWordWrap(True);form.addRow(note)
    provisional=any(q.amplitude_unit.startswith('raw 3-byte') for q in (pair.profiles if pair is not None else (p,)))
    confirm=QCheckBox('I understand these SideVu amplitudes use an unvalidated 3-byte interpretation')
    confirm.setVisible(provisional);form.addRow(confirm)
    buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel);form.addRow(buttons)
    def refresh():
        plan=product.currentText().startswith('SideVu plan')
        plan_processing.setEnabled(plan)
        resolution.setEnabled(plan);bottom.setEnabled(plan)
        tolerance.setEnabled(plan and bottom.currentData() not in (None,'grid'))
        uses_amplitude=product.currentText().startswith('Acoustic display PNG') or plan
        sides.setEnabled(uses_amplitude)
        confirm.setVisible(provisional and uses_amplitude)
        buttons.button(QDialogButtonBox.Ok).setEnabled(not provisional or not uses_amplitude or confirm.isChecked())
    product.currentIndexChanged.connect(refresh);bottom.currentIndexChanged.connect(refresh);confirm.toggled.connect(refresh);refresh()
    buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject)
    try:
        if not dialog.exec():return None
        return product.currentText(),resolution.value(),bottom.currentData(),sides.currentData(),tolerance.value(),plan_processing.isChecked()
    finally:dialog.deleteLater()

def export_active(window):
    e=window.session.active
    if e is None:return
    pair=window.plot.pair
    if pair is None and e.profile.modality is Modality.SIDEVU:
        # Individual-channel display can still export a safely identified pair.
        from .sidevu import side_of
        from .paired import PairView
        candidates=[a for a in window.session.entries if a.profile.source.sha256==e.profile.source.sha256]
        ports=[a for a in candidates if side_of(a.profile)=='Port']
        stars=[a for a in candidates if side_of(a.profile)=='Starboard']
        if len(ports)==len(stars)==1:
            a,b=ports[0],stars[0]
            info=window.session._metadata
            def frequency(entry):
                meta=info.get(entry.profile.source)
                return None if meta is None else (meta.frequency_khz,meta.frequency_band_khz)
            if frequency(a) is None or frequency(b) is None or frequency(a)==frequency(b):
                try:pair=PairView.create(a.profile,b.profile)
                except ValueError:pass
    p=e.profile
    seismic=p.modality==Modality.SEISMICS
    products={"Interpretation CSV":".csv","Interpretation MAT (table)":".mat",
              "Interpretation Shapefile (ZIP)":".zip","Interpretation KMZ":".kmz"}
    kinds=["Seismic PNG (native grid)","Original SEG-Y"] if seismic else ["Acoustic display PNG"]
    sonar=p.modality in (Modality.TRADITIONAL,Modality.CLEARVU,Modality.SIDEVU)
    if sonar:
        kinds=['Acoustic display PNG — original','Acoustic display PNG — processed']
    if seismic and any(layer.visible for layer in e.processing.layers):
        kinds.append("Filtered SEG-Y")
    kinds+=["GPS Shapefile bundle (ZIP)","GPS KMZ",*products]
    if p.modality==Modality.SIDEVU:kinds+=['SideVu plan PNG','SideVu plan GeoTIFF','SideVu plan KMZ']
    radar_label = RADAR_LABELS.get(p.modality)
    native_products = ({f"{radar_label} PNG (native grid)": ".png",
                        f"{radar_label} arrays (NPZ)": ".npz"} if radar_label else {})
    if native_products:
        kinds = [*native_products, *kinds[1:]]
    side_options=_side_export_options(window,p,pair) if p.modality is Modality.SIDEVU else None
    if p.modality is Modality.SIDEVU:
        if side_options is None:return
        kind,side_resolution,side_bottom,side_selection,side_tolerance,side_processing=side_options
        if pair is not None and side_selection in ('port','starboard'):
            selected=pair.port if side_selection=='port' else pair.starboard
            e=next(a for a in window.session.entries if a.profile is selected)
            p=e.profile;pair=None
    else:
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
        target=None;catalog=None;horizon_id=1;resolution=.25;depth_grid=None
        marks=window.plot.annotation_tool.marks()
        reverse=window.plot.seismic_display.reverse_polarity
        if (kind.startswith("GPS") or kind.startswith("SideVu plan") or
                kind in ("Interpretation Shapefile (ZIP)","Interpretation KMZ")):
            source=_crs(window,p)
        if kind.startswith('SideVu plan'):
            target=automatic_plan_crs(p,source)
            resolution=side_resolution
            if side_bottom=='grid':
                depth_grid,_=QFileDialog.getOpenFileName(window,"Depth in metres, DEPTH_REFERENCE=TRANSDUCER","","GeoTIFF (*.tif *.tiff)")
                if not depth_grid:return
            elif side_bottom=='file':
                from echodzpro.picking.files import load_picking
                pick_path,_=QFileDialog.getOpenFileName(window,'Choose picking file','','EchoDZPRO picking (*.epick)')
                if not pick_path:return
                candidates=[a for a in window.session.entries if a.catalog is not None and a.profile.modality in (Modality.TRADITIONAL,Modality.CLEARVU) and a.profile.source.sha256==p.source.sha256]
                matches=[]
                for candidate in candidates:
                    try:matches.append(load_picking(candidate.profile,pick_path))
                    except ValueError:continue
                if len(matches)!=1:raise ValueError('Picking file does not uniquely match a Traditional or ClearVu channel of this RSD.')
                catalog=matches[0]
                horizon_id=catalog.active_id
                populated=[h for h in catalog.horizons if h.picks]
                if len(populated)==1:horizon_id=populated[0].id
                elif len(populated)>1:
                    labels=[f'P{h.id} {h.name}' for h in populated]
                    initial=next((i for i,h in enumerate(populated) if h.id==horizon_id),0)
                    choice,ok=QInputDialog.getItem(window,'Choose picking','Horizon for SideVu projection:',labels,initial,False)
                    if not ok:return
                    horizon_id=populated[labels.index(choice)].id
            elif side_bottom is not None:
                entry,horizon_id=side_bottom;catalog=entry.catalog
        copying_original=(kind=="Original SEG-Y" and p.segy_delays_ms is not None)
        variable_processed=(kind=="Filtered SEG-Y" and p.segy_delays_ms is not None)
        revision=1
        if kind.endswith('SEG-Y') and not (copying_original or variable_processed):
            from echodzpro.segy_export import seismic_export_revision
            revision=seismic_export_revision(p)
        if kind.endswith("SEG-Y") and not (copying_original or variable_processed) and p.coordinates is not None and not source:
            source=_crs(window,p)
        segy_message=(variable_segy_notice(copying_original)
                      if copying_original or variable_processed else
                      "Export IEEE Float32? Missing values are written as zero with a validity mask in "
                      "extended text. External readers ignoring the mask will see zeros.")
        if revision==2:segy_message+=' This sampling requires SEG-Y Rev 2.1; external compatibility varies.'
        if kind.endswith("SEG-Y") and QMessageBox.question(window,"SEG-Y Rev 2.1" if revision==2 else "SEG-Y Rev 1",
                segy_message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
        ext={**products,**native_products,"Seismic PNG (native grid)":".png","Original SEG-Y":".sgy","Filtered SEG-Y":".sgy",'Acoustic display PNG':'.png','Acoustic display PNG — original':'.png','Acoustic display PNG — processed':'.png','GPS Shapefile bundle (ZIP)':'.zip','GPS KMZ':'.kmz','SideVu plan PNG':'.png','SideVu plan GeoTIFF':'.tif','SideVu plan KMZ':'.kmz'}[kind]
        product_suffix=(('_plan_filtered' if side_processing else '_plan_original') if kind.startswith('SideVu plan') else '_gps' if kind.startswith('GPS')
                        else '_interpretation' if kind in products else '_filtered' if kind in ('Filtered SEG-Y','Acoustic display PNG — processed')
                        else '_original' if kind in ('Original SEG-Y','Acoustic display PNG — original','Acoustic display PNG') else '_profile')
        suggested=e.path.with_name(e.path.stem+'_'+p.source.stream.replace(':','_')+product_suffix+ext)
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
                if kind=="Original SEG-Y" and p.segy_delays_ms is not None:
                    from echodzpro.layer_export import export_original_variable_segy
                    return export_original_variable_segy(e,path,token=token,progress=progress)
                if kind=="Filtered SEG-Y" and p.segy_delays_ms is not None:
                    from echodzpro.layer_export import export_processed_variable_segy
                    layer_id=next(layer.id for layer in reversed(e.processing.layers) if layer.visible)
                    return export_processed_variable_segy(e,layer_id,path,token=token,progress=progress)
                from echodzpro.segy_export import export_segy,seismic_export_revision
                return export_segy(p,path,stack=e.processing if kind=="Filtered SEG-Y" else None,
                                   source_crs=source,token=token,progress=progress,revision=seismic_export_revision(p))
            if kind=="Seismic PNG (native grid)":
                from echodzpro.products import section_png
                return section_png(p,path,palette=pal,levels=levels,inverse=inverse,reverse=reverse,
                                   stack=e.processing if any(l.visible for l in e.processing.layers) else None,
                                   token=token,progress=progress)
            if kind.startswith('Acoustic display PNG'):
                processed=kind.endswith('— processed')
                if pair is not None:
                    stacks=tuple(next((entry.processing for entry in window.session.entries if entry.profile.source==profile.source),None) for profile in pair.profiles) if processed else (None,None)
                    return export_pair_png(pair,path,palette_name=pal,display_levels=levels,inverse=inverse,token=token,processing=stacks)
                return export_profile_png(p,path,palette_name=pal,display_levels=levels,inverse=inverse,token=token,processing=e.processing if processed else None)
            if kind.startswith('GPS'):return export_track(p,path,source_crs=source,source_crs_origin=origin,token=token)
            profiles=pair.profiles if pair is not None else (p,)
            plans=[project_sidevu(q,target_crs=target,source_crs=source,source_crs_origin=origin,resolution=resolution,catalog=catalog,horizon_id=horizon_id,picking_tolerance_ms=side_tolerance,token=token,progress=progress,depth_grid=depth_grid,processing=next((entry.processing for entry in window.session.entries if entry.profile.source==q.source),None) if side_processing else None) for q in profiles]
            plan=combine_sidevu_plans(plans) if len(plans)==2 else plans[0]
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
