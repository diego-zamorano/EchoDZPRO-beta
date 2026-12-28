from dataclasses import replace
import hashlib
import os
from pathlib import Path
import numpy as np
import pytest

from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from echodzpro.processing import Stack
from echodzpro.projects import Entry
from echodzpro.scene3d.geometry import SceneError, build_scene
from echodzpro.scene3d.processed_curtain import prepare_processed_curtain


def example():
    n=12
    source=np.arange(8*n,dtype=float).reshape(8,n)
    source[3,5]=np.nan
    p=Profile(source=SourceIdentity('b'*64,'test'),modality='Seismics',
              amplitudes=source,record_ids=np.arange(n),amplitude_unit='raw',
              sample_axes=[Axis('two_way_time',np.arange(8.),'ms')],
              coordinates=NativeCoordinates(np.arange(n,dtype=float),np.zeros(n),x_unit='m',y_unit='m'))
    entry=replace(Entry.create('line','line.txt',p),processing=Stack().add('Gain',2))
    scene=build_scene([entry],{},entry.id,max_points=50)
    return entry,scene.tracks[0],source


def test_processed_curtain_uses_stack_without_modifying_original():
    entry,track,source=example()
    item=prepare_processed_curtain(entry,track,velocity_m_s=1500,reference_z_m=0,
        vertical_reference='relative',max_vertices=1000,reserve_bytes=0)
    assert item['data_layer']=='PROCESSED' and item['processing_operations']==['1: Gain']
    values=np.array(item['amplitudes'])
    assert np.max(values)==2*np.nanmax(source)
    np.testing.assert_equal(entry.profile.amplitudes,source)
    assert all(np.isfinite(values))


def test_spatial_filter_uses_original_neighbouring_traces():
    from echodzpro import spatial
    entry,track,_=example()
    entry=replace(entry,processing=Stack().add(spatial.MEAN,(4,)))
    expected=spatial.grid(entry.processing,entry.profile,np.arange(8),np.arange(12))
    item=prepare_processed_curtain(entry,track,velocity_m_s=1500,reference_z_m=0,
        vertical_reference='relative',max_vertices=1000,reserve_bytes=0)
    for (x,_,z),amplitude in zip(item['vertices'],item['amplitudes']):
        assert amplitude==pytest.approx(expected[int(round(-z/.75)),int(round(x))])


def test_scene_snapshot_detects_processing_and_picking_changes():
    from echodzpro.picking import Pick
    from echodzpro.scene3d.launch import _same_inputs
    entry,_,_=example()
    first=((entry,),{},entry.id)
    assert _same_inputs(first,((replace(entry),),{},entry.id))
    changed_stack=replace(entry,processing=entry.processing.add('Offset',1))
    assert not _same_inputs(first,((changed_stack,),{},entry.id))
    catalog=entry.catalog.edit(1,[(entry.profile.key_at(0),Pick(2.))])
    assert not _same_inputs(first,((replace(entry,catalog=catalog),),{},entry.id))


def test_processed_curtain_rejects_budget_and_honours_cancellation(monkeypatch):
    entry,track,_=example()
    from collections import namedtuple
    import echodzpro.scene3d.processed_curtain as module
    usage=namedtuple('usage','total used free')
    monkeypatch.setattr(module.shutil,'disk_usage',lambda _:usage(1000,999,1))
    with pytest.raises(SceneError,match='disk space'):
        prepare_processed_curtain(entry,track,velocity_m_s=1500,reference_z_m=0,
            vertical_reference='relative',reserve_bytes=0,max_vertices=1000)
    def cancel(): raise RuntimeError('cancelled')
    with pytest.raises(RuntimeError,match='cancelled'):
        prepare_processed_curtain(entry,track,velocity_m_s=1500,reference_z_m=0,
            vertical_reference='relative',check=cancel)


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_TXT'),reason='Real Bubbles TXT not configured')
def test_real_bandpass_curtain_matches_independent_full_trace_filter(tmp_path):
    from echodzpro.filters1d import sample_rate
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    path=Path(os.environ['ECHODZPRO_TEST_TXT'])
    def digest():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=digest()
    original=read_bubbles_txt(path,cache_directory=tmp_path).profile
    profile=original.take_traces(np.arange(min(32,original.shape[1])))
    stack=Stack().add('FFT Band-pass',(100,700,20))
    entry=replace(Entry.create('real',path,profile),processing=stack)
    track=build_scene([entry],{profile.source:'EPSG:4326'},entry.id,max_points=64).tracks[0]
    item=prepare_processed_curtain(entry,track,velocity_m_s=1500,reference_z_m=0,
        vertical_reference='relative',max_vertices=4096,reserve_bytes=0)
    expected=stack.evaluate(profile.amplitudes,profile.valid_mask,fs=sample_rate(profile),
                            records=profile.record_ids,profile=profile)
    times=profile.sample_axes[0].values
    for vertex,amplitude in zip(item['vertices'][::max(1,len(item['vertices'])//50)],
                                item['amplitudes'][::max(1,len(item['vertices'])//50)]):
        sample=int(np.argmin(np.abs(times+vertex[2]/.75)))
        matches=np.flatnonzero(np.linalg.norm(track.points[:,:2]-np.asarray(vertex[:2]),axis=1)<1e-5)
        assert len(matches) and any(np.isclose(amplitude,expected[sample,int(track.positions[j])],rtol=1e-6,atol=1e-6) for j in matches)
    assert digest()==before
