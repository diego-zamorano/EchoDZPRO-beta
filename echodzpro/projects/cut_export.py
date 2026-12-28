"""Stage, verify and publish distinct seismic segments with their picks."""
from dataclasses import replace
import os
import struct
from pathlib import Path
import tempfile
from types import MappingProxyType

import numpy as np

from echodzpro.picking import PickingCatalog
from echodzpro.picking.files import load_picking, save_picking
from echodzpro.readers.bubbles_txt import MAX_LINE, _lines, read_bubbles_txt
from echodzpro.readers.io import ByteSource, CancellationToken
from echodzpro.readers.seismic_extended import read_extended
from echodzpro.segy_export import export_segy,seismic_export_revision
from echodzpro.processing import Stack

from .cut import DEFAULT_BUDGET, cut_estimate, subset


def _write_variable_segment(source, profile, path, token, budget, cache_directory, *, exact, processed):
    """Export fixed native trace windows; output IDs are renumbered on import."""
    from echodzpro.readers.seismic_extended import segy_info
    info = segy_info(source.path, token)
    ns, nt, en, start, width = (info[k] for k in ('ns','nt','endian','start','width'))
    ids = np.asarray(profile.record_ids, dtype=np.int64)
    if (start != 3600 or ns != profile.segy_native_samples or not len(ids)
            or ids[0] < 1 or ids[-1] > nt or not np.all(np.diff(ids) == 1)):
        raise ValueError('Cannot map this segment to consecutive native SEG-Y traces.')
    axis = profile.sample_axes[0].values
    step = float(axis[1]-axis[0])
    delays = profile.segy_delays_ms
    with source.path.open('rb') as inp, path.open('xb') as out:
        source._verify(inp)
        prefix = bytearray(inp.read(start))
        if len(prefix) != start:
            raise ValueError('Truncated SEG-Y headers.')
        struct.pack_into(en+'H', prefix, 3224, 5)
        encoding = 'ascii' if prefix[:1] == b'C' else 'cp500'
        kind = 'PROCESSED; FILTER RECIPE NOT EMBEDDED' if processed else 'ORIGINAL'
        for line, content in ((37, 'C38 SHA256 ' + profile.source.sha256),
                              (38, f'C39 SOURCE TRACE IDS {ids[0]} TO {ids[-1]}'),
                              (39, f'C40 {kind}; FLOAT32; NATIVE TRACE DELAYS')):
            prefix[line*80:(line+1)*80] = content.ljust(80).encode(encoding)
        out.write(prefix)
        for j, record in enumerate(ids):
            token.check()
            inp.seek(start + (int(record)-1)*(240+ns*width))
            header = inp.read(240)
            if len(header) != 240 or struct.unpack_from(en+'h',header,108)[0] != delays[j]:
                raise ValueError('Native trace header or delay changed.')
            index = int(round((delays[j]-axis[0])/step))
            if index < 0 or index+ns > len(axis) or not np.isclose(axis[index],delays[j],rtol=0,atol=1e-8):
                raise ValueError('Native trace time is not aligned.')
            valid = profile.valid_mask[:,j]
            values = profile.amplitudes[index:index+ns,j]
            if (not valid[index:index+ns].all() or valid[:index].any() or valid[index+ns:].any()
                    or not np.isfinite(values).all() or np.any(np.abs(values)>np.finfo(np.float32).max)):
                raise ValueError('Native trace contains missing or unrepresentable samples.')
            if exact and not np.array_equal(values,values.astype(np.float32)):
                raise ValueError('Original trace samples cannot be represented exactly as IEEE Float32.')
            out.write(header)
            out.write(np.asarray(values,dtype=en+'f4').tobytes())
        source._verify(inp)
        out.flush()
        os.fsync(out.fileno())
    restored = read_extended(path, token=token, max_profile_bytes=budget, cache_directory=cache_directory)
    if restored.shape[1] != len(ids) or not np.array_equal(restored.record_ids,np.arange(1,len(ids)+1)):
        raise ValueError('Unexpected segment trace identity on readback.')
    restored_axis = restored.sample_axes[0].values
    if not np.isclose(restored_axis[1]-restored_axis[0],step,rtol=0,atol=1e-10):
        raise ValueError('SEG-Y sample interval changed on readback.')
    for j, delay in enumerate(delays):
        token.check()
        a = int(round((delay-axis[0])/step))
        b = int(round((delay-restored_axis[0])/step))
        if (b < 0 or b+ns > len(restored_axis) or not np.isclose(restored_axis[b],delay,rtol=0,atol=1e-8)
                or not restored.valid_mask[b:b+ns,j].all()
                or restored.valid_mask[:b,j].any() or restored.valid_mask[b+ns:,j].any()
                or not np.array_equal(restored.amplitudes[b:b+ns,j],profile.amplitudes[a:a+ns,j].astype(np.float32))):
            raise ValueError('SEG-Y native trace readback differs from selected samples.')
    return restored


