"""Opt-in, metadata-only inventory of the user's Dickson RSD collection."""
import os
from pathlib import Path
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_DICKSON_DIR'),reason='Dickson directory not configured')
def test_dickson_rsd_inventory():
    from echodzpro.readers.rsd_decode import RSDRecording
    from echodzpro.readers.traditional import import_memory
    directory=Path(os.environ['ECHODZPRO_TEST_DICKSON_DIR'])
    rows=[]
    for path in sorted(directory.glob('*.RSD')):
        try:
            recording=RSDRecording(path)
            eligible=[c for c in recording.channels if c.beam in (1,2,3,4)
                      and (c.bytes_per_sample==(2,) or (c.beam in (2,3) and c.bytes_per_sample==(3,)))]
            _,peak,retained=import_memory(eligible)
            metadata=512*sum(c.pulses for c in eligible)+64*max(max(c.sample_counts) for c in eligible)
            row=(path.name,recording.index.source_sha256,len(eligible),sum(c.pulses for c in eligible),
                 round(peak/1024**2,1),round(retained/1024**2,1),round(metadata/1024**2,1))
            print('INDEX',*row,flush=True)
            rows.append(row)
        except Exception as exc:
            print('INDEX_ERROR',path.name,type(exc).__name__,str(exc),flush=True)
    print('SUMMARY files',len(rows),'unique hashes',len({row[1] for row in rows}),
          'total navigation rows',sum(row[3] for row in rows),flush=True)
    assert rows
