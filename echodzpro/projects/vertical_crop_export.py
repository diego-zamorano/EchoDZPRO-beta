"""Transactional SEG-Y publication and verified picking restoration for vertical crops."""
from dataclasses import replace
from pathlib import Path
import base64
import json
import os
import tempfile
import numpy as np

from echodzpro.domain import AxisKind, Modality
from echodzpro.picking.files import load_picking, save_picking
from echodzpro.projects.storage import encode, fingerprint, unique, MAX_MANIFEST_BYTES
from echodzpro.projects.equidistance_export import _source_check
from echodzpro.readers.io import ByteSource, CancellationToken


def provenance_path(path):
    return Path(str(path)+'.verticalcrop.json')


def picking_path(path):
    return Path(path).with_suffix('.epick')


def _same_sample_axes(left,right):
    if len(left)!=len(right):return False
    scale={'s':1e9,'ms':1e6,'us':1e3,'ns':1.}
    for a,b in zip(left,right):
        if a.kind!=b.kind:return False
        if a.kind is AxisKind.TWO_WAY_TIME and a.unit in scale and b.unit in scale:
            av=np.asarray(a.values,dtype=float)*scale[a.unit];bv=np.asarray(b.values,dtype=float)*scale[b.unit]
            if av.shape!=bv.shape or av.size<2:return False
            tol=max(abs(av[1]-av[0])*1e-8,np.finfo(float).eps*max(1.,np.max(np.abs(av)))*16)
            if not np.allclose(av,bv,rtol=0,atol=tol):return False
        elif a.unit!=b.unit or not np.array_equal(a.values,b.values,equal_nan=True):return False
    return True


