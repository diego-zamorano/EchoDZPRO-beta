import os
from pathlib import Path
import pytest
from echodzpro.projects.rsd_merge import merge_segments
from echodzpro.projects.rsd_cut_experimental import export_interval
from echodzpro.readers.rsd import index_rsd
from test_rsd_index import head, record


def test_segments_merge_without_changing_records(tmp_path):
    a=tmp_path/'a.rsd'; b=tmp_path/'b.rsd'; out=tmp_path/'merged.rsd'
    x=record(tick=100); y=record(tick=200)
    a.write_bytes(head()+x); b.write_bytes(head()+y)
    merge_segments([a,b],out)
    assert out.read_bytes()==head()+x+y
    assert a.read_bytes()==head()+x and b.read_bytes()==head()+y
    with pytest.raises(FileExistsError): merge_segments([a,b],out)
    with pytest.raises(ValueError,match='overlap'): merge_segments([b,a],tmp_path/'bad.rsd')


def test_different_headers_are_rejected(tmp_path):
    a=tmp_path/'a.rsd'; b=tmp_path/'b.rsd'
    h=bytearray(head()); h[-1] ^= 1
    a.write_bytes(head()+record(tick=1)); b.write_bytes(bytes(h)+record(tick=2))
    with pytest.raises(ValueError,match='headers differ'):
        merge_segments([a,b],tmp_path/'out.rsd')


def test_real_segments(tmp_path):
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name: pytest.skip('Real RSD not configured')
    source=Path(name); index=index_rsd(source); times=index.records['time_raw']
    assert (times>=0).all()
    lo=int(times.min()); mid=lo+1000; hi=lo+2000
    a=tmp_path/'a.rsd'; b=tmp_path/'b.rsd'; output=tmp_path/'out.rsd'
    export_interval(source,a,lo,mid); export_interval(source,b,mid,hi)
    merge_segments([a,b],output)
    merged=index_rsd(output); expected=index.records[(times>=lo)&(times<hi)]
    assert merged.records['time_raw'].tolist()==expected['time_raw'].tolist()
    assert index_rsd(source).source_sha256==index.source_sha256
