"""Exports of a processing layer on the native seismic grid."""
from dataclasses import replace
from pathlib import Path
import hashlib
import os
import struct
import tempfile

import numpy as np

from .domain import Modality
from .processing import Stack
from .readers.bubbles_txt import MAX_LINE, _header, _lines, read_bubbles_txt
from .readers.io import ByteSource, CancellationToken
from .readers.seismic_extended import _snapshot, read_extended, reflex_header, reflex_info, sibling
from .segy_export import blocks, export_segy, seismic_export_revision

def export_processed_variable_segy(entry,layer_id,path,*,token=None,progress=None):
    """Write standard fixed-length traces retaining their original time origins."""
    from .exports import _atomic
    from .readers.seismic_extended import segy_info
    profile=entry.profile;path=Path(path);token=token or CancellationToken()
    if path.suffix.lower() not in ('.sgy','.segy','.seg'):raise ValueError('Use a SEG-Y extension.')
    if profile.segy_delays_ms is None or layer_id==0:raise ValueError('A processed variable-delay layer is required.')
    source=ByteSource(entry.path)
    if source.sha256(token=token)!=profile.source.sha256:raise ValueError('The original recording changed after import.')
    info=segy_info(entry.path,token)
    ns,nt,dt,en,start,width=(info[k] for k in ('ns','nt','dt','endian','start','width'))
    if (start!=3600 or ns!=profile.segy_native_samples or nt!=profile.shape[1]
        or not np.array_equal(profile.record_ids,np.arange(1,nt+1))):
        raise ValueError('Cannot faithfully export this SEG-Y layout or trace subset.')
    stack=stack_at_layer(entry.processing,layer_id);stack.validate_profile(profile)
    axis=profile.sample_axes[0].values; step=axis[1]-axis[0]
    offsets=[int(round((delay-axis[0])/step)) for delay in profile.segy_delays_ms]
    def writer(tmp):
        with source.path.open('rb') as inp, tmp.open('wb') as out:
            source._verify(inp);prefix=bytearray(inp.read(start))
            if len(prefix)!=start:raise ValueError('Truncated SEG-Y headers.')
            struct.pack_into(en+'H',prefix,3200+24,5)
            # Keep the textual header encoding while making the derived format explicit.
            encoding='ascii' if prefix[:1]==b'C' else 'cp500'
            line='C40 ECHODZPRO PROCESSED TRACES; IEEE FLOAT32; NATIVE TRACE DELAYS'.ljust(80)
            prefix[3120:3200]=line.encode(encoding)
            out.write(prefix)
            for begin,block in blocks(profile,stack,token):
                for k,column in enumerate(block.T):
                    token.check();j=begin+k
                    h=inp.read(240);old=inp.read(ns*width)
                    if len(h)!=240 or len(old)!=ns*width:raise ValueError('Truncated source trace.')
                    if struct.unpack_from(en+'h',h,108)[0]!=profile.segy_delays_ms[j]:raise ValueError('Trace delay changed.')
                    values=column[offsets[j]:offsets[j]+ns]
                    if len(values)!=ns or not np.isfinite(values).all() or np.any(abs(values)>np.finfo(np.float32).max):
                        raise ValueError('Cannot export missing or unrepresentable samples in a native trace window.')
                    out.write(h);out.write(values.astype(en+'f4').tobytes())
                if progress:progress(begin+block.shape[1],nt)
            if inp.read(1):raise ValueError('Unexpected source data.')
            source._verify(inp);out.flush();os.fsync(out.fileno())
        if source.sha256(token=token)!=profile.source.sha256:raise ValueError('The original recording changed during export.')
        with tempfile.TemporaryDirectory(prefix='.echo-readback-',dir=path.parent) as scratch:
            restored=read_extended(tmp,token=token,cache_directory=scratch)
            if (restored.segy_delays_ms!=profile.segy_delays_ms or restored.segy_native_samples!=ns
                or not np.array_equal(restored.record_ids,profile.record_ids)
                or not np.array_equal(restored.sample_axes[0].values,profile.sample_axes[0].values)
                or _snapshot(restored.coordinates,restored.trace_axes)!=_snapshot(profile.coordinates,profile.trace_axes)):
                raise ValueError('Export readback changed trace timing.')
            for begin,block in blocks(profile,stack,token):
                part=slice(begin,begin+block.shape[1]); valid=np.isfinite(block)
                if not np.array_equal(restored.valid_mask[:,part],valid):raise ValueError('Export readback changed NoData.')
                np.testing.assert_array_equal(restored.amplitudes[:,part][valid],block[valid].astype(np.float32))
            del restored
    return _atomic(path,writer,token)

