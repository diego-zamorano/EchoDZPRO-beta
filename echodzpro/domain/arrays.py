"""In-memory immutable numeric snapshots. Block/memmap storage is a later milestone."""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True, slots=True, eq=False, init=False)
class FrozenArray:
    _data: bytes
    _dtype: np.dtype
    _shape: tuple[int, ...]

    def __init__(self, values, *, ndim: int, kinds: str):
        if np.ma.isMaskedArray(values):
            raise TypeError("Pass values and validity separately; masked arrays are ambiguous.")
        a = np.asarray(values)
        if a.ndim != ndim or a.dtype.kind not in kinds:
            raise ValueError(f"Expected {ndim}D numeric array with dtype kind in {kinds!r}.")
        object.__setattr__(self, "_data", a.tobytes(order="C"))
        object.__setattr__(self, "_dtype", a.dtype)
        object.__setattr__(self, "_shape", a.shape)

    @property
    def values(self) -> np.ndarray:
        # New array header on every access; bytes backing cannot be made writable.
        return np.frombuffer(self._data, dtype=self._dtype).reshape(self._shape)

    @property
    def shape(self) -> tuple[int, ...]:
        return self._shape
