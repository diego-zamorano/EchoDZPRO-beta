"""Mixed trace duration merge keeps every native sample and explicit NoData."""
from dataclasses import replace
from pathlib import Path
import hashlib
import os
import shutil

import numpy as np
import pytest

from echodzpro.domain import Axis,Profile
from echodzpro.projects import Entry
from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge,read_archive
from echodzpro.readers.bubbles_txt import import_bubbles_txt
from echodzpro.readers.seismic_extended import read_extended
from test_merge_026 import file


def longer_file(tmp_path):
    p=tmp_path/'long.txt'
    rows=['SAMPLERATE 8000']
    for i,clock in enumerate(('120010','120009','120011')):
        payload=''.join(f'{(j+i+1)*65536:08x}' for j in range(12))
        rows.append(f'TRAZA S5030.{i+30:06d} W07310.000000 Z180.0 UTC{clock} 0x{payload}')
    p.write_text('\n'.join(rows)+'\n',encoding='ascii')
    return import_bubbles_txt(p).project.entries[0]


def test_mixed_duration_sgy_keeps_all_samples_masks_utc_and_sources(tmp_path):
    a=file(tmp_path,'short.txt',1,30);b=longer_file(tmp_path)
    before=[hashlib.sha256(e.path.read_bytes()).hexdigest() for e in (a,b)]
    plan=make_ordered_plan((a,b),((0,4),(0,3)),gap_spacing=1e6)
    assert plan.mixed_sample_lengths and plan.longest_profile.shape[0]==12
    assert 'NoData' in plan.note and not any(plan.gap_counts)
    with pytest.raises(ValueError,match='SEG-Y'):
        write_ordered_merge(plan,tmp_path/'unsafe.txt')
    dest=tmp_path/'mixed.sgy';write_ordered_merge(plan,dest)
    q=read_extended(dest,cache_directory=tmp_path)
    assert q.shape==(12,7)
    np.testing.assert_array_equal(q.amplitudes[:8,:4],a.profile.amplitudes)
    assert not q.valid_mask[8:,:4].any()
    np.testing.assert_array_equal(q.valid_mask[:8,:4],a.profile.valid_mask)
    np.testing.assert_array_equal(q.valid_mask[:,4:],b.profile.valid_mask)
    mask=b.profile.valid_mask
    np.testing.assert_array_equal(q.amplitudes[:,4:][mask],b.profile.amplitudes[mask])
    assert not q.valid_mask[:,5].any()
    clock=q.trace_axes[0].values
    assert np.isnan(clock[5]) and np.isfinite(clock[[0,1,2,3,4,6]]).all()
    provenance=read_archive(dest,q.source.sha256)['sources']
    assert [a['samples_per_trace'] for a in provenance]==[8,12]
    assert [e.profile.source.sha256 for e in (a,b)]==before
    assert [hashlib.sha256(e.path.read_bytes()).hexdigest() for e in (a,b)]==before


def test_reject_different_start_or_sample_interval(tmp_path):
    a=file(tmp_path,'short.txt',1,30);b=longer_file(tmp_path)
    p=b.profile
    for t in (np.arange(12)*.25,np.arange(12)*.125+1):
        altered=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,
                        valid_mask=p.valid_mask,record_ids=p.record_ids,coordinates=p.coordinates,
                        amplitude_unit=p.amplitude_unit,sample_axes=[Axis('two_way_time',t,'ms')])
        with pytest.raises(ValueError,match='interval or start'):
            make_ordered_plan((a,Entry.create(b.id,b.path,altered)),((0,4),(0,3)))


def test_cut_profile_with_unknown_first_utc_keeps_later_observed_time(tmp_path):
    from echodzpro.projects.merge import utc_values
    a=file(tmp_path,'short.txt',1,30);b=longer_file(tmp_path)
    shortened=b.profile.take_traces([1,2]);b=Entry.create(b.id,b.path,shortened)
    assert np.isnan(shortened.trace_axes[0].values[0])
    np.testing.assert_allclose(utc_values(b,allow_partial=True),[np.nan,43211.],equal_nan=True)
    plan=make_ordered_plan((a,b),((0,4),(0,2)),gap_spacing=1e6)
    dest=tmp_path/'partial_utc.sgy';write_ordered_merge(plan,dest)
    result=read_extended(dest)
    np.testing.assert_allclose(result.trace_axes[0].values[-2:],[np.nan,43211.],equal_nan=True)


