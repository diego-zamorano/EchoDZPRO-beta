from dataclasses import replace
from pathlib import Path
import numpy as np
import os
import hashlib
import pytest

from echodzpro.equidistant import make_equidistant
from echodzpro.picking import Provenance
from echodzpro.processing import Stack, Operation
from echodzpro.projects.equidistance_export import (
    prepare_visible_data, publish_equidistant, restore_equidistant_entry,
    provenance_path, picking_path,
)
from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.readers.rsd_project import import_recording
from test_merge_026 import file


@pytest.mark.parametrize('method',['nearest','linear'])
def test_seismic_roundtrip_preserves_mapped_picking_and_source(tmp_path,method):
    entry=file(tmp_path,'source.txt',1,30)
    before=entry.path.read_bytes()
    stack=Stack().add(Operation.GAIN,2.)
    data=prepare_visible_data(entry.profile,stack,cache_directory=tmp_path)
    result=make_equidistant(entry.profile,5.,method,source_crs='EPSG:4326',data=data,cache_directory=tmp_path)
    dest=tmp_path/'result.sgy'
    path,pick,provenance=publish_equidistant(entry,result,dest,catalog=entry.catalog,stack=stack,
                                            source_crs='EPSG:4326',cache_directory=tmp_path)
    assert path==dest and pick==picking_path(dest) and provenance==provenance_path(dest)
    reopened=import_recording(dest,cache_directory=tmp_path).project.entries[0]
    restored=restore_equidistant_entry(reopened,dest)
    assert sum(len(h.picks) for h in restored.catalog.horizons)>0
    if method=='linear':
        assert any(p.provenance==Provenance.INTERPOLATED for h in restored.catalog.horizons for p in h.picks.values())
    from echodzpro.projects import Project,save_project
    from echodzpro.readers.rsd_project import reopen_rsd
    project_path=save_project(Project([restored]),tmp_path/(method+'.echo'))
    reopened_project=reopen_rsd(project_path,mixed=True,cache_directory=tmp_path).project
    assert sum(len(h.picks) for h in reopened_project.entries[0].catalog.horizons)==sum(len(h.picks) for h in restored.catalog.horizons)
    assert entry.path.read_bytes()==before
    # Picking/provenance cannot silently follow a changed sidecar.
    pick.write_bytes(pick.read_bytes()+b' ')
    with pytest.raises(ValueError,match='picking'):restore_equidistant_entry(reopened,dest)
    with pytest.raises(ValueError,match='picking'):import_recording(dest,cache_directory=tmp_path)
    restored_project=reopen_rsd(project_path,mixed=True,cache_directory=tmp_path).project
    assert sum(len(h.picks) for h in restored_project.entries[0].catalog.horizons)==sum(len(h.picks) for h in restored.catalog.horizons)


def test_cancel_or_existing_output_preserves_everything(tmp_path):
    entry=file(tmp_path,'source.txt',1,30);original=entry.path.read_bytes()
    result=make_equidistant(entry.profile,5.,'nearest',source_crs='EPSG:4326',cache_directory=tmp_path)
    target=tmp_path/'result.sgy';target.write_bytes(b'existing')
    with pytest.raises(FileExistsError):
        publish_equidistant(entry,result,target,catalog=entry.catalog,stack=Stack(),cache_directory=tmp_path)
    assert target.read_bytes()==b'existing' and entry.path.read_bytes()==original
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):
        publish_equidistant(entry,result,tmp_path/'cancelled.sgy',catalog=entry.catalog,stack=Stack(),
                            cache_directory=tmp_path,token=token)
    assert not (tmp_path/'cancelled.sgy').exists()


def test_nearest_seismic_rejects_unrepresentable_float64(tmp_path):
    from echodzpro.domain import Profile
    from echodzpro.picking import PickingCatalog
    entry=file(tmp_path,'source.txt',1,30);p=entry.profile
    samples=p.amplitudes.astype(np.float64)+1e-7
    profile=Profile(source=p.source,modality=p.modality,amplitudes=samples,valid_mask=p.valid_mask,
                    record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,sample_axes=p.sample_axes,
                    trace_axes=p.trace_axes,coordinates=p.coordinates)
    entry=replace(entry,profile=profile,catalog=PickingCatalog(profile))
    result=make_equidistant(profile,5.,'nearest',source_crs='EPSG:4326',cache_directory=tmp_path)
    target=tmp_path/'out.sgy'
    with pytest.raises(ValueError,match='preserve these amplitudes exactly'):
        publish_equidistant(entry,result,target,catalog=entry.catalog,stack=Stack(),cache_directory=tmp_path)
    assert not target.exists()


