"""Native radar products. Display time shifts never change sample coordinates."""
import base64
import json
import mmap
import shutil
import tempfile
import zipfile
from contextlib import ExitStack
from pathlib import Path
import numpy as np

from .domain import Modality
from .exports import _atomic, metadata, rgba
from .filters1d import sample_rate
from .picking.unified import axis as instrument_time
from .readers.io import BudgetExceeded, CancellationToken


RADAR_LABELS = {Modality.GPR: "GPR", Modality.AIRBORNE: "Airborne radar"}
BLOCK_CELLS = 1_500_000


def _scratch(resources, directory, shape, dtype):
    """Allocate temporary raster or processed arrays without a resident full-grid copy."""
    size = int(np.prod(shape)) * np.dtype(dtype).itemsize
    if size > shutil.disk_usage(directory).free:
        raise BudgetExceeded("Insufficient space for the native radar export scratch file.")
    file = resources.enter_context(tempfile.TemporaryFile(dir=directory))
    file.truncate(size)
    mapping = resources.enter_context(mmap.mmap(file.fileno(), size))
    return np.ndarray(shape, dtype, buffer=mapping)


class _CancellableStream:
    def __init__(self, stream, token):
        self.stream = stream
        self.token = token

    def write(self, data):
        self.token.check()
        return self.stream.write(data)

    def flush(self):
        self.token.check()
        return self.stream.flush()


def radar_reference(p):
    time = instrument_time(p)
    if p.modality not in RADAR_LABELS or len(time)<2 or time[1]<=time[0] or not np.allclose(
            np.diff(time), time[1]-time[0], atol=0):
        raise ValueError("Expected a uniformly sampled radar acquisition.")
    return dict(vertical="Instrument two-way time (ns), without time-zero or velocity correction",
                t0_ns=float(time[0]), dt_ns=float(time[1]-time[0]), samples=p.shape[0], traces=p.shape[1])


def _radar_text(path, profile, data, valid, info, source_crs, token, progress):
    from .readers.seismic_extended import _snapshot

    geometry = _snapshot(profile.coordinates, profile.trace_axes)
    if geometry["coordinates"] is not None:
        geometry["coordinates"]["crs"] = profile.coordinates.crs or source_crs
    info.update(
        format="EchoDZPRO radar trace table",
        schema=1,
        layout="One tab-delimited row per trace: original record ID then amplitudes",
        time_ns=instrument_time(profile).tolist(),
        nodata="NaN",
        geometry=geometry,
    )
    if profile.trace_headers is not None:
        info["reflexw_trace_headers_base64"] = base64.b64encode(profile.trace_headers).decode("ascii")
    count = profile.shape[1]
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write("# " + json.dumps(info, allow_nan=False, separators=(",", ":")) + "\n")
        for j, record in enumerate(profile.record_ids):
            token.check()
            trace = np.where(valid[:, j], data[:, j], np.nan)
            stream.write(str(record) + "\t" + "\t".join(f"{value:.17g}" for value in trace) + "\n")
            if progress and (j % 32 == 0 or j + 1 == count):
                progress(count + j + 1, 2 * count)