def export_original_variable_segy(entry,path,*,token=None,progress=None):
    """Copy a verified, complete source recording byte for byte, never a derived view."""
    from .exports import _atomic
    profile=entry.profile
    if getattr(profile,'segy_delays_ms',None) is None:
        raise ValueError('A variable-delay SEG-Y recording is required.')
    path=Path(path)
    if path.suffix.lower() not in ('.seg','.sgy','.segy'):
        raise ValueError('Use .seg, .sgy or .segy for the original recording.')
    token=token or CancellationToken()
    source=ByteSource(entry.path)
    if source.sha256(token=token)!=profile.source.sha256:
        raise ValueError('The original recording changed after import.')
    with tempfile.TemporaryDirectory(prefix='.echo-verify-',dir=path.parent) as scratch:
        original=read_extended(entry.path,token=token,cache_directory=scratch)
        if (original.source!=profile.source or original.shape!=profile.shape or
            original.segy_delays_ms!=profile.segy_delays_ms or
            original.segy_native_samples!=profile.segy_native_samples or
            not np.array_equal(original.record_ids,profile.record_ids) or
            not np.array_equal(original.sample_axes[0].values,profile.sample_axes[0].values)):
            raise ValueError('A cut or modified profile cannot be exported as the original recording.')
        for start in range(0,profile.shape[1],64):
            token.check(); part=slice(start,start+64)
            if (not np.array_equal(original.valid_mask[:,part],profile.valid_mask[:,part]) or
                not np.array_equal(original.amplitudes[:,part],profile.amplitudes[:,part],equal_nan=True)):
                raise ValueError('The profile amplitudes or validity differ from the original recording.')
    def writer(tmp):
        digest=hashlib.sha256()
        with tmp.open('wb') as out:
            for block in source.blocks(token=token,progress=progress):
                out.write(block);digest.update(block)
            out.flush();os.fsync(out.fileno())
        if digest.hexdigest()!=profile.source.sha256:
            raise ValueError('The original recording changed during export.')
    return _atomic(path,writer,token)


def stack_at_layer(stack, layer_id):
    if layer_id == 0:
        return None
    layer = stack.get(layer_id)
    end = stack.layers.index(layer)
    return Stack((*stack.layers[:end], replace(layer, visible=True)), stack.next_id)


def _verify(profile, output, stack, token, source_crs, *, float32=False):
    expected = _snapshot(profile.coordinates, profile.trace_axes)
    if source_crs and expected["coordinates"] is not None:
        expected["coordinates"]["crs"] = profile.coordinates.crs or source_crs
    if (profile.shape != output.shape or not np.array_equal(profile.record_ids, output.record_ids)
            or _snapshot(output.coordinates, output.trace_axes) != expected
            or profile.sample_axes[0].unit != output.sample_axes[0].unit
            or not np.allclose(profile.sample_axes[0].values, output.sample_axes[0].values,
                               atol=1e-9, rtol=1e-12)):
        raise ValueError("The chosen format cannot preserve this geometry, trace identity or CRS. Try SEG-Y.")
    for start, block in blocks(profile, stack, token):
        columns = slice(start, start + block.shape[1])
        valid = np.isfinite(block)
        expected_values = block[valid].astype(np.float32) if float32 else block[valid]
        if (not np.array_equal(valid, output.valid_mask[:, columns])
                or not np.array_equal(expected_values, output.amplitudes[:, columns][valid])):
            raise ValueError("Export readback changed amplitudes or NoData.")


def _columns(profile, stack, token):
    for _, block in blocks(profile, stack, token):
        yield from block.T


