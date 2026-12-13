"""Native GPR products. Display time shifts never change sample coordinates."""
import json
from pathlib import Path
import numpy as np

from .domain import Modality
from .exports import _atomic, metadata, rgba
from .filters1d import sample_rate
from .picking.unified import axis as instrument_time
from .readers.io import CancellationToken


def radar_reference(p):
    time = instrument_time(p)
    if p.modality is not Modality.GPR or len(time)<2 or time[1]<=time[0] or not np.allclose(
            np.diff(time), time[1]-time[0], atol=0):
        raise ValueError("Expected a uniformly sampled GPR acquisition.")
    return dict(vertical="Instrument two-way time (ns), without time-zero or velocity correction",
                t0_ns=float(time[0]), dt_ns=float(time[1]-time[0]), samples=p.shape[0], traces=p.shape[1])


def export_radar(p, path, *, stack=None, palette="Grayscale", levels=None, inverse=True,
                 token=None, progress=None):
    token = token or CancellationToken()
    suffix = Path(path).suffix.lower()
    if suffix not in (".png", ".npz"):
        raise ValueError("Use PNG or NPZ for GPR sections.")
    info = metadata(p, product="GPR native grid", **radar_reference(p),
                    axes=["sample","trace"], processing=stack.dump() if stack else None,
                    filtered=bool(stack and any(layer.visible for layer in stack.layers)))
    if stack is not None:
        stack.validate_profile(p)

    def write(q):
        raw, valid = p.amplitudes, p.valid_mask
        data = None
        if info["filtered"]:
            data = stack.evaluate(raw, valid, fs=sample_rate(p), records=p.record_ids,
                                  check=token.check, progress=(lambda i,n: progress(i,2*n)) if progress else None)
        token.check()
        if suffix == ".npz":
            arrays = dict(original=raw, valid=valid, record_id=p.record_ids,
                          time_ns=instrument_time(p))
            if data is not None:
                arrays.update(processed=data, processed_valid=np.isfinite(data))
            c = p.coordinates
            if c is not None:
                arrays.update(x=c.x, y=c.y, horizontal_valid=c.horizontal_valid)
                info.update(source_crs=c.crs, x_unit=c.x_unit, y_unit=c.y_unit)
                if c.z is not None:
                    arrays.update(z=c.z)
                    info.update(z_unit=c.z_unit, vertical_reference=c.vertical_reference)
            for i,axis in enumerate(p.trace_axes):
                key = f"trace_axis_{i}"
                arrays[key] = axis.values
                info[key] = dict(kind=str(axis.kind),unit=axis.unit,reference=axis.reference)
            arrays["metadata_json"] = np.asarray(json.dumps(info,allow_nan=False))
            import zipfile
            with zipfile.ZipFile(q,"w",compression=zipfile.ZIP_DEFLATED,allowZip64=True) as archive:
                for i,(key,array) in enumerate(arrays.items(),1):
                    token.check()
                    with archive.open(key+".npy","w",force_zip64=True) as stream:
                        np.lib.format.write_array(stream,np.asarray(array),allow_pickle=False)
                    if progress:progress(len(arrays)+i,2*len(arrays))
        else:
            from PIL import Image, PngImagePlugin
            if levels is None:
                raise ValueError("GPR PNG requires the current display levels.")
            info.update(records=p.record_ids.tolist(), palette=palette, inverse=bool(inverse),
                        levels=list(map(float,levels)),nodata="transparent")
            fields = PngImagePlugin.PngInfo()
            fields.add_text("EchoDZPRO",json.dumps(info,allow_nan=False))
            ns,nt = p.shape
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
    return _atomic(path,write,token)
