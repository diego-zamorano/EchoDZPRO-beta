"""Bounded, optional full-trace picking snapshots for a future 3D cut.

This module only prepares and validates transfer data. It does not alter mesh
geometry or enable a GUI. Original and processed curtains of an entry share
one snapshot only when their conversion parameters and native references match.
"""
import json
import hashlib
import math
import re
import numpy as np

from echodzpro.domain import Modality
from .geometry import SceneError
from .picking_cut_values import prepare_cut_picking,view_token

MAX_CUT_SAMPLES=200000
MAX_CUT_BYTES=2*1024*1024
MAX_CUT_HORIZONS=128


def _record_ids_digest(records):
    """Link the ordered IDs to each curtain; not authentication of the sender."""
    encoded=json.dumps(records,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode('ascii')
    return hashlib.sha256(encoded).hexdigest()


def _context(curtain,entry,airborne_timing):
    modality=str(entry.profile.modality)
    if curtain.get('modality','Seismics')!=modality or curtain.get('entry_id')!=entry.id or curtain.get('reference_z_m')!=0:
        raise SceneError('Curtain identity or native reference differs from the entry.')
    if modality=='Seismics':
        return dict(velocity_m_s=curtain.get('velocity_m_s'),
                    bottom_horizon_id=curtain.get('bottom_horizon_id'),
                    sediment_velocity_m_s=curtain.get('sediment_velocity_m_s'))
    if modality in ('Traditional','ClearVu'):
        return {}
    if modality=='GPR':
        return dict(velocity_m_s=curtain.get('velocity_m_s'),radar_mode=curtain.get('radar_mode'),
                    zero_ns=curtain.get('zero_ns'),offset_m=curtain.get('offset_m'))
    if modality=='Airborne radar':
        timing=(airborne_timing or {}).get(entry.id,('stored_axis',None))
        if not isinstance(timing,(tuple,list)) or len(timing) not in (2,5):
            raise SceneError('The captured airborne timing context is unavailable.')
        expected_provenance=timing[1]
        if timing[0]=='stored_axis' and expected_provenance is None:
            expected_provenance='Provisional stored instrument time; no topographic interpretation'
        elif isinstance(expected_provenance,str):
            expected_provenance=expected_provenance.strip()
        if timing[0]!=curtain.get('delay_mode') or expected_provenance!=curtain.get('delay_provenance'):
            raise SceneError('The captured airborne timing does not match the curtain.')
        context=dict(velocity_m_s=curtain.get('velocity_m_s'),delay_mode=curtain.get('delay_mode'),
                     delay_provenance=curtain.get('delay_provenance'))
        if curtain.get('airborne_reference')=='surface_relative':
            if (entry.surface_reference is None or len(timing)!=5 or timing[2]!='surface_relative'
                    or timing[3] is not entry.surface_reference or timing[4]!=entry.surface_csv_sha256):
                raise SceneError('The matching airborne surface reference is unavailable.')
            context.update(surface_reference=entry.surface_reference,surface_provenance=curtain.get('surface_provenance'))
        elif curtain.get('airborne_reference') is not None:
            raise SceneError('Unknown airborne curtain reference.')
        elif len(timing)!=2:
            raise SceneError('The captured surface mode does not match the curtain.')
        return context
    raise SceneError('This modality does not support picking-based cuts.')


def prepare_cut_pickings(entries,curtains,*,airborne_timing=None,check=None,max_samples=MAX_CUT_SAMPLES,max_bytes=MAX_CUT_BYTES):
    """Return ``(snapshots, notices)`` without changing supplied entries.

    Individual invalid/over-budget files are omitted and reported. ``curtains``
    get a view-token field only after that entry's complete snapshot succeeds.
    Cancellation exceptions are not converted into omissions.
    """
    if type(max_samples) is not int or max_samples<1 or max_samples>MAX_CUT_SAMPLES or type(max_bytes) is not int or not 1024<=max_bytes<=MAX_CUT_BYTES:
        raise SceneError('Invalid picking snapshot budget.')
    check=check or (lambda:None);by_id={entry.id:entry for entry in entries}
    grouped={}
    for curtain in curtains:
        entry_id=curtain.get('entry_id')
        if entry_id in by_id:grouped.setdefault(entry_id,[]).append(curtain)
    snapshots=[];notices=[];used=0;size_used=2
    for entry_id,variants in grouped.items():
        check();entry=by_id[entry_id];catalog=entry.catalog
        if catalog is None:continue
        candidates=[h for h in catalog.horizons if h.picks]
        if not candidates:continue
        try:
            n=entry.profile.shape[1]
            if len(candidates)>MAX_CUT_HORIZONS or used+n*len(candidates)>max_samples:
                raise SceneError('Picking trace budget exceeded.')
            contexts=[_context(c,entry,airborne_timing) for c in variants]
            if any(c.get('vertical_reference')!=variants[0].get('vertical_reference') for c in variants):
                raise SceneError('Curtain variants have different native references.')
            if any(c!=contexts[0] for c in contexts[1:]):
                raise SceneError('Curtain variants have different conversions.')
            context=contexts[0]
            token=view_token(entry.profile,check=check)
            source=entry.profile.source
            snapshot=dict(entry_id=entry_id,modality=str(entry.profile.modality),view_token=token,
                          source_sha256=source.sha256,source_stream=source.stream,trace_count=n,
                          record_ids=[int(i) for i in entry.profile.record_ids],
                          reference=variants[0]['vertical_reference'],conversion=None,horizons=[])
            snapshot['record_ids_sha256']=_record_ids_digest(snapshot['record_ids'])
            for horizon in candidates:
                check()
                try:
                    cut=prepare_cut_picking(entry,horizon.id,expected_entry_id=entry_id,
                        expected_view_token=token,check=check,**context)
                except SceneError as exc:
                    notices.append(f'{entry.path.name}, {horizon.name}: picking cut unavailable: {exc}')
                    continue
                conversion=dict(cut.conversion)
                if snapshot['conversion'] is not None and conversion!=snapshot['conversion']:
                    raise SceneError('Horizons have inconsistent conversions.')
                snapshot['conversion']=conversion
                snapshot['horizons'].append(dict(id=int(horizon.id),name=horizon.name,color=horizon.color,
                    catalog_revision=cut.catalog_revision,horizon_revision=cut.horizon_revision,
                    z=[float(v) if np.isfinite(v) else None for v in cut.z]))
            if not snapshot['horizons']:continue
            encoded=json.dumps(snapshot,allow_nan=False,separators=(',',':')).encode('utf-8')
            if size_used+len(encoded)+1>max_bytes:raise SceneError('Picking transfer budget exceeded.')
            validate_cut_pickings({'cut_pickings':[snapshot],
                                   'curtains':[dict(c,cut_view_token=token,cut_record_ids_sha256=snapshot['record_ids_sha256']) for c in variants]})
            for curtain in variants:
                curtain['cut_view_token']=token
                curtain['cut_record_ids_sha256']=snapshot['record_ids_sha256']
            snapshots.append(snapshot);used+=n*len(snapshot['horizons']);size_used+=len(encoded)+1
        except (SceneError,ValueError,TypeError,MemoryError) as exc:
            notices.append(f'{entry.path.name}: picking cut unavailable: {exc}')
    return snapshots,notices


def validate_cut_pickings(payload):
    """Validate JSON snapshots against their associated native curtain(s)."""
    snapshots=payload.get('cut_pickings',[])
    curtains=payload.get('curtains',[])
    if not isinstance(snapshots,list) or len(snapshots)>1000 or not isinstance(curtains,list):
        raise ValueError('Invalid picking cut snapshot list.')
    seen=set();total=0
    try:encoded=json.dumps(snapshots,allow_nan=False,separators=(',',':')).encode('utf-8')
    except (TypeError,ValueError,OverflowError) as exc:raise ValueError('Invalid picking cut JSON.') from exc
    if len(encoded)>MAX_CUT_BYTES:raise ValueError('Picking cut transfer budget exceeded.')
    for snap in snapshots:
        if not isinstance(snap,dict):raise ValueError('Invalid picking cut snapshot.')
        entry=snap.get('entry_id');n=snap.get('trace_count');token=snap.get('view_token')
        if (not isinstance(entry,str) or not entry or len(entry)>1024 or entry in seen
                or type(n) is not int or not 1<=n<=MAX_CUT_SAMPLES
                or not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{64}',token)
                or not isinstance(snap.get('source_sha256'),str) or not re.fullmatch(r'[0-9a-f]{64}',snap['source_sha256'])
                or not isinstance(snap.get('source_stream'),str) or not 1<=len(snap['source_stream'])<=1024
                or not isinstance(snap.get('reference'),str) or not 1<=len(snap['reference'])<=1024):
            raise ValueError('Invalid picking cut identity.')
        seen.add(entry)
        records=snap.get('record_ids')
        if (not isinstance(records,list) or len(records)!=n or any(type(x) is not int or x<0 or x>2**63-1 for x in records)
                or len(set(records))!=n):raise ValueError('Invalid picking cut trace identities.')
        record_digest=snap.get('record_ids_sha256')
        if (not isinstance(record_digest,str) or not re.fullmatch(r'[0-9a-f]{64}',record_digest)
                or _record_ids_digest(records)!=record_digest):
            raise ValueError('Picking cut trace identity digest mismatch.')
        linked=[c for c in curtains if isinstance(c,dict) and c.get('entry_id')==entry]
        if not linked:raise ValueError('Picking cut has no matching curtain.')
        modality=snap.get('modality');conversion=snap.get('conversion')
        if modality not in ('Seismics','Traditional','ClearVu','GPR','Airborne radar') or not isinstance(conversion,dict):
            raise ValueError('Invalid picking cut conversion.')
        required={'Seismics':{'velocity_m_s','bottom_horizon_id','bottom_revision','sediment_velocity_m_s'},
                  'Traditional':set(),'ClearVu':set(),
                  'GPR':{'velocity_m_s','radar_mode','zero_ns','offset_m'},
                  'Airborne radar':{'velocity_m_s','delay_mode','delay_provenance','surface_sha256','surface_provenance'}}
        if set(conversion)!=required[modality]:raise ValueError('Invalid picking cut conversion fields.')
        if modality=='Seismics':
            bottom=conversion['bottom_horizon_id'];revision=conversion['bottom_revision'];sediment=conversion['sediment_velocity_m_s']
            if bottom is None:
                if revision is not None or sediment is not None:raise ValueError('Invalid picking cut bottom provenance.')
            elif (type(bottom) is not int or bottom<1 or type(revision) is not int or revision<0
                  or type(sediment) not in (int,float) or not math.isfinite(sediment) or sediment<=0):
                raise ValueError('Invalid picking cut bottom provenance.')
        for curtain in linked:
            if (curtain.get('modality','Seismics')!=modality or curtain.get('cut_view_token')!=token
                    or curtain.get('cut_record_ids_sha256')!=record_digest
                    or curtain.get('vertical_reference')!=snap['reference'] or curtain.get('reference_z_m')!=0):
                raise ValueError('Picking cut does not match its curtain reference or view.')
            indices=curtain.get('trace_indices')
            if not isinstance(indices,list) or any(type(i) is not int or not 0<=i<n for i in indices):
                raise ValueError('Picking cut curtain trace indices are invalid.')
            if modality=='Seismics':
                if (conversion.get('velocity_m_s')!=curtain.get('velocity_m_s') or
                    conversion.get('bottom_horizon_id')!=curtain.get('bottom_horizon_id') or
                    conversion.get('sediment_velocity_m_s')!=curtain.get('sediment_velocity_m_s')):
                    raise ValueError('Picking cut seismic conversion mismatch.')
            elif modality=='GPR':
                if any(conversion.get(k)!=curtain.get(k) for k in ('velocity_m_s','radar_mode','zero_ns','offset_m')):
                    raise ValueError('Picking cut GPR conversion mismatch.')
            elif modality=='Airborne radar':
                if any(conversion.get(k)!=curtain.get(k) for k in ('velocity_m_s','delay_mode','delay_provenance')):
                    raise ValueError('Picking cut airborne conversion mismatch.')
                surface=curtain.get('airborne_reference')=='surface_relative'
                surface_hash=conversion.get('surface_sha256')
                if (surface and (not isinstance(surface_hash,str) or not re.fullmatch(r'[0-9a-f]{64}',surface_hash)
                                 or conversion.get('surface_provenance')!=curtain.get('surface_provenance'))
                    or not surface and (surface_hash is not None or conversion.get('surface_provenance') is not None)):
                    raise ValueError('Picking cut airborne surface mismatch.')
            elif conversion:
                raise ValueError('Unexpected sonar picking conversion.')
        horizons=snap.get('horizons')
        if not isinstance(horizons,list) or not 1<=len(horizons)<=MAX_CUT_HORIZONS:
            raise ValueError('Invalid picking cut horizons.')
        ids=set()
        for horizon in horizons:
            if not isinstance(horizon,dict):raise ValueError('Invalid picking cut horizon.')
            identifier=horizon.get('id');values=horizon.get('z')
            if (type(identifier) is not int or identifier<1 or identifier in ids
                    or not isinstance(horizon.get('name'),str) or len(horizon['name'])>1024
                    or not isinstance(horizon.get('color'),str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',horizon['color'])
                    or type(horizon.get('catalog_revision')) is not int or horizon['catalog_revision']<0
                    or type(horizon.get('horizon_revision')) is not int or horizon['horizon_revision']<0
                    or not isinstance(values,list) or len(values)!=n
                    or any(v is not None and (type(v) not in (int,float) or not math.isfinite(v)) for v in values)
                    or not any(v is not None for v in values)):
                raise ValueError('Invalid picking cut horizon data.')
            ids.add(identifier);total+=n
    if total>MAX_CUT_SAMPLES:raise ValueError('Picking cut sample budget exceeded.')
    return payload
