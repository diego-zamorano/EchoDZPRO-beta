"""Reversible noncontiguous seismic trace removal from original identities."""
import hashlib
import json
import os
from pathlib import Path
import numpy as np
import pytest

from echodzpro.projects import load_project,save_project
from echodzpro.projects.cut import apply_remove_traces,prepare_remove_traces,commit_remove_traces,apply_cut,install
from echodzpro.ui.session_history import SessionHistory
from test_cut_025 import make


@pytest.mark.parametrize('disk',[False,True])
@pytest.mark.parametrize('filtered',[False,True])
def test_remove_roundtrip_undo_gps_picking_and_marks(tmp_path,disk,filtered):
    project,original=make(tmp_path)
    original_data=original.amplitudes.copy();old_marks=project.marks('a')
    before,after=apply_remove_traces(project,'a',[35,90],filtered=filtered,cache_directory=tmp_path if disk else None)
    q=project.entries[0].profile;keep=[0,1,3,5]
    np.testing.assert_array_equal(q.record_ids,[10,20,50,99])
    np.testing.assert_array_equal(q.amplitudes,original_data[:,keep]*(2 if filtered else 1))
    np.testing.assert_array_equal(q.coordinates.x,original.coordinates.x[keep])
    np.testing.assert_array_equal(q.trace_axes[0].values,original.trace_axes[0].values[keep])
    assert len(project.entries[0].catalog.get(1).picks)==4
    assert not any(mark.kind=='poi' for mark in project.marks('a'))
    assert len([mark for mark in project.marks('a') if mark.kind=='brush'])==3
    assert bool(project.entries[0].processing.layers) is not filtered
    journal=SessionHistory();journal.record('remove',lambda:install(project,before,after),lambda:install(project,after,before))
    assert journal.undo() and project.entries[0].profile is original and project.marks('a')==old_marks
    assert journal.redo() and project.entries[0].profile is q
    path=tmp_path/'roundtrip.echo';save_project(project,path)
    reopened=load_project(path,lambda *args:original,cache_directory=tmp_path if disk else None)
    np.testing.assert_array_equal(reopened.entries[0].profile.amplitudes,q.amplitudes)
    np.testing.assert_array_equal(reopened.entries[0].profile.record_ids,q.record_ids)
    np.testing.assert_array_equal(reopened.entries[0].profile.coordinates.x,q.coordinates.x)
    assert reopened.marks('a')==project.marks('a')
    assert reopened.entries[0].catalog.get(1).picks==project.entries[0].catalog.get(1).picks
    np.testing.assert_array_equal(original.amplitudes,original_data)


def test_remove_rejects_invalid_and_cancel_without_changing_project(tmp_path):
    project,original=make(tmp_path);before=project._entries['a']
    for records in ([],[10,10],[777],[10,20,35,50,90,99]):
        with pytest.raises(ValueError):apply_remove_traces(project,'a',records)
    with pytest.raises(ValueError,match='budget'):apply_remove_traces(project,'a',[10],budget=1)
    def cancel():raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):apply_remove_traces(project,'a',[10],check=cancel)
    assert project._entries['a'] is before and project.entries[0].profile is original and not project._cuts


def test_existing_contiguous_recipe_rejects_noncontiguous_tampering(tmp_path):
    project,original=make(tmp_path);apply_cut(project,'a',1,5)
    path=tmp_path/'tamper.echo';save_project(project,path)
    manifest=json.loads(path.read_text());manifest['profiles'][0]['cut']['stages'][0]['records']=[20,50]
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError,match='contiguous'):load_project(path,lambda *args:original)


def test_removed_stage_rejects_reorder_and_duplicates_on_load(tmp_path):
    project,original=make(tmp_path);apply_remove_traces(project,'a',[35])
    path=tmp_path/'tamper.echo';save_project(project,path);manifest=json.loads(path.read_text())
    for records in ([20,10],[10,10]):
        manifest['profiles'][0]['cut']['stages'][0]['records']=records;path.write_text(json.dumps(manifest))
        with pytest.raises(ValueError,match='contiguous'):load_project(path,lambda *args:original)


@pytest.mark.parametrize('disk',[False,True])
def test_spatial_filters_are_applied_before_removal(tmp_path,disk):
    from echodzpro import spatial
    project,p=make(tmp_path)
    project.processing_history().apply(lambda s:s.add(spatial.MEAN,(4,)))
    stack=project.processing_history().current
    expected=stack.evaluate(p.amplitudes,p.valid_mask,fs=8000.,records=p.record_ids,profile=p)
    apply_remove_traces(project,'a',[20,90],filtered=True,cache_directory=tmp_path if disk else None)
    np.testing.assert_allclose(project.entries[0].profile.amplitudes,expected[:,[0,2,3,5]],rtol=0,atol=1e-6,equal_nan=True)


