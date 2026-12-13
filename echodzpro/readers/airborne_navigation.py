"""Explicit, trace-aligned airborne navigation tables."""
import csv
from dataclasses import dataclass, field
from pathlib import Path
import numpy as np

from echodzpro.domain import NativeCoordinates, Profile
from echodzpro.domain.profile import AIRBORNE_BIN_STREAMS
from .io import ByteSource, CancellationToken, InvalidRecording, SourceChanged


@dataclass(frozen=True, slots=True, eq=False, repr=False)
class PendingAirborneNavigation:
    original: Profile
    coordinates: NativeCoordinates
    sha256: str
    token: CancellationToken
    updated: Profile = field(init=False)

    def __post_init__(self):
        self.token.check()
        updated = self.original.with_airborne_navigation(self.coordinates, self.sha256)
        self.token.check()
        object.__setattr__(self, "updated", updated)


def prepare_airborne_navigation(profile, path, *, token=None):
    """Prepare a trace-matched CSV from a profile snapshot, without a project."""
    token = token or CancellationToken()
    token.check()
    if not isinstance(profile, Profile) or profile.source.stream not in AIRBORNE_BIN_STREAMS:
        raise ValueError("Navigation attachment requires an airborne BIN profile.")
    if profile.coordinates is not None:
        raise ValueError("Airborne profile already has navigation.")
    count = profile.shape[1]
    if not np.array_equal(profile.record_ids, np.arange(1, count + 1)):
        raise ValueError("Navigation attachment requires the original trace order.")
    coordinates, digest = read_navigation(path, count, token=token)
    return PendingAirborneNavigation(profile, coordinates, digest, token)


def read_navigation(path, trace_count, *, token=None):
    """Read Easting, Northing, elevation and one-based trace ID.

    Selection of a table does not establish its physical correspondence with
    a recording. The caller must obtain that confirmation from the operator.
    Horizontal and vertical references remain unassigned.
    """
    token = token or CancellationToken()
    if type(trace_count) is not int or trace_count < 1:
        raise ValueError("Expected a positive trace count.")
    path = Path(path)
    byte_source = ByteSource(path)
    before = byte_source.sha256(token=token)
    xyz = np.empty((trace_count,3),dtype=np.float64)
    count = 0
    with path.open("r",encoding="utf-8-sig",newline="") as source:
        for count, row in enumerate(csv.reader(source),1):
            token.check()
            if count > trace_count or len(row) != 4 or row[3].strip() != str(count):
                raise InvalidRecording(f"Expected E,N,Z and sequential trace number at row {count}.")
            try:
                xyz[count-1] = [float(value) for value in row[:3]]
            except ValueError as exc:
                raise InvalidRecording(f"Invalid navigation value at row {count}.") from exc
    if count != trace_count or not np.isfinite(xyz).all():
        raise InvalidRecording("Navigation must contain one finite coordinate per trace.")
    after = byte_source.sha256(token=token)
    if before != after:
        raise SourceChanged("Navigation table changed while reading.")
    token.check()
    return NativeCoordinates(xyz[:,0],xyz[:,1],x_unit="m",y_unit="m",
                             z=xyz[:,2],z_unit="m"), before
