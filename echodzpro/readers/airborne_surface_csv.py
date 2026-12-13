"""Explicit surface time picks associated with original airborne trace IDs."""
import csv
import numpy as np
from echodzpro.airborne_surface import SurfaceReference
from echodzpro.domain import Modality
from .io import ByteSource, CancellationToken, InvalidRecording, SourceChanged


def read_surface_csv(path, profile, *, token=None):
    """Read UTF-8 CSV with header trace,surface_ns; empty surface means missing."""
    if profile.modality is not Modality.AIRBORNE:
        raise ValueError("Surface references require an airborne profile.")
    token = token or CancellationToken()
    source = ByteSource(path)
    before = source.sha256(token=token)
    values = np.full(profile.shape[1],np.nan,dtype=float)
    positions = {int(record):i for i,record in enumerate(profile.record_ids)}
    seen = set()
    with source.path.open(encoding="utf-8-sig",newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            if next(reader,None) != ["trace","surface_ns"]:
                raise InvalidRecording("Expected CSV header trace,surface_ns.")
            for row in reader:
                token.check()
                row_number = reader.line_num
                if len(row)!=2 or not row[0].strip().isdigit():
                    raise InvalidRecording(f"Invalid surface CSV row {row_number}.")
                record=int(row[0])
                if record not in positions or record in seen:
                    raise InvalidRecording(f"Unknown or duplicate trace at row {row_number}.")
                seen.add(record)
                if row[1].strip():
                    try:
                        value=float(row[1])
                    except ValueError as exc:
                        raise InvalidRecording(f"Invalid time at row {row_number}.") from exc
                    if not np.isfinite(value):
                        raise InvalidRecording(f"Time must be finite or empty at row {row_number}.")
                    values[positions[record]]=value
        except csv.Error as exc:
            raise InvalidRecording(f"Malformed surface CSV at line {reader.line_num}: {exc}") from exc
    if not seen:
        raise InvalidRecording("Surface CSV contains no trace rows.")
    if source.sha256(token=token)!=before:
        raise SourceChanged("Surface CSV changed while reading.")
    return SurfaceReference([profile.key_at(i) for i in range(profile.shape[1])],values),before
