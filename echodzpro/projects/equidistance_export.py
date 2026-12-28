"""Publish and restore a validated equidistant SEG-Y product and its picking.

The selected visible processing is baked before resampling; the acquisition
is never edited. A SHA-bound data-only sidecar records the mapping and recipe.
"""
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
import base64
import hashlib
import json
import os
import tempfile

import numpy as np

from echodzpro.domain import Modality
from echodzpro.domain.arrays import decode_grid
from echodzpro.equidistant import EquidistantResult
from echodzpro.picking import PickingCatalog, Pick, Provenance
from echodzpro.picking.files import load_picking, save_picking
from echodzpro.projects.storage import encode, fingerprint, unique, MAX_MANIFEST_BYTES
from echodzpro.readers.io import ByteSource, CancellationToken


def _source_check(entry, token):
    source=ByteSource(entry.path)
    if source.sha256(token=token)!=entry.profile.source.sha256:
        raise ValueError('The original recording changed since import.')
    profile=entry.profile
    if profile.source.stream.startswith('reflex:'):
        from echodzpro.readers.seismic_extended import reflex_info
        reference=profile.sample_axes[0].reference
        if not isinstance(reference,str) or not reference.endswith(reflex_info(entry.path)['header_sha']):
            raise ValueError('The ReflexW companion header changed since import.')
    if profile.companion_sha256 and profile.source.stream!='air:segy':
        from echodzpro.readers.seismic_extended import reflex_header
        header=reflex_header(entry.path)
        if header is None or ByteSource(header).sha256(token=token)!=profile.companion_sha256:
            raise ValueError('The radar companion header changed since import.')


def prepare_visible_data(profile, stack, *, budget=1024**3, cache_directory=None,
                         token=None, progress=None):
    """Evaluate the selected processing on native geometry before resampling."""
    token=token or CancellationToken()
    if type(budget) is not int or budget<=0:raise ValueError('Invalid processing budget.')
    stack.validate_profile(profile)
    if not any(layer.visible for layer in stack.layers):return None
    from echodzpro.filters1d import sample_rate
    cells=profile.shape[0]*profile.shape[1]
    token.check()
    if progress:progress('Evaluating visible processing',0,1)
    if stack.radar_grid:
        # Radar neighbourhood/migration operations require their full grid.
        if cells*40>budget:raise ValueError('Visible radar processing exceeds the memory budget.')
        data=stack.evaluate(profile.amplitudes,profile.valid_mask,fs=sample_rate(profile),
                            records=profile.record_ids,profile=profile,check=token.check)
    else:
        if cache_directory is None and cells*16>budget:
            raise ValueError('Visible processing exceeds memory budget; choose disk cache.')
        from echodzpro.spatial import grid
        data=decode_grid(profile.shape,np.float64,cache_directory)
        grid(stack,profile,np.arange(profile.shape[0]),np.arange(profile.shape[1]),out=data,check=token.check)
    token.check()
    if progress:progress('Evaluating visible processing',1,1)
    return data


def remap_catalog(catalog, result, output, *, token=None):
    """Map measured picks, marking values interpolated between picked traces."""
    if not isinstance(catalog,PickingCatalog) or not isinstance(result,EquidistantResult):
        raise TypeError('Expected a picking catalog and equidistant result.')
    token=token or CancellationToken()
    source=catalog.profile
    if source.source.sha256!=result.source_sha256 or source.source.stream!=result.source_stream:
        raise ValueError('Picking catalog does not belong to the original profile.')
    if output.shape[1]!=len(result.left):raise ValueError('Output geometry differs from mapping.')
    base=PickingCatalog(output);horizons=[]
    for horizon in catalog.horizons:
        picks={}
        for j,(left,right,weight) in enumerate(zip(result.left,result.right,result.weights)):
            if j%2048==0:token.check()
            left,right=int(left),int(right)
            if left<0 or right<0:continue
            a=horizon.picks.get(source.key_at(left))
            if a is None:continue
            if left==right:
                value=a
            else:
                b=horizon.picks.get(source.key_at(right))
                if b is None:continue
                # Interpolated picks are explicitly inferred; uncertainty is
                # not fabricated or copied from either endpoint.
                value=Pick.for_profile(output,(1-float(weight))*a.value+float(weight)*b.value,
                                       Provenance.INTERPOLATED)
            if base._supports(j,value.value,output.valid_mask):picks[output.key_at(j)]=value
        horizons.append(replace(horizon,picks=MappingProxyType(picks)))
    return base._copy(horizons=tuple(horizons),active_id=catalog.active_id,
                      next_id=catalog.next_id,revision=catalog.revision)


