"""Independent binary-header and round-trip checks for the fixed seismic subset."""
import struct
import numpy as np
import pytest
from echodzpro.domain import Axis,NativeCoordinates,Profile,SourceIdentity
from echodzpro.segy_export import export_segy,rev1_sampling_compatible,rev2_sampling_compatible
from echodzpro.readers.seismic_extended import read_extended


def sample():
    data=np.arange(60,dtype=np.float32).reshape(20,3)
    mask=np.ones(data.shape,dtype=bool);mask[:,1]=False
    return Profile(source=SourceIdentity('c'*64,'bubbles:txt'),modality='Seismics',
                   amplitudes=data,valid_mask=mask,record_ids=[1,2,3],amplitude_unit='count',
                   sample_axes=[Axis('two_way_time',np.arange(20)*1000./96000.,'ms')],
                   coordinates=NativeCoordinates([-72.1,np.nan,-72.2],[-40.1,np.nan,-40.2],
                                                 x_unit='deg',y_unit='deg',crs='EPSG:4326'))


def test_fractional_interval_rev2_header_and_roundtrip(tmp_path):
    p=sample();assert not rev1_sampling_compatible(p) and rev2_sampling_compatible(p)
    out=tmp_path/'fractional.sgy'
    export_segy(p,out,revision=2)
    with out.open('rb') as f:
        f.seek(3200);header=f.read(400)
    assert header[300:302]==b'\x02\x01' and header[96:100]==b'\x01\x02\x03\x04'
    assert struct.unpack_from('>I',header,68)[0]==20
    assert struct.unpack_from('>d',header,72)[0]==pytest.approx(1e6/96000.,rel=1e-12)
    assert struct.unpack_from('>H',header,16)[0]==0
    q=read_extended(out,cache_directory=tmp_path)
    np.testing.assert_array_equal(q.valid_mask,p.valid_mask)
    np.testing.assert_array_equal(q.amplitudes[q.valid_mask],p.amplitudes[p.valid_mask])
    np.testing.assert_allclose(q.coordinates.x,p.coordinates.x,equal_nan=True)
    np.testing.assert_allclose(q.sample_axes[0].values,p.sample_axes[0].values,rtol=1e-12,atol=1e-12)


def test_rev2_rejects_fractional_delay_and_preserves_rev1_default(tmp_path):
    p=sample()
    with pytest.raises(ValueError,match='Rev 1'):
        export_segy(p,tmp_path/'rev1.sgy')
    shifted=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,
                    valid_mask=p.valid_mask,record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,
                    sample_axes=[Axis('two_way_time',p.sample_axes[0].values+.5,'ms')])
    assert not rev2_sampling_compatible(shifted)
    with pytest.raises(ValueError):export_segy(shifted,tmp_path/'delay.sgy',revision=2)


@pytest.mark.parametrize('offset,value,fmt',[(72,float('nan'),'>d'),(68,21,'>I'),(306,1,'>H')])
def test_rejects_corrupt_extended_geometry(tmp_path,offset,value,fmt):
    from echodzpro.readers.io import UnsupportedFormat
    path=tmp_path/'bad.sgy';export_segy(sample(),path,revision=2)
    with path.open('r+b') as stream:
        stream.seek(3200+offset);stream.write(struct.pack(fmt,value))
    with pytest.raises(UnsupportedFormat):read_extended(path)


def test_real_pellaifa_fractional_sampling_roundtrip(tmp_path):
    import hashlib,os
    from pathlib import Path
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    path=os.environ.get('ECHODZPRO_TEST_PELLAIFA_FRAGMENT')
    if not path:pytest.skip('Real Pellaifa fragment not configured')
    path=Path(path)
    def sha():
        with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    original=sha()
    profile=read_bubbles_txt(path,cache_directory=tmp_path).profile.take_traces(range(4))
    assert profile.shape[0]==47040 and not rev1_sampling_compatible(profile)
    out=tmp_path/'pellaifa-four-traces.sgy'
    export_segy(profile,out,revision=2)
    restored=read_extended(out,cache_directory=tmp_path)
    np.testing.assert_array_equal(restored.amplitudes,profile.amplitudes)
    np.testing.assert_array_equal(restored.valid_mask,profile.valid_mask)
    np.testing.assert_allclose(restored.sample_axes[0].values,profile.sample_axes[0].values,rtol=1e-12,atol=1e-12)
    np.testing.assert_allclose(restored.coordinates.x,profile.coordinates.x,equal_nan=True)
    np.testing.assert_allclose(restored.coordinates.y,profile.coordinates.y,equal_nan=True)
    assert sha()==original


def test_fractional_sampling_survives_cut_and_layer_export(tmp_path):
    from echodzpro.readers.bubbles_txt import import_bubbles_txt
    from echodzpro.projects.cut_export import export_segments
    from echodzpro.layer_export import export_layer
    source=tmp_path/'fractional.txt'
    lines=['SAMPLERATE 96000']
    for j in range(4):
        lines.append(f'TRAZA S5030.{j:06d} W07310.000000 UTC12000{j} 0x'+
                     ''.join(f'{(n+j)*65536:08x}' for n in range(20)))
    source.write_text('\n'.join(lines)+'\n',encoding='ascii')
    entry=import_bubbles_txt(source).project.entries[0]
    layer=tmp_path/'layer.sgy';export_layer(entry,0,layer)
    assert layer.read_bytes()[3500:3502]==b'\x02\x01'
    restored=read_extended(layer)
    np.testing.assert_array_equal(restored.amplitudes,entry.profile.amplitudes)
    destination=tmp_path/'cuts';destination.mkdir()
    products=export_segments(entry,(2,),destination,suffix='.sgy')
    assert len(products)==2
    for path in products:
        data=read_extended(path)
        np.testing.assert_allclose(data.sample_axes[0].values,entry.profile.sample_axes[0].values,rtol=1e-12,atol=1e-12)
