import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

from test_qt_main import window


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real Todos los Santos data not configured')
def test_remove_real_masked_trace_from_dialog_and_undo(window,monkeypatch,tmp_path):
    from PySide6.QtWidgets import QMessageBox,QDialog
    from echodzpro.readers.io import CancellationToken
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.qt_similar_traces import SimilarTracesDialog

    path=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])/'bp_trz_2024-01-19_10-37-00.txt'
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    old=digest();project=import_recording(path,cache_directory=tmp_path).project
    window.track_plot.set_provider('none');window.attach_project(project)
    original=project.entries[0].profile
    assert original.shape[1]==331 and not original.valid_mask[:,239].any()
    def choose(dialog):
        dialog.examples=[239];dialog.auto_match.setChecked(False)
        dialog.selection=dialog.compute((239,),None,CancellationToken(),lambda *args:None)
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(SimilarTracesDialog,'exec',choose)
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,msg:warnings.append(msg))
    window.processing_panel.remove_similar_traces()
    assert not warnings
    after=project.entries[0].profile
    assert after.shape[1]==330 and 240 not in after.record_ids
    np.testing.assert_array_equal(after.record_ids,np.delete(original.record_ids,239))
    np.testing.assert_array_equal(after.coordinates.x,np.delete(original.coordinates.x,239))
    assert window.history.undo() and project.entries[0].profile is original
    assert window.history.redo() and project.entries[0].profile is after
    assert digest()==old


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real Todos los Santos data not configured')
def test_real_filtered_auto_removal_records_selection_and_restores_layers(window,monkeypatch,tmp_path,qtbot):
    from PySide6.QtWidgets import QMessageBox,QDialog
    from PySide6.QtCore import QPointF,Qt
    from PySide6.QtTest import QTest
    from echodzpro.processing import Operation
    from echodzpro.readers.io import CancellationToken
    from echodzpro.readers.rsd_project import import_recording,reopen_rsd
    from echodzpro.projects import save_project
    from echodzpro.ui.qt_similar_traces import SimilarTracesDialog

    path=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])/'bp_trz_2024-01-19_10-37-00.txt'
    project=import_recording(path,cache_directory=tmp_path).project
    project.processing_history().apply(lambda s:s.add(Operation.FFT_BP,(100.,700.,10.)))
    stack=project.processing_history().current;original=project.entries[0].profile
    expected=stack.evaluate(original.amplitudes[:,:3],original.valid_mask[:,:3],
                            fs=8000.,records=original.record_ids[:3],profile=original)
    window.track_plot.set_provider('none');window.attach_project(project)
    def choose(dialog):
        dialog.show();qtbot.waitUntil(dialog.isVisible)
        for x in (6.,21.):
            point=dialog.plot.mapFromScene(dialog.plot.getViewBox().mapViewToScene(QPointF(x,100.)))
            QTest.mouseClick(dialog.plot.viewport(),Qt.MouseButton.LeftButton,pos=point)
        assert dialog.examples==[5,20]
        qtbot.waitUntil(lambda: dialog.selection is not None and dialog._worker is None,timeout=60000)
        assert dialog.selection.records==(6,21)
        assert dialog.apply_button.isEnabled() and not dialog.overlay.path().isEmpty()
        dialog.apply_button.click()
        return dialog.result()
    monkeypatch.setattr(SimilarTracesDialog,'exec',choose)
    warnings=[];monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,msg:warnings.append(msg))
    window.processing_panel.remove_similar_traces()
    assert not warnings
    after=project.entries[0].profile
    assert after.shape[1]==329 and not {6,21}.intersection(after.record_ids)
    np.testing.assert_allclose(after.amplitudes[:,:3],expected,atol=0,rtol=0,equal_nan=True)
    stage=project._cuts[project.active_id]['stages'][-1]
    assert stage['selection']=={'method':'Waveform Similarity','threshold':.8,'examples':[6,21],
                                'automatic':True,'basis':'visible_processing'}
    saved=save_project(project,tmp_path/'selection.echo')
    reopened=reopen_rsd(saved,mixed=True,cache_directory=tmp_path).project
    np.testing.assert_array_equal(reopened.entries[0].profile.record_ids,after.record_ids)
    assert window.history.undo() and project.entries[0].profile is original
    assert project.processing_history().current is stack