def provenance_path(path):return Path(str(path)+'.equidistance.json')
def picking_path(path):return Path(path).with_suffix('.epick')


def _json_numbers(values):
    return [float(v) if np.isfinite(v) else None for v in values]


def publish_equidistant(entry, result, destination, *, catalog, stack, source_crs=None,
                        token=None, progress=None, budget=1024**3, cache_directory=None,
                        overwrite_state=None):
    """Stage, read back, verify and publish SEG-Y, mapping and optional picking."""
    token=token or CancellationToken()
    if not isinstance(result,EquidistantResult):raise TypeError('Expected an equidistant result.')
    if entry.profile.source.sha256!=result.source_sha256:raise ValueError('Original profile changed.')
    dest=Path(destination).absolute();side=provenance_path(dest);pick=picking_path(dest)
    if dest.suffix.lower() not in ('.sgy','.segy'):raise ValueError('Choose a SEG-Y file.')
    if not dest.parent.is_dir():raise ValueError('The destination directory does not exist.')
    files=(dest,side,pick)
    if any(path==Path(entry.path).absolute() or (path.exists() and os.path.samefile(path,entry.path)) for path in files):
        raise ValueError('Cannot replace the original recording.')
    if overwrite_state is None:
        if any(p.exists() or p.is_symlink() for p in files):raise FileExistsError('An output file already exists.')
        overwrite_state={p:None for p in files}
    if set(overwrite_state)!=set(files):raise ValueError('Output confirmation is incomplete.')
    _source_check(entry,token)
    derived=result.profile;seismic=derived.modality is Modality.SEISMICS
    if not seismic and dest.suffix.lower()!='.sgy':
        raise ValueError('Choose a .sgy destination for radar.')
    # Seismic writer is IEEE Float32. Nearest must not silently lose native or
    # previously processed samples; interpolation is explicitly Float32.
    if seismic and result.method=='nearest':
        for start in range(0,derived.shape[1],64):
            token.check();sl=slice(start,start+64);v=derived.amplitudes[:,sl];m=derived.valid_mask[:,sl]
            f=v.astype(np.float32)
            if not np.isfinite(f[m]).all() or not np.array_equal(v[m],f[m]):
                raise ValueError('Nearest output cannot preserve these amplitudes exactly in seismic Float32 SEG-Y.')
    with tempfile.TemporaryDirectory(prefix='.equidistant-',dir=dest.parent) as tmp:
        tmp=Path(tmp);stage=tmp/dest.name
        if seismic:
            from echodzpro.segy_export import export_segy,seismic_export_revision
            export_segy(derived,stage,baked_stack=stack if any(l.visible for l in stack.layers) else None,
                        source_crs=source_crs,token=token,progress=progress,revision=seismic_export_revision(derived))
        else:
            from echodzpro.radar_products import export_radar
            export_radar(derived,stage,source_crs=source_crs,token=token,progress=progress)
        from echodzpro.readers.rsd_project import import_recording
        loaded=import_recording(stage,token=token,cache_directory=cache_directory,max_profile_bytes=budget).project.entries[0]
        q=loaded.profile
        if q.modality!=derived.modality or q.shape!=derived.shape or not np.array_equal(q.record_ids,derived.record_ids):
            raise ValueError('Equidistant SEG-Y readback geometry differs.')
        if len(q.sample_axes)!=len(derived.sample_axes) or any(
                a.kind!=b.kind or a.unit!=b.unit or not np.array_equal(a.values,b.values,equal_nan=True)
                for a,b in zip(q.sample_axes,derived.sample_axes)):
            raise ValueError('Equidistant SEG-Y time calibration changed.')
        for start in range(0,q.shape[1],64):
            token.check();sl=slice(start,start+64);mask=derived.valid_mask[:,sl]
            if not np.array_equal(q.valid_mask[:,sl],mask):raise ValueError('SEG-Y validity mask changed.')
            expected=derived.amplitudes[:,sl][mask]
            expected=expected.astype(np.float32 if seismic else np.float64)
            if not np.array_equal(q.amplitudes[:,sl][mask],expected):raise ValueError('SEG-Y samples changed on readback.')
        a,b=derived.coordinates,q.coordinates
        if a is None or b is None or (a.x_unit,a.y_unit,a.crs,a.z_unit,a.vertical_reference)!=(b.x_unit,b.y_unit,b.crs,b.z_unit,b.vertical_reference):
            raise ValueError('SEG-Y coordinate reference changed.')
        for key in ('x','y','z'):
            av,bv=getattr(a,key),getattr(b,key)
            if (av is None)!=(bv is None) or (av is not None and not np.array_equal(av,bv,equal_nan=True)):
                raise ValueError('SEG-Y navigation changed on readback.')
        if len(q.trace_axes)!=len(derived.trace_axes) or any(
                (a.kind,a.unit,a.reference)!=(b.kind,b.unit,b.reference) or not np.array_equal(a.values,b.values,equal_nan=True)
                for a,b in zip(q.trace_axes,derived.trace_axes)):
            raise ValueError('SEG-Y per-trace metadata changed on readback.')
        mapped=remap_catalog(catalog,result,q,token=token)
        staged_pick=tmp/pick.name
        has_picks=any(h.picks for h in mapped.horizons)
        picking_hash=None
        if has_picks:
            save_picking(mapped,staged_pick)
            load_picking(q,staged_pick)
            picking_hash=ByteSource(staged_pick).sha256(token=token)
        payload=dict(format='EchoDZPRO equidistance',schema=1,output_sha256=q.source.sha256,
            output_fingerprint=fingerprint(q),picking_sha256=picking_hash,
            source_sha256=result.source_sha256,source_stream=result.source_stream,
            source_name=Path(entry.path).name,source_records=result.source_records.tolist(),
            left=result.left.tolist(),right=result.right.tolist(),weights=_json_numbers(result.weights),
            nominal_distance_m=_json_numbers(result.nominal_distance),spacing_m=result.spacing_m,
            method=result.method,max_gap_m=result.max_gap_m,note=result.note,
            source_header_sha256=result.source_header_sha256,source_header_sources=result.source_header_sources,
            source_navigation_sha256=result.source_navigation_sha256,
            source_trace_headers_b64=None if result.source_trace_headers is None else base64.b64encode(result.source_trace_headers).decode('ascii'),
            visible_processing=stack.dump(),seismic_storage='IEEE Float32' if seismic else 'IEEE Float64')
        raw=encode(payload)
        if len(raw)>MAX_MANIFEST_BYTES:raise ValueError('Equidistant provenance exceeds the metadata budget.')
        staged_side=tmp/side.name
        with staged_side.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        _source_check(entry,token);token.check()
        pairs=[(stage,dest),(staged_side,side)]
        if has_picks:pairs.append((staged_pick,pick))
        from echodzpro.ui.qt_overwrite import publish_outputs
        publish_outputs(pairs,overwrite_state,tmp,token)
    return dest,(pick if has_picks else None),side


