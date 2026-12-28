"""Conservative merge of compatible radar profiles into verified radar SEG-Y."""
import hashlib
import base64
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from echodzpro.domain import Axis, Modality, NativeCoordinates, Profile, SourceIdentity
from echodzpro.radar_products import export_radar
from echodzpro.readers.io import CancellationToken, ByteSource, SourceChanged
from echodzpro.readers.rsd_project import import_recording


def read_merge_provenance(path):
    """Read checksum-protected provenance from an EchoDZPRO radar SEG-Y."""
    from echodzpro.radar_segy import layout, END_TEXT, TEXT_BLOCK, STANZA
    path = Path(path)
    with path.open('rb') as file:
        head = file.read(3600)
        _, traces, _, start = layout(head, path.stat().st_size)
        extended = file.read(start-3600)
    if extended[-TEXT_BLOCK:].startswith(END_TEXT):
        extended = extended[:-TEXT_BLOCK]
    prefix, fields = extended.split(b'\n', 1)
    if prefix.strip() != STANZA:
        raise ValueError('Missing radar metadata.')
    payload = base64.b64decode(b''.join(line.removeprefix(b'#').strip() for line in fields.splitlines()), validate=True)
    if hashlib.sha256(payload).hexdigest().encode() != head[416:480]:
        raise ValueError('Radar metadata checksum mismatch.')
    rows = json.loads(payload).get('merge_provenance')
    if not isinstance(rows,list) or len(rows)<2 or sum(len(r['record_ids']) for r in rows)!=traces:
        raise ValueError('Invalid radar merge provenance.')
    return rows


