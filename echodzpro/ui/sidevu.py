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