def restore_equidistant_entry(entry, path):
    """Restore a SHA-bound generated picking after importing an output SEG-Y."""
    side=provenance_path(path)
    if not side.exists():return entry
    with side.open('rb') as f:raw=f.read(MAX_MANIFEST_BYTES+1)
    if len(raw)>MAX_MANIFEST_BYTES:raise ValueError('Equidistant metadata exceeds its budget.')
    try:
        meta=json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Invalid number.')))
        if (meta.get('format')!='EchoDZPRO equidistance' or meta.get('schema')!=1 or
                meta.get('output_sha256')!=entry.profile.source.sha256 or
                meta.get('output_fingerprint')!=fingerprint(entry.profile)):
            raise ValueError('Equidistant metadata does not match the recording.')
        digest=meta.get('picking_sha256')
        if digest is None:return entry
        if not isinstance(digest,str) or len(digest)!=64:raise ValueError('Invalid equidistant picking identity.')
        path=picking_path(path)
        if ByteSource(path).sha256()!=digest:raise ValueError('Equidistant picking file changed.')
        return replace(entry,catalog=load_picking(entry.profile,path))
    except (ValueError,KeyError,TypeError,OSError,RecursionError) as exc:
        raise ValueError('Invalid equidistant provenance or picking: '+str(exc)) from exc
