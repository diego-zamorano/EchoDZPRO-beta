"""Bounded, non-destructive sample-axis cropping for seismic and radar profiles.

Input limits are in the native instrument TWT axis unit. The resulting axis
keeps its original coordinates; this operation never defines a new time zero.
"""
from dataclasses import dataclass, replace
from types import MappingProxyType
import math
import numpy as np

from .domain import Axis, AxisKind, Modality, Profile
from .domain.arrays import decode_grid, grid_snapshots
from .picking import PickingCatalog
from .readers.io import CancellationToken


@dataclass(frozen=True)
class VerticalCropResult:
    profile: Profile
    start_index: int
    stop_index: int
    actual_start: float
    actual_end: float
    unit: str
    source_sha256: str
    source_stream: str
    source_records: np.ndarray
    source_trace_headers: bytes | None
    source_header_sha256: str | None
    source_header_sources: tuple | None
    source_navigation_sha256: str | None


def sample_interval(values, start, end):
    """Resolve inclusive limits to sample indices, correcting only float roundoff."""
    t=np.asarray(values,dtype=np.float64)
    if t.ndim!=1 or len(t)<2 or not np.isfinite(t).all():
        raise ValueError('At least two finite time samples are required.')
    d=np.diff(t)
    if np.any(d<=0) or not np.allclose(d,d[0],rtol=1e-8,atol=0):
        raise ValueError('A uniformly increasing, calibrated time axis is required.')
    if isinstance(start,(bool,np.bool_)) or isinstance(end,(bool,np.bool_)):
        raise ValueError('Choose finite start and end times.')
    try:start,end=float(start),float(end)
    except (TypeError,ValueError,OverflowError) as exc:raise ValueError('Choose finite start and end times.') from exc
    if not math.isfinite(start) or not math.isfinite(end) or start>=end:
        raise ValueError('The start time must be less than the end time.')
    def snap(value):
        i=int(np.searchsorted(t,value)); candidates=[k for k in (i-1,i) if 0<=k<len(t)]
        if not candidates:return value
        nearest=min(candidates,key=lambda k:abs(float(t[k])-value)); centre=float(t[nearest]); step=abs(float(d[0]))
        tolerance=min(step*1e-6,8*np.finfo(float).eps*max(abs(value),abs(centre),step,np.finfo(float).tiny))
        return centre if abs(value-centre)<=tolerance else value
    start,end=snap(start),snap(end)
    if start<t[0] or end>t[-1]:raise ValueError('The selected time interval must lie within the profile.')
    first=int(np.searchsorted(t,start,side='left')); stop=int(np.searchsorted(t,end,side='right'))
    if stop-first<2:raise ValueError('The selected interval must retain at least two samples.')
    return first,stop


