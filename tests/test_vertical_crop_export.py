from dataclasses import replace
from pathlib import Path
import hashlib,os
import numpy as np
import pytest
from echodzpro.vertical_crop import crop_profile
from echodzpro.projects.equidistance_export import prepare_visible_data
from echodzpro.projects.vertical_crop_export import publish_vertical_crop,provenance_path,picking_path,_same_sample_axes
from echodzpro.processing import Stack,Operation
from echodzpro.readers.io import CancellationToken,Cancelled
from echodzpro.readers.rsd_project import import_recording,reopen_rsd
from test_merge_026 import file


def test_seismic_crop_export_readback_restores_picks_and_source(tmp_path):
    entry=file(tmp_path,'source.txt',1,30);source=entry.path.read_bytes()
    crop=crop_profile(entry.profile,0,.5,cache_directory=tmp_path)
    dest=tmp_path/'crop.sgy';out,pick,side,omitted=publish_vertical_crop(entry,crop,dest,catalog=entry.catalog,stack=Stack(),source_crs='EPSG:4326',cache_directory=tmp_path)
    restored=import_recording(out,cache_directory=tmp_path).project.entries[0]
    np.testing.assert_array_equal(restored.profile.amplitudes,entry.profile.amplitudes[:5,:])
    assert restored.profile.shape==(5,4) and pick.exists() and side.exists() and omitted==0
    assert len(restored.catalog.get(1).picks)==4 and entry.path.read_bytes()==source
    from echodzpro.projects import Project,save_project
    project=save_project(Project([restored]),tmp_path/'project.echo')
    pick.write_bytes(pick.read_bytes()+b' ')
    with pytest.raises(ValueError,match='picking'):import_recording(out,cache_directory=tmp_path)
    assert len(reopen_rsd(project,mixed=True,cache_directory=tmp_path).project.entries[0].catalog.get(1).picks)==4


def test_omitted_outside_picks_and_no_partial_output_on_cancel(tmp_path):
    entry=file(tmp_path,'source.txt',1,30);crop=crop_profile(entry.profile,0,.125,cache_directory=tmp_path)
    dest,pick,side,omitted=publish_vertical_crop(entry,crop,tmp_path/'short.sgy',catalog=entry.catalog,stack=Stack(),cache_directory=tmp_path)
    assert omitted==4 and pick is None and side.exists()
    assert not import_recording(dest,cache_directory=tmp_path).project.entries[0].catalog.get(1).picks
    token=CancellationToken();token.cancel();target=tmp_path/'cancel.sgy'
    with pytest.raises(Cancelled):publish_vertical_crop(entry,crop,target,catalog=entry.catalog,stack=Stack(),cache_directory=tmp_path,token=token)
    assert not any(x.exists() for x in (target,provenance_path(target),picking_path(target)))


def test_seismic_fractional_start_rejected_without_output(tmp_path):
    entry=file(tmp_path,'source.txt',1,30);crop=crop_profile(entry.profile,.125,.5,cache_directory=tmp_path)
    target=tmp_path/'fraction.sgy'
    with pytest.raises(ValueError,match='preserve this sampling'):
        publish_vertical_crop(entry,crop,target,catalog=entry.catalog,stack=Stack(),cache_directory=tmp_path)
    assert not target.exists()


def test_radar_crop_reopens_ns_and_navigation(tmp_path):
    from echodzpro.picking import Pick
    path=tmp_path/'radar.txt';path.write_bytes(b'TRAZA T180025.00 S3435.69895 W07021.55442 Z3199.5 0x000000010000000200000003\nTRAZA T180027.00 S3435.69894 W07021.55441 Z3199.5 0xFFFFFFFE00000004\n')
    entry=import_recording(path,dat_options={'samples':3,'dt_ns':12.5}).project.entries[0]
    cat=entry.catalog.edit(1,[(entry.profile.key_at(i),Pick.for_profile(entry.profile,12.5)) for i in (0,1)])
    crop=crop_profile(entry.profile,12.5,25.,cache_directory=tmp_path)
    dest,pick,side,omitted=publish_vertical_crop(entry,crop,tmp_path/'radar.sgy',catalog=cat,stack=Stack(),source_crs='EPSG:4326',cache_directory=tmp_path)
    restored=import_recording(dest,cache_directory=tmp_path).project.entries[0]
    assert restored.profile.sample_axes[0].values.tolist()==[12.5,25.] and len(restored.catalog.get(1).picks)==2
    np.testing.assert_array_equal(restored.profile.valid_mask,crop.profile.valid_mask)
    np.testing.assert_array_equal(restored.profile.coordinates.x,crop.profile.coordinates.x)
    assert omitted==0