def _write_txt(source, path, records, token):
    # Source record IDs are one-based nonempty lines after SAMPLERATE.
    wanted = set(records)
    with source.path.open("rb") as entered, path.open("xb") as out:
        source._verify(entered)
        out.write(entered.readline(MAX_LINE + 1))
        record = 0
        for _, _, line in _lines(entered, source, token):
            if not line.strip():
                continue
            record += 1
            if record in wanted:
                out.write(line.rstrip(b"\r\n") + b"\n")
                wanted.remove(record)
                if not wanted:
                    break
        source._verify(entered)
    if wanted:
        raise ValueError("The original TXT is missing selected trace records.")


def _export_catalog(entry, output, start, stop):
    catalog = entry.catalog
    base = PickingCatalog(output)
    horizons = []
    for horizon in catalog.horizons:
        picks = {}
        for key, pick in horizon.picks.items():
            pos = entry.profile.position_of(key)
            if pos is not None and start <= pos < stop:
                j = pos - start
                if not base._supports(j, pick.value, output.valid_mask):
                    raise ValueError("The selected processing would invalidate an existing pick.")
                picks[output.key_at(j)] = pick
        horizons.append(replace(horizon, picks=MappingProxyType(picks)))
    return base._copy(horizons=tuple(horizons), active_id=catalog.active_id,
                      next_id=catalog.next_id, revision=catalog.revision)


