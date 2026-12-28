from dataclasses import replace
import numpy as np
import pytest
from echodzpro.processing import Stack
from echodzpro.layer_export import export_layer
from echodzpro.readers.seismic_extended import import_extended,read_extended
from test_segy_delay_preflight import fixture


def test_processed_export_retains_native_timing(tmp_path):
    source=fixture(tmp_path/'original.seg');before=source.read_bytes()
    entry=import_extended(source).project.entries[0]
    entry=replace(entry,processing=Stack().add('Remove DC',()))
    output=export_layer(entry,1,tmp_path/'filtered.sgy')
    restored=read_extended(output)
    assert restored.segy_delays_ms==entry.profile.segy_delays_ms
    np.testing.assert_array_equal(restored.valid_mask,entry.profile.valid_mask)
    assert source.read_bytes()==before


def test_processed_export_rejects_invalid_samples(tmp_path,monkeypatch):
    import echodzpro.layer_export as module
    source=fixture(tmp_path/'original.seg')
    entry=import_extended(source).project.entries[0]
    entry=replace(entry,processing=Stack().add('Remove DC',()))
    def invalid(profile,stack,token):
        yield 0,np.full(profile.shape,np.nan)
    monkeypatch.setattr(module,'blocks',invalid)
    target=tmp_path/'invalid.sgy'
    with pytest.raises(ValueError,match='missing'):
        export_layer(entry,1,target)
    assert not target.exists()


def test_variable_segy_export_preserves_headers_and_discloses_unembedded_reference(tmp_path):
    from echodzpro.ui.qt_export import variable_segy_notice
    source=fixture(tmp_path/'original.seg')
    entry=import_extended(source).project.entries[0]
    original=source.read_bytes()
    copied=export_layer(entry,0,tmp_path/'copy.sgy',source_crs='EPSG:4326')
    assert copied.read_bytes()==original
    entry=replace(entry,processing=Stack().add('Remove DC',()))
    processed=export_layer(entry,1,tmp_path/'processed.sgy',source_crs='EPSG:4326')
    restored=read_extended(processed)
    assert restored.coordinates is None and entry.profile.coordinates is None
    for is_original in (True,False):
        notice=variable_segy_notice(is_original)
        assert 'not embedded' in notice
        assert 'coordinate headers are preserved' in notice


@pytest.mark.parametrize('split', [1, 2])
@pytest.mark.parametrize('filtered', [False, True])
def test_variable_delay_cut_export_preserves_each_native_window(tmp_path,split,filtered):
    from echodzpro.projects.cut_export import export_segments
    source=fixture(tmp_path/'original.seg')
    before=source.read_bytes()
    entry=import_extended(source).project.entries[0]
    if filtered:
        entry=replace(entry,processing=Stack().add('Gain',2))
    directory=tmp_path/'cuts'
    directory.mkdir()
    outputs=export_segments(entry,(split,),directory,suffix='.sgy',filtered=filtered)
    assert len(outputs)==2
    for output, positions in zip(outputs,(list(range(split)),list(range(split,3)))):
        text=output.read_bytes()[:3200].decode('cp500')
        assert ('PROCESSED; FILTER RECIPE NOT EMBEDDED' if filtered else 'ORIGINAL') in text
        restored=read_extended(output)
        for j, original in enumerate(positions):
            delay=entry.profile.segy_delays_ms[original]
            old_axis=entry.profile.sample_axes[0].values
            new_axis=restored.sample_axes[0].values
            a=int(round((delay-old_axis[0])/.05))
            b=int(round((delay-new_axis[0])/.05))
            np.testing.assert_array_equal(restored.amplitudes[b:b+4,j],entry.profile.amplitudes[a:a+4,original]*(2 if filtered else 1))
            np.testing.assert_allclose(new_axis[b:b+4], old_axis[a:a+4])
        assert restored.record_ids.tolist()==list(range(1,len(positions)+1))
    assert source.read_bytes()==before


def test_variable_delay_cut_cancel_does_not_publish(tmp_path):
    from echodzpro.projects.cut_export import export_segments
    from echodzpro.readers.io import CancellationToken,Cancelled
    source=fixture(tmp_path/'original.seg'); before=source.read_bytes()
    entry=import_extended(source).project.entries[0]
    directory=tmp_path/'cuts'; directory.mkdir()
    token=CancellationToken()
    with pytest.raises(Cancelled):
        export_segments(entry,(1,),directory,suffix='.sgy',token=token,progress=lambda *_:token.cancel())
    assert list(directory.iterdir())==[] and source.read_bytes()==before


def test_variable_delay_cut_remaps_pickings_to_output_traces(tmp_path):
    from echodzpro.projects.cut_export import export_segments
    from echodzpro.picking import Pick
    from echodzpro.picking.files import load_picking
    source=fixture(tmp_path/'original.seg')
    entry=import_extended(source).project.entries[0]
    catalog=entry.catalog.edit(1,[(entry.profile.key_at(j),Pick(float(entry.profile.segy_delays_ms[j]))) for j in (1,2)])
    entry=replace(entry,catalog=catalog)
    directory=tmp_path/'cuts'; directory.mkdir()
    outputs=export_segments(entry,(2,),directory,suffix='.sgy')
    for output, expected in zip(outputs,([0.], [3.])):
        restored=read_extended(output)
        picks=load_picking(restored,output.with_suffix('.epick')).get(1).picks
        assert [p.value for p in picks.values()]==expected


def test_variable_delay_cut_rejects_lossy_original_float_conversion(tmp_path):
    import struct
    from echodzpro.projects.cut_export import export_segments
    source=tmp_path/'int32.seg'
    data=bytearray(3600)
    struct.pack_into('>HHH',data,3216,50,0,4)
    struct.pack_into('>H',data,3224,2)
    for delay in (0,1):
        h=bytearray(240); struct.pack_into('>h',h,108,delay); struct.pack_into('>HH',h,114,4,50)
        data.extend(h); data.extend(struct.pack('>4i',16777217,1,2,3))
    source.write_bytes(data); before=source.read_bytes()
    entry=import_extended(source).project.entries[0]
    directory=tmp_path/'cuts'; directory.mkdir()
    with pytest.raises(ValueError,match='represented exactly'):
        export_segments(entry,(1,),directory,suffix='.sgy')
    assert list(directory.iterdir())==[] and source.read_bytes()==before


def test_cut_after_baked_processing_is_labeled_processed(tmp_path):
    import struct
    from echodzpro.projects.cut import apply_cut
    from echodzpro.projects.cut_export import export_segments
    source=fixture(tmp_path/'original.seg')
    raw=bytearray(source.read_bytes())
    for j in range(3):
        struct.pack_into('>4h',raw,3600+j*248+240,1,2,3,4)
    source.write_bytes(raw)
    project=import_extended(source).project
    entry=project.entries[0]
    project.processing_history().apply(lambda stack:stack.add('Gain',2))
    apply_cut(project,entry.id,0,2,filtered=True)
    entry=project.entries[0]
    assert project._cuts[entry.id]['stages'][0]['baked'] is not None
    directory=tmp_path/'cuts'; directory.mkdir()
    outputs=export_segments(entry,(1,),directory,suffix='.sgy',previous_processing=True)
    for output in outputs:
        assert 'PROCESSED; FILTER RECIPE NOT EMBEDDED' in output.read_bytes()[:3200].decode('cp500')
        np.testing.assert_array_equal(read_extended(output).amplitudes[read_extended(output).valid_mask],[2,4,6,8])
