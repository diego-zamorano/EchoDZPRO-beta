"""RSD integer-memory regression; retained values and masks stay immutable."""
from types import SimpleNamespace
import numpy as np
import pytest
from echodzpro.readers.traditional import channel_memory, import_memory, import_rsd
from echodzpro.readers.io import BudgetExceeded
from test_rsd_index import head,record
from test_rsd_decode import metadata

def test_large_recording_estimate():
    a=SimpleNamespace(sample_counts=(1366,2048),pulses=2315,bytes_per_sample=(2,))
    b=SimpleNamespace(sample_counts=(817,1366,2026,2048),pulses=40971,bytes_per_sample=(2,))
    order,peak,retained=import_memory([a,b])
    assert order==[b,a]
    assert 600*1024**2<peak<1024**3
    assert retained==sum(channel_memory(c)[0] for c in (a,b))
    assert 16*2048*40971+512*40971>1024**3

@pytest.mark.parametrize("width,beam",[(2,1),(3,2)])
def test_budget_boundary_and_native_padding(tmp_path,width,beam):
    from echodzpro.readers.rsd_decode import RSDRecording
    p=tmp_path/"memory.rsd"
    p.write_bytes(head()+record(20,beam,ns=64,width=width,extra=metadata())+
                  record(20,beam,ns=32,width=width,tick=1,extra=metadata()))
    c=RSDRecording(p).channels[0]
    _,peak=channel_memory(c)
    with pytest.raises(BudgetExceeded):
        import_rsd(p,max_profile_bytes=peak-1)
    q=import_rsd(p,max_profile_bytes=peak).project.entries[0].profile
    assert q.shape==(64,2)
    assert q.valid_mask[:,0].all() and q.valid_mask[:32,1].all()
    assert not q.valid_mask[32:,1].any()
    assert not q.amplitudes.flags.writeable and not q.valid_mask.flags.writeable
    assert q.amplitudes[0,0]==(256 if width==2 else 131328)
