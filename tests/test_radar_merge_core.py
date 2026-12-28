from dataclasses import replace
import numpy as np
import pytest
from echodzpro.projects.radar_merge import merge_radar, read_merge_provenance
from echodzpro.readers.rsd_project import import_recording


def test_gpr_merge_roundtrip_and_missing_samples(tmp_path):
    source=tmp_path/'radar.txt'
    source.write_bytes(b'TRAZA T180025.00 S3435.69895 W07021.55442 Z3199.5 0x000000010000000200000003\n'
                       b'TRAZA T180027.00 S3435.69894 W07021.55441 Z3199.5 0xFFFFFFFE00000004\n')
    entry=import_recording(source,dat_options={'samples':3,'dt_ns':12.5}).project.entries[0]
    other=replace(entry,id='second')
    path, provenance=merge_radar([entry,other],[(0,2),(0,2)],tmp_path/'merged.sgy')
    q=import_recording(path).project.entries[0].profile
    np.testing.assert_array_equal(q.valid_mask,np.tile(entry.profile.valid_mask,2))
    np.testing.assert_array_equal(q.amplitudes[q.valid_mask],np.tile(entry.profile.amplitudes,2)[q.valid_mask])
    assert len(provenance)==2
    assert read_merge_provenance(path)==provenance
    with pytest.raises(ValueError): merge_radar([entry,other],[(0,2),(0,2)],path)
    from echodzpro.readers.io import SourceChanged
    source.write_bytes(source.read_bytes()+b'changed')
    with pytest.raises(SourceChanged):
        merge_radar([entry,other],[(0,2),(0,2)],tmp_path/'changed.sgy')
    assert not (tmp_path/'changed.sgy').exists()


def test_real_gpr_merge(tmp_path):
    import os
    from pathlib import Path
    source=os.environ.get('ECHODZPRO_GPR_TXT')
    if not source: pytest.skip('Real GPR not configured')
    path=Path(source); before=path.read_bytes()
    entry=import_recording(path, dat_options={'samples':1024,'dt_ns':12.5}).project.entries[0]
    other=replace(entry,id='second')
    result,provenance=merge_radar([entry,other],[(0,20),(20,40)],tmp_path/'merged.sgy')
    q=import_recording(result).project.entries[0].profile
    np.testing.assert_array_equal(q.valid_mask,entry.profile.valid_mask[:,:40])
    assert read_merge_provenance(result)==provenance
    assert path.read_bytes()==before


def test_real_gpr_separate_products_merge(tmp_path):
    import os
    from pathlib import Path
    from echodzpro.radar_products import export_radar
    source=os.environ.get('ECHODZPRO_GPR_TXT')
    if not source: pytest.skip('Real GPR not configured')
    path=Path(source); before=path.read_bytes()
    entry=import_recording(path,dat_options={'samples':1024,'dt_ns':12.5}).project.entries[0]
    pieces=[]
    for i,(start,stop) in enumerate(((0,20),(20,40))):
        part=tmp_path/f'part{i}.sgy'
        export_radar(entry.profile.take_traces(range(start,stop)),part)
        pieces.append(import_recording(part).project.entries[0])
    result,provenance=merge_radar(pieces,[(0,20),(0,20)],tmp_path/'joined.sgy')
    q=import_recording(result).project.entries[0].profile
    expected=entry.profile
    np.testing.assert_array_equal(q.valid_mask,expected.valid_mask[:,:40])
    np.testing.assert_array_equal(q.amplitudes[q.valid_mask],expected.amplitudes[:,:40][q.valid_mask])
    assert provenance[0]['sha256'] != provenance[1]['sha256']
    assert path.read_bytes()==before


def test_real_airborne_reflex_same_companion(tmp_path):
    import os
    from pathlib import Path
    name=os.environ.get('ECHODZPRO_AIR_REFLEX')
    if not name: pytest.skip('Real Reflex radar not configured')
    path=Path(name)
    entry=import_recording(path).project.entries[0]
    p=entry.profile
    assert p.trace_headers is not None
    output,provenance=merge_radar([entry,replace(entry,id='second')],[(0,10),(10,20)],tmp_path/'air.sgy')
    q=import_recording(output).project.entries[0].profile
    assert q.trace_headers==p.trace_headers[:20*154]
    assert q.companion_sha256 is None
    assert q.trace_header_sources==(p.companion_sha256,)*20
    assert all(r['companion_sha256']==p.companion_sha256 for r in provenance)


def test_real_airborne_distinct_companions_and_project_reopen(tmp_path):
    import os
    from pathlib import Path
    from echodzpro.projects import save_project
    from echodzpro.readers.rsd_project import reopen_rsd
    folder=os.environ.get('ECHODZPRO_AIR_REFLEX_DIR')
    if not folder: pytest.skip('Real Reflex radar directory not configured')
    a,b=[import_recording(Path(folder)/name).project.entries[0] for name in
         ('Cipre_T08_162732.00T','Cipre_T09_162732_163232.00T')]
    assert a.profile.companion_sha256 != b.profile.companion_sha256
    out,prov=merge_radar([a,b],[(0,10),(0,10)],tmp_path/'air.sgy')
    entry=import_recording(out).project.entries[0]; q=entry.profile
    assert q.trace_headers==a.profile.trace_headers[:1540]+b.profile.trace_headers[:1540]
    assert q.trace_header_sources==(a.profile.companion_sha256,)*10+(b.profile.companion_sha256,)*10
    assert q.take_traces([0, 10]).trace_header_sources==(a.profile.companion_sha256,b.profile.companion_sha256)
    project=import_recording(out).project
    saved=save_project(project,tmp_path/'merged.echo')
    restored=reopen_rsd(saved,mixed=True).project.entries[0].profile
    assert restored.trace_header_sources==q.trace_header_sources
    assert restored.trace_headers==q.trace_headers
    second,_=merge_radar([entry,replace(entry,id='second')],[(0,10),(10,20)],tmp_path/'again.sgy')
    assert import_recording(second).project.entries[0].profile.trace_header_sources==q.trace_header_sources
