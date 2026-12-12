"""Bounded, read-only file access. No scientific format decoding here."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
from contextlib import closing
import mmap
import os
import stat
from threading import Event
import numpy as np
from echodzpro.domain.identity import index


class ReaderError(Exception):
    """Base for expected ingestion failures."""


class InvalidRecording(ReaderError): pass
class UnsupportedFormat(ReaderError): pass
class SourceChanged(ReaderError): pass
class BudgetExceeded(ReaderError): pass
class Cancelled(ReaderError): pass


class CancellationToken:
    def __init__(self):
        self._event = Event()

    def cancel(self):
        self._event.set()

    def check(self):
        if self._event.is_set():
            raise Cancelled('Operation cancelled.')


def report(token, progress, done, total):
    token.check()
    if progress is not None:
        progress(done, total)
    token.check()


@dataclass(frozen=True, slots=True)
class Limits:
    block_bytes: int = 4 * 1024**2
    cache_bytes: int = 8 * 1024**3
    reserve_bytes: int = 256 * 1024**2

    def __post_init__(self):
        for name in ('block_bytes', 'cache_bytes', 'reserve_bytes'):
            object.__setattr__(self, name, index(getattr(self, name), name))
        if not self.block_bytes:
            raise ValueError('Block budget must be positive.')


_WINDOWS = os.name == "nt"


def stamp(s):
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


class ByteSource:
    """Read one file without mutation; a changed file invalidates this source.

    Stat checks are not protection against hostile concurrent writers. A source
    must remain unchanged while in use. No mapped view escapes a read call.
    """
    def __init__(self, path, limits=Limits()):
        self.path = Path(path).resolve(strict=True)
        self.limits = limits
        s = self.path.stat()
        if not stat.S_ISREG(s.st_mode):
            raise InvalidRecording('Source must be a regular file.')
        if not s.st_size:
            raise InvalidRecording('Empty recording.')
        self._stamp = stamp(s)
        self.size = s.st_size
        # Keep independent baselines: stat(path) and fstat(fd) can expose
        # different identities or timestamp precision on Windows.
        with self.path.open('rb', buffering=0) as handle:
            fd_stat = os.fstat(handle.fileno())
            if not stat.S_ISREG(fd_stat.st_mode) or fd_stat.st_size != self.size:
                raise SourceChanged('Source changed during opening.')
            self._fd_stamp = stamp(fd_stat)
            self._verify(handle)

    def _verify(self, handle):
        try:
            current = stamp(self.path.stat())
            fd = stamp(os.fstat(handle.fileno()))
        except OSError as exc:
            raise SourceChanged('Source unavailable.') from exc
        if current != self._stamp or fd != self._fd_stamp:
            raise SourceChanged('Source changed since opening.')
        # POSIX exposes the same device/inode through both interfaces.
        # Windows may not: compare like with like above, never disable
        # path or descriptor change detection.
        if not _WINDOWS and current != fd:
            raise SourceChanged('Source path and handle do not match.')

    def _range(self, offset, count):
        offset, count = index(offset, 'Offset'), index(count, 'Byte count')
        if offset > self.size or count > self.size - offset:
            raise InvalidRecording('Read exceeds source bounds.')
        if count > self.limits.block_bytes:
            raise BudgetExceeded('Read exceeds per-block byte budget.')
        return offset, count

    def read(self, offset, count, *, mapped=False, token=None):
        token = token or CancellationToken()
        offset, count = self._range(offset, count)
        token.check()
        with self.path.open('rb', buffering=0) as handle:
            self._verify(handle)
            if mapped and count:
                base = offset - offset % mmap.ALLOCATIONGRANULARITY
                delta = offset - base
                with mmap.mmap(handle.fileno(), delta + count, access=mmap.ACCESS_READ, offset=base) as region:
                    data = region[delta:delta + count]
            else:
                handle.seek(offset)
                data = handle.read(count)
            self._verify(handle)
        if len(data) != count:
            raise InvalidRecording('Short read.')
        token.check()
        return data

    def blocks(self, *, offset=0, count=None, token=None, progress=None):
        token = token or CancellationToken()
        offset = index(offset, 'Offset')
        count = self.size - offset if count is None else index(count, 'Byte count')
        if offset > self.size or count < 0 or count > self.size - offset:
            raise InvalidRecording('Block range exceeds source bounds.')
        report(token, progress, 0, count)
        done = 0
        # Keep one descriptor for sequential I/O and close on exhaustion/error.
        with self.path.open('rb', buffering=0) as handle:
            self._verify(handle)
            handle.seek(offset)
            while done < count:
                token.check()
                n = min(self.limits.block_bytes, count - done)
                data = handle.read(n)
                self._verify(handle)
                if len(data) != n:
                    raise InvalidRecording('Short read.')
                done += n
                report(token, progress, done, count)
                self._verify(handle)
                yield data
                del data
            token.check()
            self._verify(handle)

    def sha256(self, *, token=None, progress=None):
        h = hashlib.sha256()
        with closing(self.blocks(token=token, progress=progress)) as blocks:
            for block in blocks:
                h.update(block)
                del block
        return h.hexdigest()


class FlatArraySource:
    """Explicit contiguous array payload. No format/shape/endian inference.

    Windows of the flattened payload are immutable snapshots, not live maps.
    A later decoder can use this for contiguous payloads or cache arrays.
    """
    def __init__(self, source, *, dtype, shape, offset=0, order='C'):
        import math
        self.source = source
        self.dtype = np.dtype(dtype)
        if self.dtype.kind not in 'iufb' or self.dtype.hasobject:
            raise ValueError('Only plain real numeric or Boolean arrays are supported.')
        self.shape = tuple(index(n, 'Dimension') for n in shape)
        if not self.shape or not all(self.shape) or order not in ('C', 'F'):
            raise ValueError('Positive dimensions and C/F order required.')
        self.order = order
        self.offset = index(offset, 'Offset')
        self.size = math.prod(self.shape)
        if self.offset + self.size * self.dtype.itemsize != source.size:
            raise InvalidRecording('Declared contiguous payload does not match file size.')

    def read(self, start, count, *, mapped=True, token=None):
        start, count = index(start, 'Array index'), index(count, 'Element count')
        if start > self.size or count > self.size - start:
            raise InvalidRecording('Array window out of bounds.')
        raw = self.source.read(self.offset + start*self.dtype.itemsize, count*self.dtype.itemsize, mapped=mapped, token=token)
        return np.frombuffer(raw, dtype=self.dtype)

    def blocks(self, *, mapped=True, token=None, progress=None):
        """Yield (flat offset, immutable array), in explicitly declared storage order."""
        token = token or CancellationToken()
        nmax = self.source.limits.block_bytes // self.dtype.itemsize
        if not nmax:
            raise BudgetExceeded('Block budget cannot hold one element.')
        report(token, progress, 0, self.size)
        for start in range(0, self.size, nmax):
            block = self.read(start, min(nmax, self.size-start), mapped=mapped, token=token)
            report(token, progress, start+len(block), self.size)
            yield start, block
            del block
        token.check()