def _write_bubbles(path, source, profile, stack, token, progress):
    columns = _columns(profile, stack, token)
    record_ids = set(profile.record_ids)
    row = written = 0
    with source.path.open("rb") as original, path.open("wb") as output:
        source._verify(original)
        output.write(original.readline(MAX_LINE + 1))
        for start, end, line in _lines(original, source, token):
            clean = line.strip()
            if clean:
                row += 1
            if not clean or row not in record_ids:
                output.write(line)
                continue
            _, payload = _header(clean, row, start, end)
            trace = next(columns)
            if not np.isfinite(trace).all():
                raise ValueError("Bubbles TXT cannot preserve NoData or excluded traces. Use SEG-Y.")
            values = trace * 256.
            if (np.any(values < -8388608) or np.any(values > 8388607)
                    or not np.array_equal(values, np.rint(values))):
                raise ValueError("This layer is not exactly representable as Bubbles TXT. Use SEG-Y.")
            encoded = (values.astype(np.int64) * 256).astype(">i4").tobytes().hex().upper()
            output.write(clean[:-len(payload)] + encoded.encode("ascii") + b"\n")
            written += 1
            if progress:
                progress(written, profile.shape[1])
        source._verify(original)
    if written != profile.shape[1]:
        raise ValueError("Could not match all selected trace IDs to the Bubbles TXT source.")


def _write_reflex(path, source, profile, stack, dtype, header_size, token, progress):
    samples, traces = profile.shape
    dtype = np.dtype(dtype)
    with source.path.open("rb") as original, path.open("wb") as output:
        source._verify(original)
        for j, trace in enumerate(_columns(profile, stack, token), 1):
            token.check()
            header = original.read(header_size)
            old = original.read(samples * dtype.itemsize)
            if len(header) != header_size or len(old) != samples * dtype.itemsize:
                raise ValueError("ReflexW source is truncated.")
            if not np.isfinite(trace).all():
                raise ValueError("ReflexW cannot preserve NoData or excluded traces. Use SEG-Y.")
            limits = np.iinfo(dtype) if dtype.kind == "i" else np.finfo(dtype)
            if np.any(trace < limits.min) or np.any(trace > limits.max):
                raise ValueError("This layer exceeds the native ReflexW sample range. Use SEG-Y.")
            converted = trace.astype(dtype)
            if not np.array_equal(trace, converted):
                raise ValueError("This layer requires rounding in the native ReflexW encoding. Use SEG-Y.")
            output.write(header)
            output.write(converted.tobytes())
            if progress:
                progress(j, traces)
        if original.read(1):
            raise ValueError("ReflexW geometry differs from its original source.")
        source._verify(original)


def export_layer(entry, layer_id, path, *, source_crs=None, token=None, progress=None):
    profile = entry.profile
    if getattr(profile,"segy_delays_ms",None) is not None:
        if layer_id==0:
            return export_original_variable_segy(entry,path,token=token,progress=progress)
        return export_processed_variable_segy(entry,layer_id,path,token=token,progress=progress)
    path = Path(path)
    if path.exists() or path.is_symlink():
        raise FileExistsError("Choose a new output filename. Existing files are protected.")
    suffix = path.suffix.lower()
    stack = stack_at_layer(entry.processing, layer_id)
    token = token or CancellationToken()
    if profile.modality in (Modality.GPR, Modality.AIRBORNE):
        if suffix not in (".txt", ".npz", ".sgy"):
            if profile.source.stream.startswith("air:reflex:") and suffix == entry.path.suffix.lower():
                return _export_reflex(entry, stack, path, source_crs, token, progress)
            raise ValueError("Use radar TXT or NPZ to retain nanosecond timing and NoData.")
        from .radar_products import export_radar
        return export_radar(profile, path, stack=stack, source_crs=source_crs,
                            token=token, progress=progress)
    if profile.modality is not Modality.SEISMICS:
        raise ValueError("Layer export requires a seismic or radar profile.")
    from .projects.merge import archive_path
    if archive_path(path).exists() or (suffix != ".txt" and sibling(path, ".csv") is not None):
        raise FileExistsError("An existing companion uses this output name. Choose a new filename.")
    if suffix == ".txt" and profile.source.stream != "bubbles:txt":
        raise ValueError("Bubbles TXT requires a Bubbles TXT source. Use SEG-Y.")
    if suffix not in (".txt", ".sgy"):
        return _export_reflex(entry, stack, path, source_crs, token, progress)
    if suffix == ".txt" and (source_crs or (profile.coordinates is not None and profile.coordinates.crs)):
        raise ValueError("Bubbles TXT cannot preserve a declared CRS. Use SEG-Y.")

    with tempfile.TemporaryDirectory(prefix=".echo-layer-", dir=path.parent) as directory:
        staged = Path(directory) / path.name
        if suffix == ".sgy":
            export_segy(profile, staged, stack=stack, source_crs=source_crs, token=token, progress=progress,
                        revision=seismic_export_revision(profile))
            result = read_extended(staged, token=token, cache_directory=directory)
        else:
            source = ByteSource(entry.path)
            if source.sha256(token=token) != profile.source.sha256:
                raise ValueError("Original Bubbles TXT changed after import.")
            _write_bubbles(staged, source, profile, stack, token, progress)
            if source.sha256(token=token) != profile.source.sha256:
                raise ValueError("Original Bubbles TXT changed during export.")
            result = read_bubbles_txt(staged, token=token, cache_directory=directory).profile
        _verify(profile, result, stack, token, source_crs, float32=suffix == ".sgy")
        del result
        token.check()
        os.link(staged, path)
    return path