def publish_vertical_crop(entry, result, destination, *, catalog, stack, source_crs=None,
                          token=None, progress=None, budget=1024**3, cache_directory=None,
                          overwrite_state=None):
    """Stage crop and verify scientific data before publishing any file."""
    from echodzpro.vertical_crop import VerticalCropResult, remap_catalog
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.qt_overwrite import publish_outputs
    token=token or CancellationToken()
    if not isinstance(result,VerticalCropResult):raise TypeError('Expected a vertical crop result.')
    if (entry.profile.source.sha256!=result.source_sha256 or
            entry.profile.source.stream!=result.source_stream):
        raise ValueError('Original profile changed.')
    dest=Path(destination).absolute(); side=provenance_path(dest); pick=picking_path(dest)
    if dest.suffix.lower() not in ('.sgy','.segy'):raise ValueError('Choose a SEG-Y file.')
    if not dest.parent.is_dir():raise ValueError('The destination directory does not exist.')
    files=(dest,side,pick)
    if any(path==Path(entry.path).absolute() or (path.exists() and os.path.samefile(path,entry.path)) for path in files):
        raise ValueError('Cannot replace the original recording.')
    # Replacing a product from another operation while leaving its sidecar
    # behind would make the new SEG-Y fail identity validation on import.
    # Never remove or silently replace another operation's provenance.
    from .equidistance_export import provenance_path as equidistance_path
    from .merge import archive_path as merge_path
    if any(p.exists() or p.is_symlink() for p in (equidistance_path(dest),merge_path(dest))):
        raise ValueError('Destination has existing merge or equidistance metadata; choose another filename.')
    if overwrite_state is None:
        if any(p.exists() or p.is_symlink() for p in files):raise FileExistsError('An output file already exists.')
        overwrite_state={p:None for p in files}
    if set(overwrite_state)!=set(files):raise ValueError('Output confirmation is incomplete.')
    _source_check(entry,token)
    derived=result.profile;seismic=derived.modality is Modality.SEISMICS
    if not seismic and dest.suffix.lower()!='.sgy':raise ValueError('Choose a .sgy destination for radar.')
    if seismic:
        # The writer uses Float32. Do not silently quantize amplitudes.
        for start in range(0,derived.shape[1],64):
            token.check();sl=slice(start,start+64);v=derived.amplitudes[:,sl];mask=derived.valid_mask[:,sl]
            cast=v.astype(np.float32)
            if not np.isfinite(cast[mask]).all() or not np.array_equal(v[mask],cast[mask]):
                raise ValueError('Seismic SEG-Y Float32 cannot preserve these cropped amplitudes exactly.')
    with tempfile.TemporaryDirectory(prefix='.vertical-crop-',dir=dest.parent) as tmp:
        tmp=Path(tmp);stage=tmp/dest.name
        if seismic:
            from echodzpro.segy_export import export_segy,seismic_export_revision
            export_segy(derived,stage,baked_stack=stack if any(l.visible for l in stack.layers) else None,
                        source_crs=source_crs,token=token,progress=progress,revision=seismic_export_revision(derived))
        else:
            from echodzpro.radar_products import export_radar
            export_radar(derived,stage,source_crs=source_crs,token=token,progress=progress)
        loaded=import_recording(stage,token=token,cache_directory=cache_directory,max_profile_bytes=budget).project.entries[0]
        q=loaded.profile
        if q.modality!=derived.modality or q.shape!=derived.shape or not np.array_equal(q.record_ids,derived.record_ids):
            raise ValueError('Vertical crop SEG-Y readback geometry differs.')
        if not _same_sample_axes(q.sample_axes,derived.sample_axes):
            raise ValueError('Vertical crop SEG-Y time calibration changed.')
        for start in range(0,q.shape[1],64):
            token.check();sl=slice(start,start+64);mask=derived.valid_mask[:,sl]
            if not np.array_equal(q.valid_mask[:,sl],mask):raise ValueError('SEG-Y validity mask changed.')
            if not np.array_equal(q.amplitudes[:,sl][mask],derived.amplitudes[:,sl][mask]):
                raise ValueError('SEG-Y samples changed on readback.')
        a,b=derived.coordinates,q.coordinates
        if (a is None)!=(b is None):raise ValueError('SEG-Y navigation presence changed.')
        if a is not None:
            if (a.x_unit,a.y_unit,a.crs or source_crs,a.z_unit,a.vertical_reference)!=(b.x_unit,b.y_unit,b.crs,b.z_unit,b.vertical_reference):
                raise ValueError('SEG-Y coordinate reference changed.')
            for key in ('x','y','z'):
                av,bv=getattr(a,key),getattr(b,key)
                if (av is None)!=(bv is None) or (av is not None and not np.array_equal(av,bv,equal_nan=True)):
                    raise ValueError('SEG-Y navigation changed on readback.')
        if len(q.trace_axes)!=len(derived.trace_axes) or any(
                (a.kind,a.unit,a.reference)!=(b.kind,b.unit,b.reference) or not np.array_equal(a.values,b.values,equal_nan=True)
                for a,b in zip(q.trace_axes,derived.trace_axes)):
            raise ValueError('SEG-Y per-trace metadata changed on readback.')
        mapped,omitted=remap_catalog(catalog,result,q,token=token)
        staged_pick=tmp/pick.name
        has_picks=any(h.picks for h in mapped.horizons)
        picking_hash=None
        if has_picks:
            save_picking(mapped,staged_pick);load_picking(q,staged_pick)
            picking_hash=ByteSource(staged_pick).sha256(token=token)
        payload=dict(format='EchoDZPRO vertical crop',schema=1,output_sha256=q.source.sha256,
            output_fingerprint=fingerprint(q),picking_sha256=picking_hash,
            source_sha256=result.source_sha256,source_stream=result.source_stream,
            source_name=Path(entry.path).name,start_index=result.start_index,stop_index=result.stop_index,
            actual_start=result.actual_start,actual_end=result.actual_end,unit=result.unit,
            source_time_reference=next((a.reference for a in entry.profile.sample_axes if a.kind is AxisKind.TWO_WAY_TIME),None),
            omitted_picks=omitted,source_header_sha256=result.source_header_sha256,
            source_header_sources=result.source_header_sources,source_navigation_sha256=result.source_navigation_sha256,
            source_trace_headers_b64=None if result.source_trace_headers is None else base64.b64encode(result.source_trace_headers).decode('ascii'),
            visible_processing=stack.dump(),seismic_storage='IEEE Float32' if seismic else 'IEEE Float64')
        raw=encode(payload)
        if len(raw)>MAX_MANIFEST_BYTES:raise ValueError('Vertical crop provenance exceeds its metadata budget.')
        staged_side=tmp/side.name
        with staged_side.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        _source_check(entry,token);token.check()
        if any(p.exists() or p.is_symlink() for p in (equidistance_path(dest),merge_path(dest))):
            raise ValueError('Conflicting merge or equidistance metadata appeared; export cancelled.')
        pairs=[(stage,dest),(staged_side,side)]
        if has_picks:pairs.append((staged_pick,pick))
        publish_outputs(pairs,overwrite_state,tmp,token)
    return dest,(pick if has_picks else None),side,omitted


def restore_vertical_crop_entry(entry,path):
    """Restore SHA-bound generated picks after directly importing the SEG-Y."""
    side=provenance_path(path)
    if not side.exists():return entry
    with side.open('rb') as f:raw=f.read(MAX_MANIFEST_BYTES+1)
    if len(raw)>MAX_MANIFEST_BYTES:raise ValueError('Vertical crop metadata exceeds its budget.')
    try:
        meta=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Invalid number.')))
        if (meta.get('format')!='EchoDZPRO vertical crop' or meta.get('schema')!=1 or
                meta.get('output_sha256')!=entry.profile.source.sha256 or
                meta.get('output_fingerprint')!=fingerprint(entry.profile)):
            raise ValueError('Vertical crop metadata does not match the recording.')
        digest=meta.get('picking_sha256')
        if digest is None:return entry
        if not isinstance(digest,str) or len(digest)!=64:raise ValueError('Invalid vertical crop picking identity.')
        path=picking_path(path)
        if ByteSource(path).sha256()!=digest:raise ValueError('Vertical crop picking file changed.')
        return replace(entry,catalog=load_picking(entry.profile,path))
    except (ValueError,KeyError,TypeError,OSError,RecursionError) as exc:
        raise ValueError('Invalid vertical crop provenance or picking: '+str(exc)) from exc
