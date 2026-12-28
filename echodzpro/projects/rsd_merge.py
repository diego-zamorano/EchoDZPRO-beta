"""Merge non-overlapping RSD segments with byte-identical acquisition headers."""
import hashlib
import os
from pathlib import Path
import tempfile
import numpy as np
from echodzpro.readers.io import ByteSource, CancellationToken, SourceChanged
from echodzpro.readers.rsd import HEADER_BYTES, index_rsd


def merge_segments(paths, destination, *, token=None):
    """Merge ordered segments of the same acquisition; never rewrite times.

    Identical headers are a necessary compatibility condition, not proof of
    Garmin interoperability. Different epochs and overlapping clocks are rejected.
    """
    token = token or CancellationToken()
    paths = tuple(Path(p).resolve(strict=True) for p in paths)
    if len(paths) < 2 or len(set(paths)) != len(paths):
        raise ValueError('Select at least two distinct RSD segments.')
    dest = Path(destination).absolute()
    if dest.exists():
        raise FileExistsError(dest)
    sources = [ByteSource(p) for p in paths]
    indices = [index_rsd(source, token=token) for source in sources]
    headers = [source.read(0, HEADER_BYTES, token=token) for source in sources]
    if any(header != headers[0] for header in headers[1:]):
        raise ValueError('RSD headers differ; only segments of the same acquisition can be joined.')
    previous = None
    for ix in indices:
        times = ix.records['time_raw']
        if not len(times) or np.any(times < 0) or np.any(np.diff(times) < 0):
            raise ValueError('RSD contains missing or unordered acquisition times.')
        if previous is not None and int(times[0]) <= previous:
            raise ValueError('RSD time ranges overlap or are not in order.')
        previous = int(times[-1])
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix='.rsd-merge-', dir=dest.parent) as tmp:
        pending = Path(tmp) / 'merged.rsd'
        with pending.open('xb') as out:
            out.write(headers[0]); digest.update(headers[0])
            for source in sources:
                pos = HEADER_BYTES
                while pos < source.size:
                    token.check()
                    block = source.read(pos, min(source.limits.block_bytes, source.size-pos), token=token)
                    out.write(block); digest.update(block); pos += len(block)
            out.flush(); os.fsync(out.fileno())
        merged = index_rsd(pending, token=token)
        if merged.source_sha256 != digest.hexdigest():
            raise ValueError('Merged RSD verification failed.')
        for key in ('length','channel','beam','samples','time_raw','payload_bytes','status'):
            if not np.array_equal(merged.records[key], np.concatenate([ix.records[key] for ix in indices])):
                raise ValueError('Merged RSD records do not match the sources.')
        for source, ix in zip(sources, indices):
            if source.sha256(token=token) != ix.source_sha256:
                raise SourceChanged('An RSD source changed during export.')
        token.check()
        os.link(pending, dest)
    return dest
