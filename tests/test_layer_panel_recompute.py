from dataclasses import replace
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtWidgets import QDialog,QDialogButtonBox,QDoubleSpinBox

from echodzpro.domain import Axis,Profile,SourceIdentity
from echodzpro.horizon_layers import Frozen
from echodzpro.picking import Pick
from echodzpro.processing import Operation,Stack
from echodzpro.projects import Entry,Project
from test_qt_main import window


def profile_project(tmp_path):
    ns,nt=2048,8
    t=np.arange(ns)/8000.
    amp=np.column_stack([(np.sin(2*np.pi*(200+i)*t)+.3*np.sin(2*np.pi*500*t))*np.exp(-5*t)
                         for i in range(nt)]).astype('f4')
    profile=Profile(source=SourceIdentity('a'*64,'bubbles:txt'),modality='Seismics',
        amplitudes=amp,record_ids=list(range(1,nt+1)),amplitude_unit='counts',
        sample_axes=[Axis('two_way_time',t*1000,'ms')])
    entry=Entry.create('x',tmp_path/'profile.txt',profile)
    catalog=entry.catalog.edit(1,[(profile.key_at(i),Pick.for_profile(profile,10.)) for i in range(nt)]).add('Lower')
    catalog=catalog.edit(2,[(profile.key_at(i),Pick.for_profile(profile,200.)) for i in range(nt)])
    stack=(Stack().add(Operation.FFT_BP,(100.,700.,10.))
        .add(Operation.EXP,(6.,60.))
        .add(Operation.TOP,Frozen.capture(catalog,[1],5.,shape='exponential'))
        .add(Operation.BELOW,Frozen.capture(catalog,[2],10.)))
    return Project([replace(entry,catalog=catalog,processing=stack)]),profile


def test_layers_list_uses_available_group_height(window,qtbot,tmp_path):
    project,_=profile_project(tmp_path);window.track_plot.set_provider('none');window.attach_project(project)
    qtbot.wait(50)
    group=window.findChild(__import__('PySide6.QtWidgets',fromlist=['QGroupBox']).QGroupBox,'processingGroup')
    widget=window.processing_panel.widget
    assert widget.height()>group.height()*.6
    assert widget.maximumHeight()>group.height()
    assert widget.count()==5


