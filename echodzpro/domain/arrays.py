"""Immutable numeric snapshots backed by bytes or a private disk mapping."""
import mmap
import shutil
import tempfile
from dataclasses import dataclass
import numpy as np


def _check_cache_space(directory, required):
    """Check each allocation; free space may change while a job is running."""
    margin=64*1024**2
    available=shutil.disk_usage(directory).free
    if available < required+margin:
        raise OSError(f"Insufficient temporary disk space: need approximately "
                      f"{(required+margin)/1024**2:.1f} MiB including reserve; "
                      f"{available/1024**2:.1f} MiB available.")


@dataclass(frozen=True, slots=True, eq=False, init=False)
class FrozenArray:
    _data: bytes | mmap.mmap
    _dtype: np.dtype
    _shape: tuple[int, ...]
    _order: str

    def __init__(self, values, *, ndim: int, kinds: str, directory=None, block_bytes=8 * 1024**2, check=None):
        if np.ma.isMaskedArray(values):
            raise TypeError("Pass values and validity separately; masked arrays are ambiguous.")
        a = np.asarray(values)
        if a.ndim != ndim or a.dtype.kind not in kinds:
            raise ValueError(f"Expected {ndim}D numeric array with dtype kind in {kinds!r}.")
        order = "F" if directory is not None and a.flags.f_contiguous else "C"
        if directory is None or not a.size:
            backing = a.tobytes(order="C")
        else:
            if block_bytes < a.itemsize:
                raise ValueError("Snapshot block budget cannot hold one sample.")
            _check_cache_space(directory,a.nbytes)
            with tempfile.TemporaryFile(dir=directory) as file:
                with np.nditer(a, flags=["external_loop", "buffered"], order=order,
                               buffersize=block_bytes // a.itemsize) as blocks:
                    for block in blocks:
                        # nditer may return an unbuffered contiguous span.
                        limit = block_bytes // a.itemsize
                        for start in range(0, block.size, limit):
                            if check is not None:
                                check()
                            file.write(block[start:start + limit].tobytes())
                file.flush()
                backing = mmap.mmap(file.fileno(), a.nbytes, access=mmap.ACCESS_READ)
        object.__setattr__(self, "_data", backing)
        object.__setattr__(self, "_dtype", a.dtype)
        object.__setattr__(self, "_shape", a.shape)
        object.__setattr__(self, "_order", order)

    @property
    def values(self) -> np.ndarray:
        # Each view keeps the immutable bytes or read-only mapping alive.
        return np.frombuffer(self._data, dtype=self._dtype).reshape(self._shape, order=self._order)

    @property
    def resident_bytes(self):
        """Bytes owned on the Python heap, excluding mapped pages."""
        return len(self._data) if isinstance(self._data, bytes) else 0

    @property
    def shape(self) -> tuple[int, ...]:
        return self._shape


def decode_grid(shape, dtype, directory=None):
    """Allocate a trace-major working grid with automatic temporary-file cleanup."""
    if directory is None:
        return np.empty(shape, dtype=dtype, order="F")
    dtype = np.dtype(dtype)
    size = int(shape[0]) * int(shape[1]) * dtype.itemsize
    # Input grids are followed by immutable data/mask snapshots; reserve for
    # those before allocating the first map and recheck every later snapshot.
    _check_cache_space(directory,3*size)
    with tempfile.TemporaryFile(dir=directory) as file:
        file.truncate(size)
        mapping = mmap.mmap(file.fileno(), size, access=mmap.ACCESS_WRITE)
    return np.frombuffer(mapping, dtype=dtype).reshape(shape, order="F")


def grid_snapshots(samples, valid, directory, block_bytes, check=None):
    if directory is None:
        return samples, valid
    block_bytes = min(block_bytes, 8 * 1024**2)
    # Each reader rejects nonfinite amplitudes. An explicit mask may still
    # describe missing input samples in EchoDZPRO SEG-Y.
    if valid is None:
        valid = np.broadcast_to(True, samples.shape)
    return (
        FrozenArray(samples, ndim=2, kinds="iuf", directory=directory, block_bytes=block_bytes, check=check),
        FrozenArray(valid, ndim=2, kinds="b", directory=directory, block_bytes=block_bytes, check=check),
    )