def test_cancellation_during_export_leaves_no_output(tmp_path):
    entry=file(tmp_path,'source.txt',1,30)
    result=make_equidistant(entry.profile,5.,'nearest',source_crs='EPSG:4326',cache_directory=tmp_path)
    token=CancellationToken();target=tmp_path/'out.sgy'
    def progress(done,total):token.cancel()
    with pytest.raises(Cancelled):
        publish_equidistant(entry,result,target,catalog=entry.catalog,stack=Stack(),
                            source_crs='EPSG:4326',cache_directory=tmp_path,token=token,progress=progress)
    assert not target.exists() and not provenance_path(target).exists() and not picking_path(target).exists()


def test_confirmed_overwrite_replaces_all_related_outputs(tmp_path,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.ui.qt_overwrite import confirm_outputs
    entry=file(tmp_path,'source.txt',1,30);source=entry.path.read_bytes()
    result=make_equidistant(entry.profile,5.,'nearest',source_crs='EPSG:4326',cache_directory=tmp_path)
    dest=tmp_path/'out.sgy';side=provenance_path(dest);pick=picking_path(dest)
    for path in (dest,side,pick):path.write_bytes(b'old')
    monkeypatch.setattr(QMessageBox,'question',lambda *args:QMessageBox.StandardButton.Yes)
    state=confirm_outputs(None,[dest,side,pick],[entry.path])
    publish_equidistant(entry,result,dest,catalog=entry.catalog,stack=Stack(),source_crs='EPSG:4326',
                        cache_directory=tmp_path,overwrite_state=state)
    reopened=import_recording(dest,cache_directory=tmp_path).project.entries[0]
    assert reopened.catalog.get(1).picks and entry.path.read_bytes()==source


def test_radar_roundtrip_preserves_missing_gps_and_picking(tmp_path):
    from echodzpro.picking import Pick
    path=tmp_path/'radar.txt'
    path.write_bytes(b'TRAZA T180025.00 S3435.69895 W07021.55442 Z3199.5 0x000000010000000200000003\n'
                     b'TRAZA T180027.00 S3435.69894 W07021.55441 Z3199.5 0xFFFFFFFE00000004\n')
    entry=import_recording(path,dat_options={'samples':3,'dt_ns':12.5}).project.entries[0]
    catalog=entry.catalog.edit(1,[(entry.profile.key_at(i),Pick.for_profile(entry.profile,12.5)) for i in (0,1)])
    entry=replace(entry,catalog=catalog)
    result=make_equidistant(entry.profile,.25,'linear',source_crs='EPSG:4326',cache_directory=tmp_path)
    output,pick,_=publish_equidistant(entry,result,tmp_path/'radar.sgy',catalog=entry.catalog,stack=Stack(),
                                   source_crs='EPSG:4326',cache_directory=tmp_path)
    reopened=import_recording(output,cache_directory=tmp_path).project.entries[0]
    reopened=restore_equidistant_entry(reopened,output)
    assert pick is not None and reopened.catalog.get(1).picks
    assert reopened.profile.shape==result.profile.shape
    np.testing.assert_array_equal(reopened.profile.valid_mask,result.profile.valid_mask)
    np.testing.assert_array_equal(reopened.profile.coordinates.x,result.profile.coordinates.x)
    from echodzpro.projects import Project,save_project
    from echodzpro.readers.rsd_project import reopen_rsd
    project=save_project(Project([reopened]),tmp_path/'radar.echo')
    assert reopen_rsd(project,mixed=True,cache_directory=tmp_path).project.entries[0].catalog.get(1).picks


@pytest.mark.skipif(not os.getenv('ECHODZPRO_BALANCE_SGY'),reason='Real SEG-Y not configured')
def test_real_todos_santos_processed_export_and_gps_gaps(tmp_path):
    from echodzpro.picking.files import load_picking
    path=Path(os.environ['ECHODZPRO_BALANCE_SGY'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest();entry=import_recording(path,cache_directory=tmp_path).project.entries[0]
    cat=load_picking(entry.profile,path.parent/'Picking'/(path.stem+'_P1.epick'))
    stack=Stack().add(Operation.GAIN,2.)
    data=prepare_visible_data(entry.profile,stack,cache_directory=tmp_path)
    result=make_equidistant(entry.profile,10.,'linear',source_crs='EPSG:4326',
                            data=data,cache_directory=tmp_path)
    output,pick,_=publish_equidistant(entry,result,tmp_path/'real.sgy',catalog=cat,stack=stack,
                                     source_crs='EPSG:4326',cache_directory=tmp_path)
    reread=import_recording(output,cache_directory=tmp_path).project.entries[0]
    reread=restore_equidistant_entry(reread,output)
    missing=np.flatnonzero(result.left<0)
    assert len(missing) and not reread.profile.valid_mask[:,missing].any()
    assert not np.isfinite(reread.profile.coordinates.x[missing]).any()
    assert pick is not None and any(h.picks for h in reread.catalog.horizons)
    assert digest()==before


@pytest.mark.skipif(not os.getenv('ECHODZPRO_BALANCE_SGY'),reason='Real SEG-Y not configured')
def test_real_todos_santos_nearest_one_metre_processed(tmp_path):
    from echodzpro.picking.files import load_picking
    path=Path(os.environ['ECHODZPRO_BALANCE_SGY'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest();entry=import_recording(path,cache_directory=tmp_path).project.entries[0]
    catalog=load_picking(entry.profile,path.parent/'Picking'/(path.stem+'_P1.epick'))
    stack=Stack().add(Operation.FFT_BP,(100,700,10)).add(Operation.WINDOW_NORMALIZE,(0,400,1000,20))
    data=prepare_visible_data(entry.profile,stack,cache_directory=tmp_path)
    result=make_equidistant(entry.profile,1.,'nearest',source_crs='EPSG:4326',data=data,cache_directory=tmp_path)
    assert result.profile.shape[1]<entry.profile.shape[1]
    output,pick,_=publish_equidistant(entry,result,tmp_path/'one_metre.sgy',catalog=catalog,stack=stack,
                                     source_crs='EPSG:4326',cache_directory=tmp_path)
    reread=import_recording(output,cache_directory=tmp_path).project.entries[0]
    gaps=np.flatnonzero(result.left<0)
    assert len(gaps) and not reread.profile.valid_mask[:,gaps].any()
    assert pick is not None and any(h.picks for h in reread.catalog.horizons)
    assert digest()==before


@pytest.mark.skipif(not os.getenv('ECHODZPRO_EQUI_GPR'),reason='Real GPR not configured')
@pytest.mark.parametrize('method',['nearest','linear'])
def test_real_cipreses_gpr_equidistance_roundtrip(tmp_path,method):
    path=Path(os.environ['ECHODZPRO_EQUI_GPR'])
    def digest():
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest()
    entry=import_recording(path,dat_options={'samples':1024,'dt_ns':12.5},cache_directory=tmp_path).project.entries[0]
    result=make_equidistant(entry.profile,2.,method,source_crs='EPSG:4326',cache_directory=tmp_path)
    assert 1<result.profile.shape[1]<entry.profile.shape[1]
    output,_,_=publish_equidistant(entry,result,tmp_path/(method+'.sgy'),catalog=entry.catalog,stack=Stack(),
                                   source_crs='EPSG:4326',cache_directory=tmp_path)
    reread=import_recording(output,cache_directory=tmp_path).project.entries[0].profile
    assert reread.shape==result.profile.shape
    np.testing.assert_array_equal(reread.valid_mask,result.profile.valid_mask)
    np.testing.assert_array_equal(reread.amplitudes[reread.valid_mask],result.profile.amplitudes[result.profile.valid_mask])
    assert digest()==before