def _export_reflex(entry, stack, path, source_crs, token, progress):
    profile = entry.profile
    airborne = profile.source.stream.startswith("air:reflex:")
    if (not (airborne or profile.source.stream.startswith("reflex:"))
            or path.suffix.lower() != entry.path.suffix.lower()):
        raise ValueError("ReflexW output requires the same data extension as the original ReflexW pair.")
    if source_crs or (profile.coordinates is not None and profile.coordinates.crs):
        raise ValueError("ReflexW cannot preserve a declared CRS. Use SEG-Y.")
    source = ByteSource(entry.path)
    source_header_path = reflex_header(source.path)
    if source_header_path is None:
        raise ValueError("The original ReflexW companion is missing.")
    source_header = ByteSource(source_header_path)
    if airborne:
        from .readers.radar_reflex import radar_info, read_radar
        info = radar_info(source.path)
        header_hash = info["header_sha256"]
        expected_header = profile.companion_sha256
        dtype, header_size = "<f4", 154
    else:
        info = reflex_info(source.path)
        header_hash = info["header_sha"]
        expected_header = profile.sample_axes[0].reference.rsplit("SHA256=", 1)[-1]
        dtype, header_size = info["dtype"], 158
    header = path.with_suffix(source_header.path.suffix)
    if header.exists() or header.is_symlink():
        raise FileExistsError("The ReflexW header destination already exists.")
    if (source.sha256(token=token) != profile.source.sha256
            or expected_header != header_hash):
        raise ValueError("Original ReflexW data or header changed after import.")
    with tempfile.TemporaryDirectory(prefix=".echo-layer-", dir=path.parent) as directory:
        staged = Path(directory) / path.name
        staged_header = Path(directory) / header.name
        header_bytes = source_header.read(0, source_header.size, token=token)
        if hashlib.sha256(header_bytes).hexdigest() != header_hash:
            raise ValueError("Original ReflexW header changed during export.")
        staged_header.write_bytes(header_bytes)
        _write_reflex(staged, source, profile, stack, dtype, header_size, token, progress)
        if (source.sha256(token=token) != profile.source.sha256
                or source_header.sha256(token=token) != header_hash):
            raise ValueError("Original ReflexW data or header changed during export.")
        if airborne:
            result = read_radar(staged, token=token, cache_directory=directory).profile
            if result.trace_headers != profile.trace_headers:
                raise ValueError("Export readback changed the ReflexW trace headers.")
        else:
            result = read_extended(staged, token=token, cache_directory=directory)
        _verify(profile, result, stack, token, source_crs)
        del result
        token.check()
        os.link(staged_header, header)
        try:
            os.link(staged, path)
        except BaseException:
            if header.exists() and not header.is_symlink() and header.samefile(staged_header):
                header.unlink()
            raise
    return path
