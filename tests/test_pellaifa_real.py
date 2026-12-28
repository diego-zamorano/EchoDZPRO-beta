"""Opt-in regression against immutable field files; outputs use private temp storage."""
import os
from pathlib import Path
import hashlib
import numpy as np
import pytest


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_PELLAIFA_MERGED'),reason='Pellaifa merged fixture not configured')
def test_import_real_pellaifa_merged_with_cache(qtbot,monkeypatch):
    from echodzpro.ui.qt_import import ImportWorker
    from echodzpro.readers.io import ByteSource
    source=Path(os.environ['ECHODZPRO_PELLAIFA_MERGED'])
    cache=Path(os.environ['ECHODZPRO_PELLAIFA_CACHE'])
    monkeypatch.setenv('ECHODZPRO_CACHE_DIRECTORY',str(cache))
    worker=ImportWorker(source,operation='import')
    worker.run()
    assert worker.error is None,worker.error
    profile=worker.result.project.entries[0].profile
    assert profile.shape[0]==47040
    assert profile.sample_axes[0].values[1]==pytest.approx(1000/96000)
    assert profile._amplitudes.resident_bytes==0 and profile._valid.resident_bytes==0
    assert ByteSource(source).sha256()==profile.source.sha256


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_PELLAIFA_DIR'),reason='Pellaifa segments not configured')
def test_real_pellaifa_55_segment_import_and_plan():
    from echodzpro.projects.merge import make_ordered_plan
    from echodzpro.readers.io import ByteSource
    from echodzpro.readers.rsd_project import import_many,retained
    directory=Path(os.environ['ECHODZPRO_PELLAIFA_DIR'])
    cache=Path(os.environ['ECHODZPRO_PELLAIFA_CACHE'])
    paths=sorted(p for p in directory.glob('*.txt') if 'merged' not in p.name.lower())
    assert len(paths)==55
    imported=import_many(paths,mixed=True,cache_directory=cache)
    entries=imported.project.entries
    assert len(entries)==55 and all(e.profile.shape[0]==47040 for e in entries)
    assert all(e.profile._amplitudes.resident_bytes==0 for e in entries)
    for entry in entries:
        assert ByteSource(entry.path).sha256()==entry.profile.source.sha256
    plan=make_ordered_plan(entries,[(0,e.profile.shape[1]) for e in entries])
    native=sum(e.profile.shape[1] for e in entries)
    merged=next(p for p in directory.glob('*.txt') if 'merged' in p.name.lower())
    stream=hashlib.sha256()
    for i,path in enumerate(paths):
        with path.open('rb') as source:
            header=source.readline()
            if i==0:stream.update(header)
            while chunk:=source.read(1024**2):stream.update(chunk)
    combined=stream.hexdigest()
    merged_hash=ByteSource(merged).sha256()
    print(f'PELLAIFA segments={len(entries)} native_traces={native} gap_traces={sum(plan.gap_counts)} '
          f'output_traces={plan.count} retained={retained(imported.project)} '
          f'max_gap_m={max(plan.gaps_m,default=0):.3f} concatenation_matches_merged={combined==merged_hash}')
    assert np.isfinite(plan.coords[0]).all()