def export_radar(p, path, *, stack=None, palette="Grayscale", levels=None, inverse=True,
                 source_crs=None, merge_provenance=None,
                 token=None, progress=None):
    token = token or CancellationToken()
    suffix = Path(path).suffix.lower()
    if suffix not in (".png", ".npz", ".txt", ".sgy"):
        raise ValueError("Use PNG, NPZ, tabulated TXT or SEG-Y for radar sections.")
    reference = radar_reference(p)
    label = RADAR_LABELS[p.modality]
    info = metadata(p, product=f"{label} native grid", **reference,
                    axes=["sample","trace"], processing=stack.dump() if stack else None,
                    filtered=bool(stack and any(layer.visible for layer in stack.layers)))
    if merge_provenance is not None:
        if suffix != '.sgy':
            raise ValueError('Radar merge provenance requires SEG-Y output.')
        info['merge_provenance'] = merge_provenance
    if p.modality is Modality.AIRBORNE:
        info.update(navigation_sha256=p.navigation_sha256, companion_sha256=p.companion_sha256,
                    source_crs=(p.coordinates.crs or source_crs) if p.coordinates is not None else None,
                    vertical_reference=p.coordinates.vertical_reference if p.coordinates is not None else None)
        if p.trace_header_sources is not None:
            info['trace_header_sources'] = p.trace_header_sources
    if p.coordinates is not None and suffix == ".txt":
        info["source_crs"] = p.coordinates.crs or source_crs
    if p.trace_headers is not None:
        info.update(
            vertical="ReflexW stored sample time (ns), without per-trace delay, time-zero or velocity correction",
            reflexw_per_trace_delays_applied=False,
            reflexw_padding="No padding interpretation applied to the validity mask",
        )
    if stack is not None:
        stack.validate_profile(p)

    def write(q, resources):
        raw, valid = p.amplitudes, p.valid_mask
        ns, nt = p.shape
        airborne = p.modality is Modality.AIRBORNE
        width = max(1, min(128, BLOCK_CELLS // ns))
        data = None
        processed_valid = None
        if info["filtered"]:
            fs = sample_rate(p)
            if airborne and stack.spatial_grid:
                from .spatial import grid
                data = _scratch(resources, q.parent, p.shape, np.float64)
                processed_valid = _scratch(resources, q.parent, p.shape, np.bool_)
                grid(stack,p,np.arange(ns),np.arange(nt),out=data,check=token.check)
                processed_valid[:]=np.isfinite(data)
            elif airborne and stack.radar_grid:
                data = stack.evaluate(raw, valid, fs=fs, records=p.record_ids, check=token.check,
                                      profile=p, progress=(lambda i,n: progress(i,2*n)) if progress else None)
                processed_valid = np.isfinite(data)
            elif airborne and suffix in (".npz", ".txt", ".sgy"):
                data = _scratch(resources, q.parent, p.shape, np.float64)
                processed_valid = _scratch(resources, q.parent, p.shape, np.bool_)
                for start in range(0, nt, width):
                    token.check()
                    end = min(start + width, nt)
                    block = slice(start, end)
                    filtered = stack.evaluate(raw[:, block], valid[:, block], fs=fs,
                                              records=p.record_ids[block], check=token.check,profile=p)
                    data[:, block] = filtered
                    processed_valid[:, block] = np.isfinite(filtered)
                    if progress:
                        progress(end, 2 * nt)
            elif not airborne:
                data = stack.evaluate(raw, valid, fs=fs, records=p.record_ids, check=token.check,
                                      progress=(lambda i,n: progress(i,2*n)) if progress else None,
                                      profile=p)
        token.check()
        if suffix in (".txt", ".sgy"):
            if data is None:
                data, text_valid = raw, valid
            else:
                text_valid = processed_valid if airborne else np.isfinite(data)
            if suffix == ".sgy":
                from .radar_segy import write_radar_segy
                write_radar_segy(q, p, data, text_valid, info, source_crs, token, progress)
            else:
                _radar_text(q, p, data, text_valid, info, source_crs, token, progress)
            return
        if suffix == ".npz":
            arrays = dict(original=raw, valid=valid, record_id=p.record_ids,
                          time_ns=instrument_time(p))
            if p.trace_headers is not None:
                from .readers.radar_reflex import trace_geometry

                headers = np.frombuffer(p.trace_headers, dtype=np.uint8).reshape(nt, -1)
                arrays["reflexw_trace_headers"] = headers
                arrays["reflexw_delay_ns"] = trace_geometry(headers)["delay_ns"]
            if data is not None:
                arrays.update(processed=data, processed_valid=(processed_valid if airborne else np.isfinite(data)))
            c = p.coordinates
            if c is not None:
                arrays.update(x=c.x, y=c.y, horizontal_valid=c.horizontal_valid)
                info.update(source_crs=c.crs or source_crs, x_unit=c.x_unit, y_unit=c.y_unit)
                if c.z is not None:
                    arrays.update(z=c.z)
                    if p.modality is Modality.AIRBORNE:
                        arrays["z_valid"] = np.isfinite(c.z)
                    info.update(z_unit=c.z_unit, vertical_reference=c.vertical_reference)
            for i,axis in enumerate(p.trace_axes):
                key = f"trace_axis_{i}"
                arrays[key] = axis.values
                info[key] = dict(kind=str(axis.kind),unit=axis.unit,reference=axis.reference)
            arrays["metadata_json"] = np.asarray(json.dumps(info,allow_nan=False))
            with zipfile.ZipFile(q,"w",compression=zipfile.ZIP_DEFLATED,allowZip64=True) as archive:
                for i,(key,array) in enumerate(arrays.items(),1):
                    token.check()
                    with archive.open(key+".npy","w",force_zip64=True) as stream:
                        np.lib.format.write_array(_CancellableStream(stream, token),
                                                  np.asarray(array), allow_pickle=False)
                    if progress:progress(len(arrays)+i,2*len(arrays))
        else:
            from PIL import Image, PngImagePlugin
            if levels is None:
                raise ValueError("Radar PNG requires the current display levels.")
            info.update(records=p.record_ids.tolist(), palette=palette, inverse=bool(inverse),
                        levels=list(map(float,levels)),nodata="transparent")
            fields = PngImagePlugin.PngInfo()
            fields.add_text("EchoDZPRO",json.dumps(info,allow_nan=False))
            if airborne:
                pixels = _scratch(resources, q.parent, (ns, nt, 4), np.uint8)
                for start in range(0, nt, width):
                    token.check()
                    end = min(start + width, nt)
                    block = slice(start, end)
                    if data is not None:
                        values = data[:, block]
                    elif info["filtered"]:
                        values = stack.evaluate(raw[:, block], valid[:, block], fs=fs,
                                                records=p.record_ids[block], check=token.check,profile=p)
                    else:
                        values = np.where(valid[:, block], raw[:, block], np.nan)
                    pixels[:, block] = rgba(values, palette, levels, inverse=inverse)
                    if progress:
                        progress(end, 2 * nt)
                token.check()
                with Image.fromarray(pixels) as image:
                    with q.open("wb") as stream:
                        image.save(_CancellableStream(stream, token), format="PNG", pnginfo=fields)
                if progress:
                    progress(nt, nt)
                return
            with Image.new("RGBA",(nt,ns)) as image:
                for start in range(0,nt,128):
                    token.check()
                    block = slice(start,start+128)
                    values = data[:,block] if data is not None else np.where(valid[:,block],raw[:,block],np.nan)
                    with Image.fromarray(rgba(values,palette,levels,inverse=inverse)) as tile:
                        image.paste(tile,(start,0))
                    if progress:progress(nt+min(start+128,nt),2*nt)
                token.check()
                image.save(q,format="PNG",pnginfo=fields)

    def write_product(q):
        with ExitStack() as resources:
            write(q, resources)

    return _atomic(path, write_product, token)