def export_segments(entry, boundaries, directory, *, suffix, filtered=False, previous_processing=False, crs=None,
                    token=None, progress=None, budget=DEFAULT_BUDGET, cache_directory=None):
    """Check all outputs before publishing. Existing files always win conflicts."""
    token = token or CancellationToken()
    p = entry.profile
    boundaries = tuple(boundaries)
    if (not boundaries or any(type(i) is not int or not 1 <= i < p.shape[1] for i in boundaries)
            or tuple(sorted(set(boundaries))) != boundaries):
        raise ValueError("Choose distinct split points in increasing trace order.")
    if type(previous_processing) is not bool:
        raise ValueError('Invalid prior processing status.')
    if suffix not in (".sgy", ".txt") or (suffix == ".txt" and
            (filtered or previous_processing or p.source.stream != "bubbles:txt")):
        raise ValueError("Choose SEG-Y for processed or binary source data.")
    directory = Path(directory).resolve(strict=True)
    edges = (0, *boundaries, p.shape[1])
    intervals = tuple(zip(edges, edges[1:]))
    if any(cut_estimate(p, stop-start, filtered, cache_directory) > budget
           for start, stop in intervals):
        raise ValueError("At least one segment exceeds the available memory budget.")
    names = [f"{entry.path.stem}_cut{index:03d}{suffix}" for index in range(1, len(intervals)+1)]
    paths = [directory / name for name in names]
    planned = paths + [path.with_suffix(".epick") for path in paths]
    if any(path.exists() or path.is_symlink() for path in planned):
        raise FileExistsError("Choose a directory without conflicting cut segments.")

    source = ByteSource(entry.path)
    if source.sha256(token=token) != p.source.sha256:
        raise ValueError("The original recording changed after import.")
    header = None
    if p.source.stream.startswith("reflex:"):
        from echodzpro.readers.seismic_extended import reflex_header, reflex_info
        header = reflex_header(source.path)
        if not p.sample_axes[0].reference.endswith(reflex_info(source.path)["header_sha"]):
            raise ValueError("The original ReflexW header changed after import.")
        header = ByteSource(header)
        header_hash = header.sha256(token=token)

    published = []
    with tempfile.TemporaryDirectory(prefix=".echo-cut-", dir=directory) as tmp:
        staging = Path(tmp)
        pending = []
        for path, (start, stop) in zip(paths, intervals):
            token.check()
            records = list(map(int, p.record_ids[start:stop]))
            q = subset(p, records, entry.processing if filtered else None,
                       cache_directory=cache_directory, check=token.check)
            stage = staging / path.name
            if suffix == ".txt":
                _write_txt(source, stage, records, token)
                verified = read_bubbles_txt(stage, token=token, max_profile_bytes=budget,
                                            cache_directory=cache_directory).profile
            elif q.segy_delays_ms is not None:
                verified = _write_variable_segment(source, q, stage, token, budget, cache_directory,
                                                   exact=not filtered, processed=filtered or previous_processing)
            else:
                def report(done, _):
                    if progress:
                        progress(start+done, p.shape[1])
                export_segy(q, stage, baked_stack=entry.processing if filtered else Stack() if previous_processing else None,
                            source_crs=crs, token=token, progress=report,revision=seismic_export_revision(q))
                verified = read_extended(stage, token=token, max_profile_bytes=budget,
                                         cache_directory=cache_directory)
                if not np.array_equal(q.record_ids, verified.record_ids):
                    raise ValueError("SEG-Y segment changed trace IDs.")
            if q.segy_delays_ms is None and q.shape != verified.shape:
                raise ValueError("Segment readback has different dimensions.")
            for offset in range(0, q.shape[1] if q.segy_delays_ms is None else 0, 32):
                token.check()
                block = slice(offset, offset + 32)
                if (not np.array_equal(q.valid_mask[:, block], verified.valid_mask[:, block]) or
                        not np.array_equal(q.amplitudes[:, block].astype(verified.amplitudes.dtype),
                                           verified.amplitudes[:, block], equal_nan=True)):
                    raise ValueError("Segment readback differs from the selected amplitudes or validity.")
            if q.segy_delays_ms is None and not np.allclose(q.sample_axes[0].values, verified.sample_axes[0].values,rtol=1e-12,atol=1e-12):
                raise ValueError("Segment readback has a different time axis.")
            if q.segy_delays_ms is not None and (q.coordinates is None) != (verified.coordinates is None):
                raise ValueError('Segment readback has different coordinate availability.')
            if q.coordinates is not None:
                coords = verified.coordinates
                if coords is None or any(
                        not np.array_equal(getattr(q.coordinates, axis), getattr(coords, axis),
                                           equal_nan=True) for axis in ("x", "y")):
                    raise ValueError("Segment readback has different navigation.")
                if q.segy_delays_ms is not None:
                    original_coords=q.coordinates
                    if (original_coords.x_unit!=coords.x_unit or original_coords.y_unit!=coords.y_unit
                            or original_coords.z_unit!=coords.z_unit
                            or original_coords.vertical_reference!=coords.vertical_reference
                            or not np.array_equal(original_coords.horizontal_valid,coords.horizontal_valid)
                            or (original_coords.z is None)!=(coords.z is None)
                            or (original_coords.z is not None and not np.array_equal(original_coords.z,coords.z,equal_nan=True))):
                        raise ValueError('Segment readback has different coordinate metadata.')

            catalog = _export_catalog(entry, verified, start, stop)
            if any(h.picks for h in catalog.horizons):
                pick_path = stage.with_suffix(".epick")
                save_picking(catalog, pick_path)
                load_picking(verified, pick_path)
                pending.append((pick_path, path.with_suffix(".epick")))
            pending.append((stage, path))
            if progress:
                progress(stop, p.shape[1])
        if source.sha256(token=token) != p.source.sha256 or (header is not None and
                header.sha256(token=token) != header_hash):
            raise ValueError("The original recording or header changed during export.")
        token.check()
        try:
            for staged, destination in pending:
                os.link(staged, destination)
                published.append((staged, destination))
        except BaseException:
            for staged, destination in reversed(published):
                if destination.exists() and not destination.is_symlink() and destination.samefile(staged):
                    destination.unlink()
            raise
    return tuple(paths)