def test_spin_wheel_scrolls_table_and_filename_column_is_readable(tmp_path,qtbot,monkeypatch):
    from PySide6.QtCore import QPoint,QPointF,Qt
    from PySide6.QtGui import QWheelEvent
    from PySide6.QtWidgets import QApplication
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_merge import MergeDialog
    from test_filter_scope import _project
    project=_project(tmp_path)
    window=MainWindow();qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.track_plot.set_provider('none');window.attach_project(project)
    dialog=MergeDialog(window);qtbot.addWidget(dialog);dialog.table.setFixedHeight(65)
    dialog.show();qtbot.waitUntil(dialog.isVisible);qtbot.wait(50)
    scroll=dialog.table.verticalScrollBar();assert scroll.maximum()>0
    for spin in dialog.values[0]:
        for target in (spin,spin.lineEdit()):
            scroll.setValue(0);value=spin.value()
            pos=QPointF(target.rect().center());glob=QPointF(target.mapToGlobal(pos.toPoint()))
            event=QWheelEvent(pos,glob,QPoint(0,0),QPoint(0,-120),Qt.MouseButton.NoButton,
                              Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.ScrollUpdate,False)
            QApplication.sendEvent(target,event)
            assert spin.value()==value and scroll.value()>0
    assert dialog.table.columnWidth(5)>=dialog.table.fontMetrics().horizontalAdvance(project.entries[0].path.name)
    area=dialog.screen().availableGeometry()
    assert dialog.width()<=area.width() and dialog.height()<=area.height()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real Todos los Santos data not configured')
def test_real_nine_profiles_full_merge_roundtrip(tmp_path):
    from echodzpro.projects.merge import utc_values
    if shutil.disk_usage(tmp_path).free<4*1024**3:pytest.skip('Real merge requires 4 GiB free temporary space')
    base=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])
    names=['12-45-06','12-50-40','12-56-15','13-01-49','13-07-24','13-12-58','13-18-33','13-24-07','13-31-09']
    paths=[base/f'bp_trz_2024-01-19_{name}.txt' for name in names]
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
    before=[digest(p) for p in paths]
    entries=[import_bubbles_txt(p,cache_directory=tmp_path).project.entries[0] for p in paths]
    plan=make_ordered_plan(entries,[(0,e.profile.shape[1]) for e in entries])
    out=tmp_path/'actual_merged.sgy';write_ordered_merge(plan,out)
    q=read_extended(out,cache_directory=tmp_path)
    assert q.shape==(4000,plan.count) and plan.mixed_sample_lengths
    cursor=0
    for k,e in enumerate(entries):
        p=e.profile;n=p.shape[1]
        for j in range(0,n,32):
            end=min(n,j+32);valid=p.valid_mask[:,j:end]
            np.testing.assert_array_equal(q.valid_mask[:p.shape[0],cursor+j:cursor+end],valid)
            assert not q.valid_mask[p.shape[0]:,cursor+j:cursor+end].any()
            np.testing.assert_array_equal(q.amplitudes[:p.shape[0],cursor+j:cursor+end][valid],p.amplitudes[:,j:end][valid])
        np.testing.assert_array_equal(q.coordinates.x[cursor:cursor+n],plan.coords[k][:,0])
        np.testing.assert_array_equal(q.coordinates.y[cursor:cursor+n],plan.coords[k][:,1])
        np.testing.assert_array_equal(q.coordinates.z[cursor:cursor+n],p.coordinates.z)
        times=utc_values(e,allow_partial=True)
        np.testing.assert_allclose(q.trace_axes[0].values[cursor:cursor+n],times%86400,rtol=0,atol=1e-9,equal_nan=True)
        cursor+=n
        if k<len(plan.gap_counts):
            gap=plan.gap_counts[k];assert not q.valid_mask[:,cursor:cursor+gap].any();cursor+=gap
    assert cursor==plan.count
    archive=read_archive(out,q.source.sha256)
    assert [x['records'] for x in archive['sources']]==[e.profile.record_ids.tolist() for e in entries]
    assert [x['samples_per_trace'] for x in archive['sources']]==[e.profile.shape[0] for e in entries]
    assert [digest(p) for p in paths]==before