def test_equivalent_time_units_checked_physically():
    from echodzpro.domain import Axis
    assert _same_sample_axes([Axis('two_way_time',[0.,.125,.25],'ms')],[Axis('two_way_time',[0.,125.,250.],'us')])
    assert not _same_sample_axes([Axis('two_way_time',[0.,.125,.25],'ms')],[Axis('two_way_time',[0.,125.,251.],'us')])


@pytest.mark.skipif(not os.getenv('ECHODZPRO_CROP_TXT'),reason='Real TXT not configured')
def test_real_santos_fft_crop_to_400_ms(tmp_path):
    source=Path(os.environ['ECHODZPRO_CROP_TXT'])
    def digest():
        with source.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before=digest();entry=import_recording(source,cache_directory=tmp_path).project.entries[0]
    stack=Stack().add(Operation.FFT_BP,(100.,700.,10.))
    data=prepare_visible_data(entry.profile,stack,cache_directory=tmp_path)
    crop=crop_profile(entry.profile,0,400,data=data,cache_directory=tmp_path)
    out,pick,side,omitted=publish_vertical_crop(entry,crop,tmp_path/'real.sgy',catalog=entry.catalog,stack=stack,cache_directory=tmp_path)
    restored=import_recording(out,cache_directory=tmp_path).project.entries[0]
    assert restored.profile.shape==(3201,entry.profile.shape[1])
    assert restored.profile.sample_axes[0].values[-1]==400 and pick is None and omitted==0
    np.testing.assert_array_equal(restored.profile.valid_mask,crop.profile.valid_mask)
    assert digest()==before

def test_vertical_crop_without_gps_exports_without_fabricating_coordinates(tmp_path):
    from echodzpro.domain import Profile
    from echodzpro.picking import PickingCatalog
    entry=file(tmp_path,'source.txt',1,30);p=entry.profile
    clean=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,valid_mask=p.valid_mask,
                  record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,sample_axes=p.sample_axes,
                  trace_axes=p.trace_axes,coordinates=None)
    entry=replace(entry,profile=clean,catalog=PickingCatalog(clean));crop=crop_profile(clean,0,.5,cache_directory=tmp_path)
    out,_,_,_=publish_vertical_crop(entry,crop,tmp_path/'nogps.sgy',catalog=entry.catalog,stack=Stack(),cache_directory=tmp_path)
    assert import_recording(out,cache_directory=tmp_path).project.entries[0].profile.coordinates is None

@pytest.mark.parametrize('kind',['equidistance','merge'])
def test_foreign_sidecar_is_preserved_and_export_rejected(tmp_path,kind):
    from echodzpro.projects.equidistance_export import provenance_path as eq_path
    from echodzpro.projects.merge import archive_path as merge_path
    entry=file(tmp_path,'source.txt',1,30);crop=crop_profile(entry.profile,0,.5,cache_directory=tmp_path)
    target=tmp_path/'existing.sgy';foreign=(eq_path(target) if kind=='equidistance' else merge_path(target))
    foreign.write_bytes(b'other provenance')
    with pytest.raises(ValueError,match='existing merge or equidistance metadata'):
        publish_vertical_crop(entry,crop,target,catalog=entry.catalog,stack=Stack(),cache_directory=tmp_path)
    assert foreign.read_bytes()==b'other provenance' and not target.exists()
