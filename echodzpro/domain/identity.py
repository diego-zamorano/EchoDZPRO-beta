"""Stable, content-addressed identity, independent of path and displayed order."""
from dataclasses import dataclass
import hashlib
import operator
from pathlib import Path
import re
import numpy as np


def text(value, label):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"{label} must be a nonempty string without surrounding whitespace.")
    return value


def index(value, label="Record ID"):
    if isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{label} must be an integer, not bool.")
    try:
        result = operator.index(value)
    except TypeError as exc:
        raise TypeError(f"{label} must be an integer.") from exc
    if not 0 <= result <= np.iinfo(np.int64).max:
        raise ValueError(f"{label} is outside the nonnegative int64 range.")
    return result


@dataclass(frozen=True, slots=True)
class SourceIdentity:
    sha256: str
    stream: str

    def __post_init__(self):
        if not isinstance(self.sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise ValueError("Source SHA-256 must contain exactly 64 lowercase hexadecimal digits.")
        text(self.stream, "Source stream")

    @classmethod
    def from_file(cls, path, *, stream: str):
        with Path(path).open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        return cls(digest, stream)


@dataclass(frozen=True, slots=True)
class TraceKey:
    source: SourceIdentity
    record: int

    def __post_init__(self):
        if not isinstance(self.source, SourceIdentity):
            raise TypeError("A TraceKey requires SourceIdentity.")
        object.__setattr__(self, "record", index(self.record))
