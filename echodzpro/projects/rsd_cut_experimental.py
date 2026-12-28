"""Experimental structural RSD interval copy; Garmin interoperability unverified."""
import hashlib
import os
from pathlib import Path
import tempfile
import numpy as np

from echodzpro.readers.io import ByteSource, CancellationToken, SourceChanged
from echodzpro.readers.rsd import HEADER_BYTES, KNOWN, index_rsd


def export_interval(source_path, destination, start_ms, stop_ms, *, token=None):
    """Copy all records in [start_ms, stop_ms), preserving their original bytes.

    The time units are raw RSD ticks, assumed milliseconds by the caller. Records
    with absent time make the selection ambiguous and are rejected. This checks
    our own parser only; it does not establish compatibility with Garmin.
    """
    token = token or CancellationToken()
    if not (isinstance(start_ms, int) and isinstance(stop_ms, int) and 0 <= start_ms < stop_ms):
        raise ValueError('Invalid raw time interval.')
    source = ByteSource(source_path)
    destination = Path(destination).absolute()
    if destination.exists():
        raise FileExistsError(destination)
    index = index_rsd(source, token=token)
    rows = index.records
    if np.any(rows['time_raw'] < 0):
        raise ValueError('RSD has records without time; interval is ambiguous.')
    selected = rows[(rows['time_raw'] >= start_ms) & (rows['time_raw'] < stop_ms)]
    if not np.any(selected['status'] == KNOWN):
        raise ValueError('Selected interval contains no known acoustic records.')
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='.rsd-cut-', dir=destination.parent) as tmp:
        pending = Path(tmp) / 'segment.rsd'
        with pending.open('xb') as out:
            def copy(offset, length):
                while length:
                    token.check()
                    n = min(length, source.limits.block_bytes)
                    data = source.read(int(offset), int(n), token=token)
                    out.write(data); digest.update(data)
                    offset += n; length -= n
            copy(0, HEADER_BYTES)
            for row in selected:
                copy(int(row['offset']), int(row['length']))
            out.flush(); os.fsync(out.fileno())
        check = index_rsd(pending, token=token)
        if check.source_sha256 != digest.hexdigest() or len(check.records) != len(selected):
            raise ValueError('RSD segment verification failed.')
        for key in ('length', 'channel', 'beam', 'samples', 'time_raw', 'payload_bytes', 'status'):
            if not np.array_equal(check.records[key], selected[key]):
                raise ValueError('RSD segment record verification failed.')
        if source.sha256(token=token) != index.source_sha256:
            raise SourceChanged('Source changed during export.')
        token.check()
        os.link(pending, destination)
    return destination