def merge_radar(entries, intervals, destination, *, token=None, max_bytes=512*1024**2, source_crs=None, reverse=None):
    """Merge half-open trace intervals; reject metadata that cannot be represented.

    No spatial gap filling or coordinate interpolation is performed. The return
    value includes the original source identities and record IDs by segment.
    """
    token = token or CancellationToken()
    entries, intervals = tuple(entries), tuple(intervals)
    reverse = (False,) * len(entries) if reverse is None else tuple(reverse)
    if len(reverse)!=len(entries) or any(type(value) is not bool for value in reverse):
        raise ValueError('Each profile requires a valid direction.')
    if len(entries) < 2 or len(entries) != len(intervals):
        raise ValueError('Select at least two profiles and one interval for each.')
    profiles = [e.profile for e in entries]
    sources = []
    for entry in entries:
        source = ByteSource(entry.path)
        if source.sha256(token=token) != entry.profile.source.sha256:
            raise SourceChanged('Radar source differs from the imported recording.')
        sources.append((source, entry.profile.source.sha256))
        if entry.profile.companion_sha256 is not None and entry.profile.source.stream != 'air:segy':
            from echodzpro.readers.seismic_extended import reflex_header
            companion = reflex_header(entry.path)
            if companion is None:
                raise SourceChanged('Radar companion header is unavailable.')
            header = ByteSource(companion)
            if header.sha256(token=token) != entry.profile.companion_sha256:
                raise SourceChanged('Radar companion header has changed.')
            sources.append((header, entry.profile.companion_sha256))
    first = profiles[0]
    if first.modality not in (Modality.GPR, Modality.AIRBORNE):
        raise ValueError('Select radar profiles of the same modality.')
    parts = []
    for p, interval in zip(profiles, intervals):
        token.check()
        a, b = interval
        if not isinstance(a, int) or not isinstance(b, int) or not 0 <= a < b <= p.shape[1]:
            raise ValueError('Invalid trace interval.')
        if (p.modality != first.modality or p.amplitude_unit != first.amplitude_unit
                or p.shape[0] != first.shape[0] or len(p.sample_axes) != 1
                or p.sample_axes[0].kind != first.sample_axes[0].kind
                or p.sample_axes[0].unit != first.sample_axes[0].unit
                or p.sample_axes[0].reference != first.sample_axes[0].reference
                or not np.array_equal(p.sample_axes[0].values, first.sample_axes[0].values)):
            raise ValueError('Radar modality, amplitude units or sample axes differ.')
        if ((p.trace_headers is None) != (first.trace_headers is None)
                or p.segy_delays_ms is not None or p.navigation_sha256 is not None):
            raise ValueError('Merge cannot preserve this radar source metadata or per-trace delay.')
        if len(p.trace_axes) != len(first.trace_axes) or any(
                (x.kind,x.unit,x.reference) != (y.kind,y.unit,y.reference)
                for x,y in zip(p.trace_axes,first.trace_axes)):
            raise ValueError('Trace axis metadata differ.')
        c, ref = p.coordinates, first.coordinates
        if (c is None) != (ref is None):
            raise ValueError('All profiles must have equivalent coordinate metadata.')
        if c is not None and ((c.x_unit,c.y_unit,c.crs,c.z_unit,c.vertical_reference) !=
                              (ref.x_unit,ref.y_unit,ref.crs,ref.z_unit,ref.vertical_reference)
                              or (c.z is None) != (ref.z is None)):
            raise ValueError('Coordinate systems or vertical references differ.')
        parts.append((p,a,b))
    count = sum(b-a for _,a,b in parts)
    if first.shape[0]*count*32 > max_bytes:
        raise ValueError('Radar merge exceeds memory budget.')
    order = [np.arange(b-1,a-1,-1) if rev else np.arange(a,b) for (_,a,b),rev in zip(parts,reverse)]
    records = [{'sha256':p.source.sha256,'stream':p.source.stream,'companion_sha256':p.companion_sha256,
                'trace_header_sources':None if p.trace_header_sources is None else [p.trace_header_sources[i] for i in indices],
                'sample_reference':p.sample_axes[0].reference,
                'record_ids':p.record_ids[indices].tolist(), 'direction':'reverse' if rev else 'forward'}
               for (p,a,b),indices,rev in zip(parts,order,reverse)]
    source = SourceIdentity(hashlib.sha256(json.dumps(records,sort_keys=True).encode()).hexdigest(), 'merge:radar')
    amps=np.concatenate([p.amplitudes[:,idx] for (p,_,_),idx in zip(parts,order)],axis=1)
    valid=np.concatenate([p.valid_mask[:,idx] for (p,_,_),idx in zip(parts,order)],axis=1)
    axes=[Axis(axis.kind,np.concatenate([p.trace_axes[i].values[idx] for (p,_,_),idx in zip(parts,order)]),axis.unit,axis.reference)
          for i,axis in enumerate(first.trace_axes)]
    coords=None
    if first.coordinates is not None:
        c=first.coordinates
        x=np.concatenate([p.coordinates.x[idx] for (p,_,_),idx in zip(parts,order)]); y=np.concatenate([p.coordinates.y[idx] for (p,_,_),idx in zip(parts,order)])
        z=None if c.z is None else np.concatenate([p.coordinates.z[idx] for (p,_,_),idx in zip(parts,order)])
        coords=NativeCoordinates(x,y,x_unit=c.x_unit,y_unit=c.y_unit,crs=c.crs,z=z,z_unit=c.z_unit,vertical_reference=c.vertical_reference)
    headers = None if first.trace_headers is None else b''.join(p.trace_headers[int(i)*154:(int(i)+1)*154] for (p,_,_),idx in zip(parts,order) for i in idx)
    header_sources = None if headers is None else tuple(
        p.trace_header_sources[int(i)] if p.trace_header_sources is not None else p.companion_sha256
        for (p,_,_),idx in zip(parts,order) for i in idx)
    profile=Profile(source=source,modality=first.modality,amplitudes=amps,valid_mask=valid,
                    record_ids=np.arange(count),amplitude_unit=first.amplitude_unit,
                    sample_axes=first.sample_axes,trace_axes=axes,coordinates=coords,
                    trace_headers=headers,trace_header_sources=header_sources)
    dest=Path(destination).absolute()
    if dest.suffix.lower() not in ('.sgy','.segy') or dest.exists():
        raise ValueError('Choose a new SEG-Y destination.')
    with TemporaryDirectory(prefix='.radar-merge-',dir=dest.parent) as tmp:
        staged=Path(tmp)/'merged.sgy'
        export_radar(profile,staged,token=token,merge_provenance=records,source_crs=source_crs)
        q=import_recording(staged,token=token).project.entries[0].profile
        if q.modality != profile.modality or q.shape != profile.shape or not np.array_equal(q.valid_mask,valid):
            raise ValueError('Merged radar verification failed.')
        if not np.array_equal(q.amplitudes[valid],amps[valid]):
            raise ValueError('Merged radar sample verification failed.')
        if read_merge_provenance(staged) != records:
            raise ValueError('Merged radar provenance verification failed.')
        if q.trace_headers != headers or q.trace_header_sources != header_sources:
            raise ValueError('Merged radar trace headers or companion identity differ.')
        if not np.array_equal(q.sample_axes[0].values,profile.sample_axes[0].values):
            raise ValueError('Merged radar sample axis verification failed.')
        if len(q.trace_axes)!=len(axes) or any(not np.array_equal(x.values,y.values,equal_nan=True)
                                               for x,y in zip(q.trace_axes,axes)):
            raise ValueError('Merged radar trace axis verification failed.')
        if (q.coordinates is None)!=(coords is None):
            raise ValueError('Merged radar coordinate verification failed.')
        if coords is not None:
            c=q.coordinates
            if (c.x_unit,c.y_unit,c.crs,c.z_unit,c.vertical_reference)!=(coords.x_unit,coords.y_unit,coords.crs or source_crs,coords.z_unit,coords.vertical_reference):
                raise ValueError('Merged radar coordinate reference verification failed.')
            if not np.array_equal(c.x,coords.x,equal_nan=True) or not np.array_equal(c.y,coords.y,equal_nan=True):
                raise ValueError('Merged radar coordinate values verification failed.')
            if coords.z is not None and (c.z is None or not np.array_equal(c.z,coords.z,equal_nan=True)):
                raise ValueError('Merged radar elevation verification failed.')
        for original,digest in sources:
            if original.sha256(token=token) != digest:
                raise SourceChanged('Radar source changed during merge.')
        token.check(); os.link(staged,dest)
    return dest, records