@pytest.mark.skipif(os.environ.get('ECHODZPRO_PELLAIFA_FULL')!='1',reason='Full Pellaifa merge not requested')
def test_real_pellaifa_full_txt_merge_roundtrip():
    from tempfile import TemporaryDirectory
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge,read_archive,utc_values
    from echodzpro.readers.io import ByteSource
    from echodzpro.readers.rsd_project import import_many,import_recording
    directory=Path(os.environ['ECHODZPRO_PELLAIFA_DIR'])
    cache=Path(os.environ['ECHODZPRO_PELLAIFA_CACHE'])
    paths=sorted(p for p in directory.glob('*.txt') if 'merged' not in p.name.lower())
    assert len(paths)==55
    with TemporaryDirectory(prefix='echodzpro-pellaifa-check-',dir=cache) as tmp:
        entries=import_many(paths,mixed=True,cache_directory=tmp).project.entries
        plan=make_ordered_plan(entries,[(0,e.profile.shape[1]) for e in entries],gap_spacing=1000)
        assert plan.count==3080 and not any(plan.gap_counts)
        output=Path(tmp)/'pellaifa-test.txt'
        write_ordered_merge(plan,output,budget=256*1024**2)
        result=import_recording(output,cache_directory=tmp).project.entries[0].profile
        original=next(p for p in directory.glob('*.txt') if 'merged' in p.name.lower())
        normalized=hashlib.sha256()
        with original.open('rb') as source:
            for line in source:normalized.update(line.rstrip(b'\r\n')+b'\n')
        assert result.source.sha256==normalized.hexdigest()
        assert result.shape==(47040,3080)
        np.testing.assert_array_equal(result.record_ids,np.arange(1,3081))
        native_utc=np.concatenate([utc_values(entry) for entry in entries])
        np.testing.assert_allclose(result.trace_axes[0].values,native_utc-native_utc[0],rtol=0,atol=1e-8)
        offset=0
        for entry in entries:
            p=entry.profile;n=p.shape[1];sl=slice(offset,offset+n)
            for start in range(0,n,16):
                stop=min(n,start+16)
                np.testing.assert_array_equal(result.amplitudes[:,offset+start:offset+stop],p.amplitudes[:,start:stop])
                np.testing.assert_array_equal(result.valid_mask[:,offset+start:offset+stop],p.valid_mask[:,start:stop])
            for name in ('x','y','z'):
                np.testing.assert_array_equal(getattr(result.coordinates,name)[sl],getattr(p.coordinates,name))
            offset+=n
        archive=read_archive(output,result.source.sha256)
        assert len(archive['sources'])==55
        assert [item['source_sha256'] for item in archive['sources']]==[entry.profile.source.sha256 for entry in entries]
        assert [item['records'] for item in archive['sources']]==[entry.profile.record_ids.tolist() for entry in entries]
        del result,entries,plan


@pytest.mark.skipif(os.environ.get('ECHODZPRO_PELLAIFA_REV2')!='1',reason='Full Pellaifa SEG-Y Rev 2.1 merge not requested')
def test_real_pellaifa_55_segment_rev2_merge_with_gaps():
    from tempfile import TemporaryDirectory
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge,read_archive,utc_values
    from echodzpro.readers.rsd_project import import_many,import_recording
    directory=Path(os.environ['ECHODZPRO_PELLAIFA_DIR'])
    cache=Path(os.environ['ECHODZPRO_PELLAIFA_CACHE'])
    paths=sorted(p for p in directory.glob('*.txt') if 'merged' not in p.name.lower())
    assert len(paths)==55
    with TemporaryDirectory(prefix='echodzpro-pellaifa-rev2-',dir=cache) as tmp:
        entries=import_many(paths,mixed=True,cache_directory=tmp).project.entries
        refs={entry.id:'EPSG:4326' for entry in entries}
        plan=make_ordered_plan(entries,[(0,e.profile.shape[1]) for e in entries],references=refs)
        assert sum(plan.gap_counts)==9 and plan.count==3089
        output=Path(tmp)/'pellaifa-rev2.sgy'
        stage=[None,-1]
        def progress(name,done,total):
            percent=int(100*done/max(1,total))
            if name!=stage[0] or percent>=stage[1]+20:
                print(f'REV2 {name}: {percent}%',flush=True)
                stage[:]=[name,percent]
        write_ordered_merge(plan,output,budget=256*1024**2,progress=progress)
        result=import_recording(output,cache_directory=tmp).project.entries[0].profile
        assert result.shape==(47040,3089)
        assert result.sample_axes[0].values[1]==pytest.approx(1000/96000,rel=1e-12)
        assert result.coordinates.crs=='EPSG:4326'
        assert result.coordinates.z_unit=='m' and result.coordinates.vertical_reference is None
        np.testing.assert_array_equal(result.record_ids,np.arange(1,3090))
        offset=0
        for k,entry in enumerate(entries):
            p=entry.profile;n=p.shape[1]
            for start in range(0,n,16):
                stop=min(n,start+16)
                np.testing.assert_array_equal(result.amplitudes[:,offset+start:offset+stop],p.amplitudes[:,start:stop])
                np.testing.assert_array_equal(result.valid_mask[:,offset+start:offset+stop],p.valid_mask[:,start:stop])
            np.testing.assert_allclose(result.coordinates.x[offset:offset+n],plan.coords[k][:,0],rtol=0,atol=1e-12)
            np.testing.assert_allclose(result.coordinates.y[offset:offset+n],plan.coords[k][:,1],rtol=0,atol=1e-12)
            np.testing.assert_array_equal(result.coordinates.z[offset:offset+n],p.coordinates.z)
            np.testing.assert_allclose(result.trace_axes[0].values[offset:offset+n],utc_values(entry)%86400,rtol=0,atol=1e-8)
            offset+=n
            gaps=plan.gap_counts[k] if k<len(plan.gap_counts) else 0
            if gaps:
                assert not result.valid_mask[:,offset:offset+gaps].any()
                assert np.isnan(result.coordinates.x[offset:offset+gaps]).all()
                assert np.isnan(result.coordinates.y[offset:offset+gaps]).all()
                assert np.isnan(result.coordinates.z[offset:offset+gaps]).all()
                assert np.isnan(result.trace_axes[0].values[offset:offset+gaps]).all()
            offset+=gaps
        assert offset==3089
        archive=read_archive(output,result.source.sha256)
        assert [item['source_sha256'] for item in archive['sources']]==[entry.profile.source.sha256 for entry in entries]
        assert [item['records'] for item in archive['sources']]==[entry.profile.record_ids.tolist() for entry in entries]
        del result,entries,plan


