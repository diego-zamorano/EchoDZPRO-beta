"""Native 16-bit downward-looking RSD profiles; no source modification."""
from dataclasses import dataclass
import shutil
import numpy as np
from echodzpro.domain import Profile, SourceIdentity, NativeCoordinates, Axis
from echodzpro.domain.profile import PingDepth
from echodzpro.domain.arrays import decode_grid, grid_snapshots
from echodzpro.projects import Entry, Project
from .rsd_decode import RSDRecording
from .io import CancellationToken, BudgetExceeded, UnsupportedFormat, report

@dataclass(frozen=True, slots=True)
class TraditionalImport:
    project: Project
    frequencies: tuple # (source, frequencies Hz)
    unavailable: tuple[str,...]
    failures: tuple[tuple[str, str], ...] = ()

def import_traditional(path, *, token=None, progress=None, max_profile_bytes=1024**3, cache_directory=None):
    """Compatibility entry point: Traditional channels only."""
    return _import_downward(path, beams=(1,), token=token, progress=progress,
                            max_profile_bytes=max_profile_bytes, cache_directory=cache_directory)


def import_rsd(path, *, token=None, progress=None, max_profile_bytes=1024**3, cache_directory=None):
    """Import all supported RSD channels in a transaction."""
    return _import_downward(path, beams=(1,2,3,4), token=token, progress=progress,
                            max_profile_bytes=max_profile_bytes, cache_directory=cache_directory)


def channel_memory(c):
    """Conservative array accounting: native buffer + immutable snapshot + masks.

    The integer Profile path no longer allocates full finite/complement masks.
    Add two bytes/cell headroom and 512 bytes/ping for metadata.
    Does not represent whole-process RSS (index, GUI, OS and other sessions excluded).
    """
    cells=max(c.sample_counts)*c.pulses
    width=4 if c.bytes_per_sample==(3,) else 2
    retained=(width+1)*cells+512*c.pulses
    peak=(2*(width+1)+2)*cells+512*c.pulses
    return retained,peak


def import_memory(channels):
    """Return decode order, peak and retained bytes for eligible channels."""
    ordered=sorted(channels,key=lambda c:channel_memory(c)[1]-channel_memory(c)[0],reverse=True)
    estimated=used=0
    for c in ordered:
        retained,peak=channel_memory(c)
        estimated=max(estimated,used+peak)
        used+=retained
    return ordered,estimated,used


def _import_downward(path, *, beams, token=None, progress=None, max_profile_bytes=1024**3, cache_directory=None):
    """Single-file transaction; unsupported channels are reported, not fabricated.

    Conservative peak estimate: 8 or 12 bytes/cell for current channel,
    3 or 5 bytes/cell retained for previous channels, 512 bytes/ping;
    excludes existing session, index, Qt and process overhead. No automatic partial import on corruption.
    """
    if type(max_profile_bytes) is not int or max_profile_bytes<=0:
        raise ValueError("Invalid profile memory budget.")
    token=token or CancellationToken()
    def stage(name,d,t):
        report(token,None,d,t)
        if progress: progress(name,d,t)
        token.check()
    r=RSDRecording(path,token=token,progress=lambda d,t:stage("Indexing RSD",d,t))
    eligible=[c for c in r.channels if c.beam in beams and (c.bytes_per_sample==(2,) or (c.beam in (2,3) and c.bytes_per_sample==(3,)))]
    missing=[f"{c.role} | channel {c.channel} (not available in this viewer)" for c in r.channels if c not in eligible]
    if r.index.unknown_records: missing.append(f"{r.index.unknown_records} unknown records")
    if not eligible: raise UnsupportedFormat("No supported RSD channel for this import mode. "+ "; ".join(missing))
    # Decode high transient-minus-retained channels first; restore selector order
    # afterwards. Minimizes peak estimate without increasing the budget.
    ordered,estimated,_=import_memory(eligible)
    if cache_directory is not None:
        # Keep room for both decoding and the immutable mapped snapshots,
        # plus a reserve for the system and other application operations.
        reserve = 256 * 1024**2
        if shutil.disk_usage(cache_directory).free < estimated + reserve:
            raise BudgetExceeded("Insufficient free disk space for RSD temporary storage and reserve. No partial import.")
        estimated = (512 * sum(c.pulses for c in eligible)
                     + 64 * max(max(c.sample_counts) for c in eligible))
    if estimated>max_profile_bytes:
        raise BudgetExceeded(f"RSD import estimated {estimated/1024**2:.1f} MiB; budget {max_profile_bytes/1024**2:.1f} MiB. No partial import.")
    entries=[]; frequencies=[]
    for c in ordered:
        token.check()
        ns,nt=max(c.sample_counts),c.pulses
        wide=c.bytes_per_sample==(3,)
        a=decode_grid((ns,nt),"<u4" if wide else "<u2",cache_directory)
        valid=decode_grid((ns,nt),bool,cache_directory)
        ids=np.empty(nt,dtype=np.int64); counts=np.empty(nt,dtype=np.int64)
        start,end,bottom,lat,lon,times=(np.full(nt,np.nan) for _ in range(6))
        for j,q in enumerate(r.iter_channel(c.channel,c.beam,token=token,
                progress=lambda d,t:stage(f"Decoding {c.role} channel {c.channel}",d,t))):
            m=q.metadata
            a[:m.samples,j]=q.words
            a[m.samples:,j]=0
            valid[:m.samples,j]=True
            valid[m.samples:,j]=False
            ids[j]=m.record_offset; counts[j]=m.samples
            if m.valid_range and m.range_start_m>=0: start[j],end[j]=m.range_start_m,m.range_end_m
            for v,x in ((bottom,m.depth_m),(lat,m.latitude_deg),(lon,m.longitude_deg),(times,m.time_ms)):
                if x is not None: v[j]=x
        sid=SourceIdentity(r.index.source_sha256,f"rsd:{c.channel}:{c.beam}")
        a,valid=grid_snapshots(a,valid,cache_directory,max_profile_bytes,token.check)
        p=Profile(source=sid,modality="SideVu" if c.beam in (2,3) else c.role,amplitudes=a,record_ids=ids,
                  amplitude_unit="raw 3-byte groups (unvalidated sample layout)" if wide else "unsigned 16-bit counts",valid_mask=valid,
                  sample_axes=[Axis("sample_index",np.arange(ns),"1")],
                  trace_axes=[Axis("acquisition_time",times,"ms","Garmin relative clock")],
                  coordinates=NativeCoordinates(lon,lat,x_unit="deg",y_unit="deg"),
                  ping_depth=PingDepth(start,end,counts,bottom))
        entries.append(Entry.create(sid.stream,r.source.path,p))
        t=r.transducer(c.channel)
        frequencies.append((sid,t.frequencies_hz if t else ()))
        del a,valid
    token.check()
    r.source.read(0,0,token=token)
    by_stream={e.profile.source.stream:e for e in entries}
    by_frequency=dict(frequencies)
    entries=[by_stream[f"rsd:{c.channel}:{c.beam}"] for c in eligible]
    return TraditionalImport(Project(entries),tuple((e.profile.source,by_frequency[e.profile.source]) for e in entries),tuple(missing))
