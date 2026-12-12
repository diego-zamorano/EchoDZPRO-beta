"""SideVu display-only compatibility interpretation; no georeferenced projection."""
import numpy as np
from echodzpro.domain import Modality

RAW3="raw 3-byte groups (unvalidated sample layout)"

def side_of(profile):
    if profile.modality is not Modality.SIDEVU: return None
    parts=profile.source.stream.split(":")
    if len(parts)==3 and parts[0]=="rsd":
        return {"2":"Port","3":"Starboard"}.get(parts[2])
    return None

def display_counts(profile, i, j):
    """Gather native 16-bit or legacy planAmp words without expanding entire payload.

    For 3*N bytes, legacy word i is at byte 2*i in original payload.
    Raw groups remain unchanged. This is not validated acoustic decoding.
    """
    if profile.amplitude_unit!=RAW3:
        return profile.amplitudes[i,j]
    off=2*i
    k,shift=off//3,(off%3)*8
    a=profile.amplitudes[k,j]
    nxt=profile.amplitudes[np.minimum(k+1,profile.shape[0]-1),j]
    low=a>>shift
    high=np.where(shift==16,nxt<<8,0)
    return ((low|high)&65535).astype(np.uint16)

def exact_pairs(port,starboard):
    """Unique exact timestamps only; never pair across different acquisitions."""
    if side_of(port)!="Port" or side_of(starboard)!="Starboard" or port.source.sha256!=starboard.source.sha256:
        raise ValueError("Select Port and Starboard from the same acquisition.")
    def times(p):
        a=next((a for a in p.trace_axes if str(a.kind)=="acquisition_time" and a.unit=="ms"),None)
        if a is None: return {}
        d={}
        for i,t in enumerate(a.values):
            if np.isfinite(t) and t>=0:
                t=float(t); d[t]=i if t not in d else None
        return d
    a,b=times(port),times(starboard)
    keys=sorted(t for t in a.keys()&b.keys() if a[t] is not None and b[t] is not None)
    return np.asarray([(a[t],b[t]) for t in keys],dtype=np.int64).reshape(-1,2)

def paired_preview(port,starboard,*,max_samples=1024,max_pairs=2048):
    """Bounded, display-only paired overview; never produces a synthetic Profile."""
    from .viewer import geometry, sample_grid, _indices
    if not all(type(x) is int and 1<=x<=2048 for x in (max_samples,max_pairs)):
        raise ValueError("Invalid paired preview budget.")
    pairs=exact_pairs(port,starboard)
    if not len(pairs): raise ValueError("No unique exact timestamp pairs. Use individual channels.")
    count=len(pairs)
    rows=_indices(0,count,max_pairs)
    result=[]
    for k,p in enumerate((port,starboard)):
        g=geometry(p)
        if g.x.label!="Slant range (m)":raise ValueError("Both channels require known slant ranges.")
        si=_indices(0,g.x.count,max_samples)
        ti=pairs[rows,k]
        data=sample_grid(p,g,si,ti).T
        # Preserve central water-column echoes; boundary is recorded depth only.
        d=p.ping_depth
        bottom=d.bottom[ti]
        bottom=np.where((bottom>=d.start[ti])&(bottom<=d.end[ti]),bottom,np.nan)
        result.append((data,g.x.bounds, -bottom if k==0 else bottom))
    return count,tuple(result)

def display_pairs(port, starboard):
    """Pair only for the combined viewer, without changing raw times or exports.

    Three Garmin recordings showed 0..4 ms skew within an interleaved pair,
    versus >=68 ms between successive pings on either beam. Exact matches
    take precedence; allow a small skew only for isolated adjacent records.
    """
    exact = exact_pairs(port, starboard)
    times = []
    for p in (port, starboard):
        t = next((a.values for a in p.trace_axes
                  if str(a.kind) == "acquisition_time" and a.unit == "ms"), None)
        if (t is None or len(t) < 2 or not np.isfinite(t).all() or np.any(t < 0)
                or np.any(np.diff(t) <= 0) or np.any(p.record_ids[1:] <= p.record_ids[:-1])):
            return exact, 0
        times.append(np.asarray(t, dtype=float))
    a,b = times
    # Only port followed by starboard in source order, before the next port.
    i = np.arange(len(a))
    j = np.searchsorted(starboard.record_ids, port.record_ids, side="right")
    valid = j < len(b)
    i,j = i[valid],j[valid]
    adjacent = np.searchsorted(port.record_ids, starboard.record_ids[j], side="left") == i+1
    def spacing(t):
        gaps = np.diff(t)
        return np.minimum(np.r_[np.inf,gaps], np.r_[gaps,np.inf])
    delta = b[j]-a[i]
    safe = (adjacent & (delta > 0) & (delta <= 4)
            & (spacing(a)[i] > 2*delta) & (spacing(b)[j] > 2*delta)
            & ~np.isin(i,exact[:,0]) & ~np.isin(j,exact[:,1]))
    extra = np.column_stack((i[safe],j[safe]))
    if not len(extra):
        return exact, 0
    combined = np.vstack((exact,extra))
    combined = combined[np.argsort(combined[:,0])]
    if np.any(np.diff(combined[:,1]) <= 0):
        return exact, 0
    return combined, len(extra)