def test_selection_provenance_survives_prior_cut_and_reopen(tmp_path):
    project,p=make(tmp_path);apply_cut(project,'a',1,6)
    selection={'method':'Waveform Similarity','threshold':.8,'examples':[35,90],
               'automatic':True,'basis':'visible_processing'}
    apply_remove_traces(project,'a',[35,90],filtered=True,cache_directory=tmp_path,selection=selection)
    path=tmp_path/'provenance.echo';save_project(project,path)
    saved=json.loads(path.read_text());assert saved['profiles'][0]['cut']['stages'][-1]['selection']==selection
    reopened=load_project(path,lambda *args:p,cache_directory=tmp_path)
    np.testing.assert_array_equal(reopened.entries[0].profile.record_ids,[20,50,99])
    assert reopened._cuts['a']['stages'][-1]['selection']==selection
    for bad in (
        {**selection,'examples':[20]}, {**selection,'examples':[777]},
        {**selection,'threshold':1.1}, {**selection,'threshold':float('nan')},
        {**selection,'automatic':False}, {**selection,'method':'Unknown'},
        {**selection,'basis':'Unknown'}, {**selection,'extra':1}):
        saved['profiles'][0]['cut']['stages'][-1]['selection']=bad
        path.write_text(json.dumps(saved))
        with pytest.raises(ValueError):load_project(path,lambda *args:p,cache_directory=tmp_path)


def test_manual_selection_provenance_and_invalid_input_are_atomic(tmp_path):
    project,p=make(tmp_path)
    selection={'method':'Waveform Similarity','threshold':None,'examples':[35],
               'automatic':False,'basis':'original'}
    with pytest.raises(ValueError,match='removed trace'):
        prepare_remove_traces(project,'a',[20],selection=selection)
    assert project.entries[0].profile is p and not project._cuts
    apply_remove_traces(project,'a',[35],selection=selection)
    assert project._cuts['a']['stages'][-1]['selection']==selection


def test_waypoints_follow_retained_original_traces(tmp_path):
    from echodzpro.annotations import Mark
    project,p=make(tmp_path)
    project.set_marks('a',False,tuple(Mark('waypoint','#12abef',((float(x),.25),),str(x)) for x in (1,2,3)))
    before,after=apply_remove_traces(project,'a',[35,90])
    marks=project.marks('a')
    assert [(m.label,m.points[0][0]) for m in marks]==[('1',1.),('3',2.)]
    install(project,before,after)
    assert [m.label for m in project.marks('a')]==['1','2','3']


@pytest.mark.parametrize('change',['picking','processing','marks'])
def test_prepare_is_unpublished_and_stale_commit_is_rejected(tmp_path,change):
    from echodzpro.processing import Operation
    from echodzpro.annotations import Mark
    project,original=make(tmp_path)
    old_entry=project._entries['a'];old_recipe=dict(project._cuts)
    prepared=prepare_remove_traces(project,'a',[35],cache_directory=tmp_path)
    assert project._entries['a'] is old_entry and project._cuts==old_recipe
    if change=='picking':project.history().apply('change',lambda c:c.properties(1,name='new name'))
    if change=='processing':project.processing_history().apply(lambda s:s.add(Operation.GAIN,3.))
    if change=='marks':project.set_marks('a',False,(Mark('waypoint','#ff0000',((1.,1.),),'new'),))
    with pytest.raises(RuntimeError,match='changed'):commit_remove_traces(project,prepared)
    assert project._entries['a'] is old_entry and project.entries[0].profile is original and project._cuts==old_recipe


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real Todos los Santos data not configured')
def test_real_todos_santos_filtered_selection_and_reopen(tmp_path):
    from echodzpro.processing import Operation
    from echodzpro.readers.rsd_project import import_recording,reopen_rsd
    path=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])/'bp_trz_2024-01-19_10-37-00.txt'
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    old=digest();project=import_recording(path,cache_directory=tmp_path).project
    e=project.entries[0];p=e.profile
    project.processing_history().apply(lambda s:s.add(Operation.FFT_BP,(100.,700.,10.)))
    stack=project.processing_history().current
    positions=np.array([0,1,2,3]);expected=stack.evaluate(p.amplitudes[:,positions],p.valid_mask[:,positions],fs=8000.,records=p.record_ids[positions],profile=p)
    before,after=apply_remove_traces(project,e.id,[int(p.record_ids[5]),int(p.record_ids[20])],filtered=True,cache_directory=tmp_path)
    q=project.entries[0].profile;np.testing.assert_allclose(q.amplitudes[:,:4],expected,rtol=0,atol=0,equal_nan=True)
    assert q.shape[1]==329 and not q.valid_mask[:,int(np.flatnonzero(q.record_ids==240)[0])].any()
    np.testing.assert_array_equal(q.coordinates.x[:4],p.coordinates.x[:4])
    dest=tmp_path/'real.echo';save_project(project,dest)
    restored=reopen_rsd(dest,mixed=True,cache_directory=tmp_path).project.entries[0].profile
    np.testing.assert_array_equal(restored.record_ids,q.record_ids)
    np.testing.assert_allclose(restored.amplitudes,q.amplitudes,rtol=0,atol=0,equal_nan=True)
    assert digest()==old