def crop_profile(profile, start, end, *, data=None, budget=1024**3,
                 cache_directory=None, token=None, progress=None):
    """Keep native sample centres in the inclusive interval [start,end].

    Optional processed data must correspond to the *full original grid*, so
    time/spatial filters are evaluated before cropping. With data, its finite
    mask is authoritative: processing may intentionally repair source gaps.
    Snapshots are immutable and source coordinates/record IDs are retained.
    """
    if not isinstance(profile,Profile) or profile.modality not in (Modality.SEISMICS,Modality.GPR,Modality.AIRBORNE):
        raise ValueError('Vertical crop requires seismic or radar data.')
    if type(budget) is not int or budget<=0:raise ValueError('A positive memory budget is required.')
    token=token or CancellationToken();token.check()
    if profile.segy_delays_ms is not None:
        raise ValueError('Variable-delay SEG-Y requires verified per-trace timing before vertical crop export.')
    if profile.trace_headers is not None:
        from .readers.radar_reflex import trace_geometry
        headers=np.frombuffer(profile.trace_headers,dtype=np.uint8).reshape(-1,154)
        delays=trace_geometry(headers)['delay_ns']
        if not np.isfinite(delays).all() or np.any(np.abs(delays)>1e-9):
            raise ValueError('ReflexW per-trace delays require verified timing before vertical crop export.')
    axes=[a for a in profile.sample_axes if a.kind is AxisKind.TWO_WAY_TIME]
    if len(axes)!=1 or profile.shape[0]<2:raise ValueError('A calibrated time axis with at least two samples is required.')
    axis=axes[0];t=np.asarray(axis.values,dtype=np.float64)
    first,stop=sample_interval(t,start,end)
    source=profile.amplitudes if data is None else np.asarray(data)
    if source.shape!=profile.shape or source.dtype.kind not in 'iuf':
        raise ValueError('Processed data must match the original full sample grid.')
    ns,nt=stop-first,profile.shape[1]
    # Snapshotting copies bytes in memory; disk-backed results map data and masks.
    bytes_per=source.dtype.itemsize+1
    scratch=min(ns*min(nt,64)*(source.dtype.itemsize+1)*2,64*1024**2)+8*1024**2
    needed=scratch+(0 if cache_directory is not None else ns*nt*bytes_per*2)
    if needed>budget:raise ValueError('The vertical crop exceeds the memory budget; choose disk cache or a smaller interval.')
    values=source[first:stop,:]
    if data is None:
        valid=profile.valid_mask[first:stop,:]
    else:
        valid=decode_grid((ns,nt),np.bool_,cache_directory)
        block=max(1,min(64,1_000_000//ns))
        for j in range(0,nt,block):
            token.check();valid[:,j:j+block]=np.isfinite(values[:,j:j+block])
            if progress:progress('Cropping samples',min(j+block,nt),nt)
    token.check()
    samples,valid=grid_snapshots(values,valid,cache_directory,8*1024**2,token.check)
    sample_axes=tuple(Axis(a.kind,a.values[first:stop],a.unit,a.reference) for a in profile.sample_axes)
    # ReflexW headers encode the *original* sample geometry. Do not attach them
    # to a truncated profile as if they were current; retain them as provenance.
    derived=Profile(source=profile.source,modality=profile.modality,amplitudes=samples,
                    valid_mask=valid,record_ids=profile.record_ids,amplitude_unit=profile.amplitude_unit,
                    sample_axes=sample_axes,trace_axes=profile.trace_axes,coordinates=profile.coordinates,
                    navigation_sha256=profile.navigation_sha256)
    if progress:progress('Cropping samples',nt,nt)
    token.check()
    records=profile.record_ids.copy();records.setflags(write=False)
    return VerticalCropResult(derived,first,stop,float(t[first]),float(t[stop-1]),axis.unit,
                              profile.source.sha256,profile.source.stream,records,
                              profile.trace_headers,profile.companion_sha256,
                              profile.trace_header_sources,profile.navigation_sha256)


def remap_catalog(catalog, result, output, *, token=None):
    """Rebind valid in-range picks to the reopened output; count omissions."""
    if not isinstance(catalog,PickingCatalog) or not isinstance(result,VerticalCropResult) or not isinstance(output,Profile):
        raise TypeError('Expected a picking catalog, vertical crop result and output profile.')
    token=token or CancellationToken();source=catalog.profile
    if source.source.sha256!=result.source_sha256 or source.source.stream!=result.source_stream:
        raise ValueError('Picking catalog does not belong to the original profile.')
    expected=result.profile
    if (output.modality!=expected.modality or output.shape!=expected.shape or
            not np.array_equal(output.record_ids,expected.record_ids)):
        raise ValueError('Output traces or sample geometry differ from the crop.')
    oldaxis=next(a for a in expected.sample_axes if a.kind is AxisKind.TWO_WAY_TIME)
    newaxis=next((a for a in output.sample_axes if a.kind is AxisKind.TWO_WAY_TIME),None)
    scale={'s':1e9,'ms':1e6,'us':1e3,'ns':1.}
    if newaxis is None or oldaxis.unit not in scale or newaxis.unit not in scale:
        raise ValueError('Output time axis differs from the cropped time axis.')
    oldtimes=oldaxis.values.astype(float)*scale[oldaxis.unit]
    newtimes=newaxis.values.astype(float)*scale[newaxis.unit]
    tol=max(abs(oldtimes[1]-oldtimes[0])*1e-8,np.finfo(float).eps*max(1.,np.max(np.abs(oldtimes)))*16)
    if not np.allclose(oldtimes,newtimes,rtol=0,atol=tol):
        raise ValueError('Output time axis differs from the cropped time axis.')
    base=PickingCatalog(output);horizons=[];omitted=0
    for h in catalog.horizons:
        picks={}
        for k,pick in h.picks.items():
            token.check();j=source.position_of(k)
            if j is None:raise ValueError('Picking contains an unknown source trace.')
            if base._supports(j,pick.value,output.valid_mask):picks[output.key_at(j)]=pick
            else:omitted+=1
        horizons.append(replace(h,picks=MappingProxyType(picks)))
    token.check()
    return base._copy(horizons=tuple(horizons),active_id=catalog.active_id,
                      next_id=catalog.next_id,revision=catalog.revision),omitted
