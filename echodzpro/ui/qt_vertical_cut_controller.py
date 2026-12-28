"""Create a persisted vertical crop without modifying the acquisition."""
import os
import tempfile
from pathlib import Path
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox
from echodzpro.domain import Modality
from echodzpro.readers.io import Cancelled
from echodzpro.readers.rsd_project import retained
from .qt_export import ExportDialog, _export_source_reference
from .qt_overwrite import confirm_outputs
from .qt_vertical_cut import VerticalCutDialog


def run_vertical_cut(window):
    project=window.session.project; entry=window.session.active
    if project is None or entry is None or window.session.demo:return
    profile=entry.profile
    if profile.modality not in (Modality.SEISMICS,Modality.GPR,Modality.AIRBORNE):return
    history=project.processing_history(entry.id); stack=history.current
    try:
        dialog=VerticalCutDialog(window,profile)
        try:
            if dialog.exec()!=QDialog.DialogCode.Accepted:return
            settings=dialog.settings
        finally:dialog.deleteLater()
        if (window.session.project is not project or window.session.active is None or
                window.session.active.id!=entry.id or history.current is not stack):
            raise ValueError('The profile or its processing changed. Reopen the tool.')
        # SEG-Y seismic uses integer milliseconds for the delay field. Refuse
        # unrepresentable sample starts instead of moving the acquisition time.
        if profile.modality is Modality.SEISMICS:
            units={'s':1000.,'ms':1.,'us':.001,'ns':.000001}
            start_ms=settings['actual_start']*units[settings['unit']]
            if abs(start_ms-round(start_ms))>1e-7:
                raise ValueError('The first retained sample must be at an integer millisecond for seismic SEG-Y export. Choose a matching start time; it will not be rounded silently.')
        source_crs=_export_source_reference(window,profile)
        suggested=entry.path.with_name(entry.path.stem+'_vertical_cut.sgy')
        radar=profile.modality in (Modality.GPR,Modality.AIRBORNE)
        filename,_=QFileDialog.getSaveFileName(window,'Save vertically cut profile',str(suggested),
            'Radar SEG-Y (*.sgy)' if radar else 'SEG-Y (*.sgy *.segy)',
            options=QFileDialog.Option.DontConfirmOverwrite)
        if not filename:return
        dest=Path(filename).absolute()
        if not dest.suffix:dest=dest.with_suffix('.sgy')
        if dest.suffix.lower() not in ('.sgy','.segy'):raise ValueError('Choose a SEG-Y filename.')
        if radar and dest.suffix.lower()!='.sgy':raise ValueError('Choose the .sgy extension for radar output.')
        from echodzpro.projects.vertical_crop_export import provenance_path,picking_path
        targets=(dest,provenance_path(dest),picking_path(dest))
        state=confirm_outputs(window,targets,[e.path for e in project.entries])
        if state is None:return
        budget=max(0,int(os.environ.get('ECHODZPRO_MEMORY_MIB','1024'))*1024**2-retained(project))
        cache=os.environ.get('ECHODZPRO_CACHE_DIRECTORY') or tempfile.gettempdir()
        def job(token,progress):
            from echodzpro.vertical_crop import crop_profile
            from echodzpro.projects.equidistance_export import prepare_visible_data
            from echodzpro.projects.vertical_crop_export import publish_vertical_crop
            def phase(base,span):return lambda _label,done,total:progress(base+int(span*done/max(total,1)),100)
            data=prepare_visible_data(profile,stack,budget=budget,cache_directory=cache,token=token,progress=phase(0,30))
            result=crop_profile(profile,settings['start'],settings['end'],data=data,budget=budget,
                cache_directory=cache,token=token,progress=phase(30,35))
            return publish_vertical_crop(entry,result,dest,catalog=entry.catalog,stack=stack,source_crs=source_crs,
                token=token,progress=lambda done,total:progress(65+int(35*done/max(total,1)),100),
                budget=budget,cache_directory=cache,overwrite_state=state)
        operation=ExportDialog(job,window);operation.setWindowTitle('Cut vertical range')
        operation.label.setText('Cutting and verifying the derived profile...')
        try:result=operation.execute()
        finally:operation.deleteLater()
        if not result:return
        output,picking,sidecar,omitted=result
        window.statusBar().showMessage('Vertical cut saved: '+output.name,20000)
        msg=('The vertically cut profile was saved. Keep the .verticalcrop.json'
             + (' and .epick files' if picking else ' file')
             + ' alongside the SEG-Y. '
             + (f'{omitted} picking points outside the retained range were omitted. ' if omitted else '')
             + 'Import and display the new profile?')
        if QMessageBox.question(window,'Cut vertical range',msg,
                QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes)==QMessageBox.StandardButton.Yes:
            window._import_transaction([str(output)],'append',focus_imported=True)
    except Cancelled:
        window.statusBar().showMessage('Vertical cut cancelled; the original is unchanged.',10000)
    except (OSError,ValueError,TypeError,RuntimeError,MemoryError,ArithmeticError) as exc:
        QMessageBox.warning(window,'Cut vertical range',str(exc))
