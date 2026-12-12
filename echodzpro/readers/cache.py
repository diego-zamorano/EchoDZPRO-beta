"""Content-addressed raw-source cache, atomic publication and bounded disk use."""
from contextlib import contextmanager, closing
from pathlib import Path
import hashlib
import os
import re
import shutil
import tempfile
from .io import ByteSource, Limits, CancellationToken, BudgetExceeded, InvalidRecording, SourceChanged, ReaderError, report


class CacheBusy(ReaderError): pass
class CacheCorrupt(ReaderError): pass


class SourceCache:
    """Dedicated trusted directory. No eviction and no writes to acquisition files.

    All cache writers must use this API; an interrupted process can leave a lock
    and partial file, which require manual recovery after confirming it is dead.
    Cache limit is logical file bytes, not filesystem allocation or total RSS.
    """
    def __init__(self, root, limits=Limits()):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.limits = limits

    @contextmanager
    def _locked(self):
        lock = self.root / '.writer.lock'
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise CacheBusy('Cache is locked; another writer or interrupted operation may exist.') from exc
        try:
            os.close(fd)
            yield
        finally:
            lock.unlink()

    def _entry(self, digest):
        if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError('Expected lowercase SHA-256 digest.')
        path = self.root / (digest + '.blob')
        if path.is_symlink():
            raise CacheCorrupt('Cache entry is a symbolic link.')
        return path

    def _used(self):
        total = 0
        for path in self.root.iterdir():
            if path.name == '.writer.lock':
                continue
            if path.is_symlink() or not path.is_file():
                raise CacheCorrupt('Cache directory contains an unsafe entry.')
            total += path.stat().st_size
        return total

    def _open_verified(self, digest, token):
        path = self._entry(digest)
        try:
            source = ByteSource(path, self.limits)
            if source.sha256(token=token) != digest:
                raise CacheCorrupt('Cache entry content does not match its identity.')
        except (OSError, InvalidRecording, SourceChanged) as exc:
            raise CacheCorrupt('Invalid cache entry.') from exc
        return source

    def open_verified(self, digest, *, token=None):
        return self._open_verified(digest, token or CancellationToken())

    def store(self, source, *, token=None, progress=None):
        """Snapshot a source; report bytes for hashing then copying (0..2*size).

        Duplicate hits report completion after verifying the cached bytes.
        Cancelled/failed copies leave no published or partial new entry.
        """
        token = token or CancellationToken()
        # Enforce the cache's block budget even if caller uses a larger source budget.
        original = source
        source = ByteSource(original.path, self.limits)
        if original._stamp != source._stamp:
            raise SourceChanged('Source changed before cache operation.')
        if source.path.is_relative_to(self.root):
            raise ValueError('Do not use cache entries as acquisition sources.')
        total = source.size * 2
        digest = source.sha256(token=token, progress=lambda n, _: report(token, progress, n, total))
        with self._locked():
            token.check()
            dest = self._entry(digest)
            if dest.exists():
                verified = self._open_verified(digest, token)
                report(token, progress, total, total)
                return verified
            if self._used() + source.size > self.limits.cache_bytes:
                raise BudgetExceeded('Cache quota exceeded; choose a larger quota or clear unused entries.')
            if shutil.disk_usage(self.root).free < source.size + self.limits.reserve_bytes:
                raise BudgetExceeded('Insufficient free disk space for cache and reserve.')
            temp = None
            try:
                h = hashlib.sha256()
                with tempfile.NamedTemporaryFile(mode='wb', buffering=0, prefix='.copy-', suffix='.part', dir=self.root, delete=False) as handle:
                    temp = Path(handle.name)
                    done = 0
                    with closing(source.blocks(token=token)) as blocks:
                        for block in blocks:
                            if handle.write(block) != len(block):
                                raise OSError('Short cache write.')
                            h.update(block)
                            done += len(block)
                            del block
                            report(token, progress, source.size + done, total)
                    handle.flush()
                    os.fsync(handle.fileno())
                if done != source.size or h.hexdigest() != digest:
                    raise SourceChanged('Source content changed between hash and copy.')
                token.check()
                os.replace(temp, dest)
                temp = None
                return ByteSource(dest, self.limits)
            finally:
                if temp is not None:
                    temp.unlink(missing_ok=True)