@pytest.mark.skipif(os.environ.get('ECHODZPRO_PELLAIFA_3')!='1',reason='Longitudinal 3 SEG-Y Rev 2.1 merge not requested')
def test_real_pellaifa_longitudinal3_rev2_merge():
    from tempfile import TemporaryDirectory
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge,read_archive,utc_values
    from echodzpro.readers.rsd_project import import_many,import_recording
    directory=Path(os.environ['ECHODZPRO_PELLAIFA_3_DIR'])
    cache=Path(os.environ['ECHODZPRO_PELLAIFA_CACHE'])
    paths=sorted(p for p in directory.glob('*.txt') if 'merged' not in p.name.lower())
    assert len(paths)==15
    with TemporaryDirectory(prefix='echodzpro-pellaifa3-rev2-',dir=cache) as tmp:
        entries=import_many(paths,mixed=True,cache_directory=tmp).project.entries
        refs={entry.id:'EPSG:4326' for entry in entries}
        plan=make_ordered_plan(entries,[(0,e.profile.shape[1]) for e in entries],references=refs)
        print(f'PELLAIFA3 sources={len(entries)} native={sum(e.profile.shape[1] for e in entries)} gaps={sum(plan.gap_counts)} output={plan.count}',flush=True)
        output=Path(tmp)/'pellaifa3-rev2.sgy'
        write_ordered_merge(plan,output,budget=256*1024**2)
        result=import_recording(output,cache_directory=tmp).project.entries[0].profile
        assert result.shape==(47040,plan.count)
        assert result.sample_axes[0].values[1]==pytest.approx(1000/96000,rel=1e-12)
        assert result.coordinates.crs=='EPSG:4326'
        assert result.coordinates.z_unit=='m' and result.coordinates.vertical_reference is None
        np.testing.assert_array_equal(result.record_ids,np.arange(1,plan.count+1))
        offset=0
        for k,entry in enumerate(entries):
            p=entry.profile;n=p.shape[1]
            for start in range(0,n,16):
                stop=min(n,start+16)
                np.testing.assert_array_equal(result.amplitudes[:,offset+start:offset+stop],p.amplitudes[:,start:stop])
                np.testing.assert_array_equal(result.valid_mask[:,offset+start:offset+stop],p.valid_mask[:,start:stop])
            for name in ('x','y'):
                np.testing.assert_allclose(getattr(result.coordinates,name)[offset:offset+n],getattr(p.coordinates,name),rtol=0,atol=1e-12)
            if p.coordinates.z is None:
                assert np.isnan(result.coordinates.z[offset:offset+n]).all()
            else:
                np.testing.assert_array_equal(result.coordinates.z[offset:offset+n],p.coordinates.z)
            np.testing.assert_allclose(result.trace_axes[0].values[offset:offset+n],utc_values(entry)%86400,rtol=0,atol=1e-8)
            offset+=n
            gaps=plan.gap_counts[k] if k<len(plan.gap_counts) else 0
            if gaps:
                assert not result.valid_mask[:,offset:offset+gaps].any()
                for name in ('x','y','z'):
                    assert np.isnan(getattr(result.coordinates,name)[offset:offset+gaps]).all()
                assert np.isnan(result.trace_axes[0].values[offset:offset+gaps]).all()
            offset+=gaps
        assert offset==plan.count
        archive=read_archive(output,result.source.sha256)
        assert [item['source_sha256'] for item in archive['sources']]==[entry.profile.source.sha256 for entry in entries]
        assert [item['records'] for item in archive['sources']]==[entry.profile.record_ids.tolist() for entry in entries]
        del result,entries,plan
