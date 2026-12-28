"""Fixed-length radar SEG-Y Rev 2.1 with a private, checked geometry stanza."""
import base64
import hashlib
from itertools import chain
import json
import math
from pathlib import Path
import struct
import tempfile

import numpy as np

from .domain import Axis, AxisKind, Modality, Profile, SourceIdentity
from .domain.arrays import decode_grid, grid_snapshots
from .readers.io import BudgetExceeded, ByteSource, CancellationToken, InvalidRecording, SourceChanged
from .readers.seismic_extended import _restore, _snapshot
from .segy_export import LIMIT, _geometry


MARKER = b"C01 ECHODZPRO SEG-Y REV 2.1 | RADAR SECTION"
STANZA = b"((EchoDZPRO: Radar Metadata V1))"
END_TEXT = b"((SEG: EndText))"
EXTENSION = b"SEG00001"
TEXT_BLOCK = 3200


def _text_records(lines):
    """Pack complete CRLF lines into 3200-byte extended textual records."""
    blank = b" " * 78 + b"\r\n"
    records = bytearray()
    for line in lines:
        records.extend(line.ljust(78) + b"\r\n")
    records.extend(blank * (-(len(records) // 80) % 40))
    return bytes(records)


def is_radar_segy(source):
    return source.size >= len(MARKER) and source.read(0, len(MARKER)) == MARKER


def layout(head, size):
    """Validate only the fixed radar layout emitted by this writer."""
    binary = head[3200:3600]
    if (len(binary) != 400 or not head.startswith(MARKER)
            or binary[300:302] != b"\x02\x01"
            or binary[96:100] != b"\x01\x02\x03\x04"
            or struct.unpack_from(">H", binary, 24)[0] != 6
            or struct.unpack_from(">H", binary, 302)[0] != 1
            or struct.unpack_from(">H", binary, 306)[0] != 1
            or struct.unpack_from(">i", binary, 328)[0] != 0):
        raise InvalidRecording("Unsupported EchoDZPRO radar SEG-Y layout.")
    samples, dt_us = struct.unpack_from(">Id", binary, 68)
    traces, start = struct.unpack_from(">QQ", binary, 312)
    blocks = struct.unpack_from(">h", binary, 304)[0]
    if (not 2 <= samples <= 1_000_000 or not 1 <= traces <= 2_147_483_647
            or not math.isfinite(dt_us) or dt_us <= 0 or blocks <= 0
            or start != 3600 + 3200 * blocks or start - 3600 > LIMIT
            or size != start + traces * (480 + 8 * samples)):
        raise InvalidRecording("Inconsistent radar SEG-Y geometry.")
    return samples, traces, dt_us, start


def _file_headers(samples, traces, interval, metadata, measure):
    payload = json.dumps(metadata, ensure_ascii=True, allow_nan=False,
                         separators=(",", ":")).encode("ascii")
    encoded = base64.b64encode(payload)
    payload_lines = (b"# " + encoded[i:i + 76] for i in range(0, len(encoded), 76))
    stanza = _text_records(chain((STANZA,), payload_lines))
    extended = stanza + _text_records((END_TEXT,))
    count = len(extended) // TEXT_BLOCK
    if len(extended) > LIMIT:
        raise BudgetExceeded("Radar SEG-Y metadata exceeds its size limit. Use NPZ.")
    label = "GROUND PENETRATING RADAR" if metadata["modality"] == "GPR" else "AIRBORNE RADAR"
    lines = [
        MARKER.decode("ascii"),
        "C02 " + label + " | IEEE FLOAT64 | BIG ENDIAN",
        "C03 FRACTIONAL INTERVAL IN MICROSECONDS IN BINARY AND TRACE EXTENSION",
        "C04 NODATA IS ZERO IN TRACE DATA; VALIDITY MASK IN PRIVATE STANZA",
        "C05 EXACT INSTRUMENT TIME ORIGIN AND COORDINATE CRS IN PRIVATE STANZA",
        "C06 META SHA256 " + hashlib.sha256(payload).hexdigest(),
        f"C07 FIRST INSTRUMENT SAMPLE: {metadata['t0_ns']:.15g} NS",
    ]
    binary = bytearray(400)
    struct.pack_into(">HHHHH", binary, 16, 0, 0, min(samples, 65535), 0, 6)
    struct.pack_into(">H", binary, 54, measure)
    struct.pack_into(">Id", binary, 68, samples, interval)
    struct.pack_into(">I", binary, 96, 0x01020304)
    struct.pack_into(">BBHhH", binary, 300, 2, 1, 1, count, 1)
    struct.pack_into(">QQ", binary, 312, traces, 3600 + 3200 * count)
    return b"".join(line.encode("ascii").ljust(80) for line in lines).ljust(3200) + binary + extended


def write_radar_segy(path, profile, data, valid, info, source_crs, token, progress):
    """Write a Rev 2.1 radar section from evaluated native samples."""
    samples, traces = profile.shape
    interval = info["dt_ns"] / 1000.
    xy, coordinate_scalar, units, measure, elevation_scalar = _geometry(profile, source_crs)
    coordinates = profile.coordinates
    geometry = _snapshot(coordinates, profile.trace_axes)
    if geometry["coordinates"] is not None:
        geometry["coordinates"]["crs"] = coordinates.crs or source_crs
    axis = profile.sample_axes[0]
    if not np.allclose(np.diff(axis.values), info["dt_ns"], rtol=1e-8, atol=0):
        raise ValueError("Radar SEG-Y requires uniform native time sampling. Use NPZ.")
    info.update(geometry=geometry, record_ids=profile.record_ids.tolist(),
                sample_axis={"kind": str(axis.kind), "unit": axis.unit,
                             "reference": axis.reference, "values": axis.values.tolist()})
    if profile.trace_headers is not None:
        info["reflex_headers"] = base64.b64encode(profile.trace_headers).decode("ascii")
    # Delay in ms with the SEG-Y time scalar. For finer delays the private
    # stanza has the exact time origin, also identified in the textual header.
    delay = info["t0_ns"] / 100.
    standard_delay = round(delay) if -32768 <= delay <= 32767 and math.isclose(delay, round(delay), abs_tol=1e-10) else 0
    with tempfile.TemporaryFile(dir=path.parent) as spool:
        trace_hash = hashlib.sha256()
        mask = bytearray()
        for j in range(traces):
            token.check()
            values = data[:, j]
            good = valid[:, j] & np.isfinite(values)
            mask.extend(np.packbits(good).tobytes())
            if len(mask) > LIMIT:
                raise BudgetExceeded("Radar SEG-Y validity mask exceeds its size limit. Use NPZ.")
            header = bytearray(480)
            struct.pack_into(">ii", header, 0, j + 1, j + 1)
            record = int(profile.record_ids[j])
            if 0 <= record <= 2_147_483_647:
                struct.pack_into(">i", header, 8, record)
            struct.pack_into(">h", header, 28, -1 if good.any() else 2)
            struct.pack_into(">h", header, 108, standard_delay)
            struct.pack_into(">H", header, 114, min(samples, 65535))
            if standard_delay:
                struct.pack_into(">h", header, 214, -10000)
            if xy is not None and np.isfinite(xy[j]).all():
                struct.pack_into(">hii", header, 70, -coordinate_scalar,
                                 *np.rint(xy[j] * coordinate_scalar).astype(int))
                struct.pack_into(">h", header, 88, units)
                if coordinates.z is not None and np.isfinite(coordinates.z[j]) and coordinates.z_unit == ("ft" if measure == 2 else "m"):
                    struct.pack_into(">h", header, 68, -elevation_scalar)
                    struct.pack_into(">i", header, 44, round(coordinates.z[j] * elevation_scalar))
            struct.pack_into(">I", header, 240 + 136, samples)
            struct.pack_into(">d", header, 240 + 144, interval)
            struct.pack_into(">H", header, 240 + 156, 1)
            header[-8:] = EXTENSION
            payload = np.where(good, values, 0.).astype(">f8").tobytes()
            spool.write(header)
            spool.write(payload)
            trace_hash.update(header)
            trace_hash.update(payload)
            if progress and (j % 32 == 0 or j + 1 == traces):
                progress(traces + j + 1, 2 * traces)
        info.update(valid=base64.b64encode(mask).decode("ascii"), trace_sha256=trace_hash.hexdigest())
        spool.seek(0)
        with path.open("wb") as output:
            output.write(_file_headers(samples, traces, interval, info, measure))
            while block := spool.read(1024**2):
                token.check()
                output.write(block)


def read_radar_segy(path, *, token=None, progress=None, cache_directory=None, max_profile_bytes=1024**3):
    """Reopen the explicitly marked radar product, verifying exact geometry and masks."""
    token = token or CancellationToken()
    source = ByteSource(Path(path))
    head = source.read(0, 3600, token=token)
    samples, traces, interval, start = layout(head, source.size)
    estimated = (18 * samples * traces if cache_directory is None else 0) + 2048 * traces + 24 * samples
    if estimated > max_profile_bytes:
        raise BudgetExceeded("Radar SEG-Y exceeds the remaining memory budget.")
    trace_hash, file_hash = hashlib.sha256(), hashlib.sha256(head)
    with source.path.open("rb") as file:
        source._verify(file)
        file.seek(3600)
        extended = file.read(start - 3600)
        file_hash.update(extended)
        try:
            # Counted extended headers can legally omit EndText, including
            # early builds of the EchoDZPRO radar exporter.
            last_record = extended[-TEXT_BLOCK:]
            if last_record.startswith(END_TEXT):
                if last_record.strip() != END_TEXT:
                    raise ValueError("EndText must occupy its own empty final record.")
                extended = extended[:-TEXT_BLOCK]
            prefix, fields = extended.split(b"\n", 1)
            if prefix.strip() != STANZA:
                raise ValueError("Missing private geometry stanza.")
            payload = base64.b64decode(
                b"".join(line.removeprefix(b"#").strip() for line in fields.splitlines()),
                validate=True,
            )
            if hashlib.sha256(payload).hexdigest().encode() != head[416:480]:
                raise ValueError("Metadata checksum mismatch.")
            info = json.loads(payload)
            modality = Modality(info["modality"])
            if modality not in (Modality.GPR, Modality.AIRBORNE):
                raise ValueError("Unknown radar modality.")
            axis = Axis(**info["sample_axis"])
            if (axis.kind != AxisKind.TWO_WAY_TIME or axis.unit != "ns" or len(axis.values) != samples
                    or not np.allclose(np.diff(axis.values), interval * 1000, rtol=1e-8, atol=0)):
                raise ValueError("Conflicting radar time axes.")
            coordinates, trace_axes = _restore(info["geometry"])
            packed = base64.b64decode(info["valid"], validate=True)
            if len(packed) != traces * ((samples + 7) // 8):
                raise ValueError("Invalid packed radar validity mask.")
            reflex_headers = (base64.b64decode(info["reflex_headers"], validate=True)
                              if "reflex_headers" in info else None)
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidRecording("Invalid EchoDZPRO radar SEG-Y metadata.") from exc
        masks = np.frombuffer(packed, np.uint8).reshape(traces, -1)
        data = decode_grid((samples, traces), np.float64, cache_directory)
        valid = decode_grid((samples, traces), np.bool_, cache_directory)
        for j in range(traces):
            token.check()
            header = file.read(480)
            payload = file.read(8 * samples)
            if (len(header) != 480 or len(payload) != 8 * samples or header[-8:] != EXTENSION
                    or struct.unpack_from(">I", header, 376)[0] != samples
                    or struct.unpack_from(">d", header, 384)[0] != interval):
                raise InvalidRecording("Invalid radar SEG-Y trace geometry.")
            values = np.frombuffer(payload, dtype=">f8")
            good = np.unpackbits(masks[j], count=samples).astype(bool)
            if not np.isfinite(values).all() or np.any(values[~good] != 0.):
                raise InvalidRecording("Invalid radar SEG-Y amplitude or validity mask.")
            trace_hash.update(header)
            trace_hash.update(payload)
            file_hash.update(header)
            file_hash.update(payload)
            data[:, j], valid[:, j] = values, good
            if progress and (j % 64 == 0 or j + 1 == traces):
                progress("Reading radar SEG-Y", j + 1, traces)
        source._verify(file)
    if trace_hash.hexdigest() != info.get("trace_sha256"):
        raise InvalidRecording("Radar SEG-Y trace integrity mismatch.")
    if file_hash.hexdigest() != source.sha256(token=token):
        raise SourceChanged("Radar SEG-Y changed during import.")
    data, valid = grid_snapshots(data, valid, cache_directory, max_profile_bytes, token.check)
    stream = "gpr:segy" if modality is Modality.GPR else "air:segy"
    return Profile(source=SourceIdentity(file_hash.hexdigest(), stream), modality=modality,
                   amplitudes=data, valid_mask=valid, record_ids=info["record_ids"],
                   amplitude_unit=info["amplitude_unit"], sample_axes=[axis], trace_axes=trace_axes,
                   coordinates=coordinates, trace_headers=reflex_headers,
                   navigation_sha256=info.get("navigation_sha256"),
                   trace_header_sources=info.get("trace_header_sources"),
                   companion_sha256=info.get("companion_sha256") if reflex_headers is not None else None)