def test_edit_intermediate_energy_reapplies_later_mutes(window,qtbot,tmp_path,monkeypatch):
    project,p=profile_project(tmp_path);window.track_plot.set_provider('none');window.attach_project(project)
    history=project.processing_history();panel=window.processing_panel
    old=history.current
    old_levels=window.plot._levels
    initial=old.evaluate(p.amplitudes,p.valid_mask,fs=8000.,records=p.record_ids,profile=p)
    panel.widget.setCurrentRow(2) # Bottom, Top, Energy, FFT, ORIGINAL.
    assert panel.selected().operation is Operation.EXP
    seen=[]
    def edit(dialog):
        values=dialog.findChildren(QDoubleSpinBox)
        assert len(values)==2
        values[0].setValue(30.);values[1].setValue(60.)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Apply).click()
        seen.append(history.current)
        values[0].setValue(18.)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Apply).click()
        seen.append(history.current)
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog,'exec',edit)
    panel.edit()
    assert [s.get(2).value for s in seen]==[(30.,60.),(18.,60.)]
    assert len(history.current.layers)==4
    actual=history.current.evaluate(p.amplitudes,p.valid_mask,fs=8000.,records=p.record_ids,profile=p)
    expected=(Stack().add(Operation.FFT_BP,(100.,700.,10.))
        .add(Operation.EXP,(18.,60.))
        .add(Operation.TOP,old.get(3).value).add(Operation.BELOW,old.get(4).value))
    np.testing.assert_allclose(actual,expected.evaluate(p.amplitudes,p.valid_mask,fs=8000.,records=p.record_ids,profile=p))
    assert not np.allclose(actual,initial)
    assert window.plot.processing==history.current
    qtbot.waitUntil(lambda:window.plot.frame is not None and not window.plot._viewport_pending,timeout=10000)
    assert window.plot._levels==old_levels and window.plot._auto_contrast_enabled
    frame=window.plot.frame
    np.testing.assert_allclose(frame.data,actual[np.ix_(frame.sample_indices,frame.trace_indices)])
    assert panel.command(lambda s:s.add(Operation.GAIN,.5),'Add gain')
    assert not window.plot._hold_processing_contrast
    assert window.plot._levels!=old_levels and window.plot._auto_contrast_enabled


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real Todos los Santos data not configured')
def test_real_bp_intermediate_energy_redraw_and_nodata(window,qtbot,tmp_path,monkeypatch):
    from echodzpro.readers.rsd_project import import_recording
    path=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])/'bp_trz_2024-01-19_10-37-00.txt'
    def digest():
        with path.open('rb') as source:return hashlib.file_digest(source,'sha256').hexdigest()
    original_hash=digest()
    project=import_recording(path,cache_directory=tmp_path).project
    entry=project.entries[0];p=entry.profile
    catalog=entry.catalog.edit(1,[(p.key_at(i),Pick.for_profile(p,80.)) for i in range(p.shape[1]) if i!=239]).add('Lower')
    catalog=catalog.edit(2,[(p.key_at(i),Pick.for_profile(p,400.)) for i in range(p.shape[1]) if i!=239])
    stack=(Stack().add(Operation.FFT_BP,(100.,700.,10.))
        .add(Operation.EXP,(6.,60.))
        .add(Operation.TOP,Frozen.capture(catalog,[1],5.,shape='exponential'))
        .add(Operation.BELOW,Frozen.capture(catalog,[2],10.)))
    project=Project([replace(entry,catalog=catalog,processing=stack)])
    window.track_plot.set_provider('none');window.attach_project(project)
    qtbot.waitUntil(lambda:window.plot.frame is not None and not window.plot._viewport_pending,timeout=30000)
    before=window.plot.frame.data.copy();before_levels=window.plot._levels
    panel=window.processing_panel;panel.widget.setCurrentRow(2)
    assert panel.selected().operation is Operation.EXP
    def edit(dialog):
        values=dialog.findChildren(QDoubleSpinBox);values[0].setValue(30.);values[1].setValue(60.)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Apply).click()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog,'exec',edit);panel.edit()
    history=project.processing_history();assert history.current.get(2).value==(30.,60.)
    qtbot.waitUntil(lambda:window.plot.frame is not None and not window.plot._viewport_pending,timeout=30000)
    frame=window.plot.frame
    assert np.isnan(frame.data[:,np.flatnonzero(frame.trace_indices==239)[0]]).all()
    from echodzpro.ui.viewer import render_frame,geometry
    fresh=render_frame(p,geometry(p),window.plot.getViewBox().viewRange(),processing=history.current,stable_bins=True)
    np.testing.assert_allclose(frame.data,fresh.data,rtol=0,atol=0,equal_nan=True)
    mask=np.isfinite(before)&np.isfinite(frame.data)
    assert mask.any() and not np.allclose(before[mask],frame.data[mask])
    old_normal=np.clip((before[mask]-before_levels[0])/(before_levels[1]-before_levels[0]),0,1)
    lo,hi=window.plot._levels;new_normal=np.clip((frame.data[mask]-lo)/(hi-lo),0,1)
    difference=float(np.mean(np.abs(new_normal-old_normal)))
    print('REAL energy: mean normalized difference',difference,
          'levels before/after',before_levels,window.plot._levels)
    assert window.plot._levels==before_levels and difference>.05
    window.plot.auto_contrast()
    assert not window.plot._hold_processing_contrast and window.plot._levels!=before_levels
    assert digest()==original_hash


def test_edit_preserves_window_auto_and_palette_lock(window,qtbot,tmp_path,monkeypatch):
    project,_=profile_project(tmp_path);window.track_plot.set_provider('none');window.attach_project(project)
    plot=window.plot;panel=window.processing_panel
    plot.set_window_contrast(True)
    qtbot.waitUntil(lambda:not plot._window_contrast_timer.isActive(),timeout=5000)
    before=plot._levels
    panel.widget.setCurrentRow(2)
    def edit(dialog):
        values=dialog.findChildren(QDoubleSpinBox);values[0].setValue(18.)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Apply).click()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog,'exec',edit);panel.edit();qtbot.wait(350)
    assert plot._window_contrast_enabled and plot._auto_contrast_enabled
    assert plot._levels==before and plot._hold_processing_contrast
    x,y=plot.getViewBox().viewRange();dy=(y[1]-y[0])*.15
    plot._set_range((x,(y[0]+dy,y[1]-dy)))
    qtbot.waitUntil(lambda:not plot._hold_processing_contrast and not plot._window_contrast_timer.isActive(),timeout=5000)
    assert plot._window_contrast_enabled and plot._levels!=before
    # Another edit holds the new levels; explicit recalculation releases them.
    panel.widget.setCurrentRow(2)
    def edit_next(dialog):
        values=dialog.findChildren(QDoubleSpinBox);values[0].setValue(22.)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Apply).click()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog,'exec',edit_next);panel.edit()
    assert plot._hold_processing_contrast
    held=plot._levels
    plot.auto_contrast()
    qtbot.waitUntil(lambda:not plot._window_contrast_timer.isActive(),timeout=5000)
    assert plot._window_contrast_enabled and not plot._hold_processing_contrast
    assert plot._levels!=held
    plot.set_palette_locked(True);locked=plot._levels
    panel.widget.setCurrentRow(2)
    def edit_again(dialog):
        values=dialog.findChildren(QDoubleSpinBox);values[0].setValue(24.)
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Apply).click()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog,'exec',edit_again);panel.edit();qtbot.wait(250)
    assert plot._palette_locked and plot._levels==locked and plot._window_contrast_enabled
