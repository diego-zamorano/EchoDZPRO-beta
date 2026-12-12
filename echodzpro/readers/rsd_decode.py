"""Lossless, bounded Garmin RSD pulse access.

Metadata conventions follow SonarDZPRO v3.122 parseHeaderInfo, coord, depth
and indexRSD. 16-bit unsigned counts follow planAmp. Three-byte words are
retained as raw little-endian unsigned codes; acoustic calibration is unknown.
No resampling, interpolation, inferred CRS or deduplication is performed.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
import numpy as np
from .io import ByteSource, CancellationToken, BudgetExceeded, InvalidRecording, SourceChanged, report
from .rsd import (_Window, _fields, _fixed, _value, _var, index_rsd, KNOWN,
                  RSDStructureError)
from echodzpro.domain.identity import index

@dataclass(frozen=True, slots=True)
class Transducer:
    channel: int
    port: int | None
    frequencies_hz: tuple[int, ...]

@dataclass(frozen=True, slots=True)
class Header:
    software_hundredths: int | None
    unit_id: int | None
    product_number: int | None
    epoch_seconds: int | None
    transducers: tuple[Transducer, ...]

def optional(n):
    return None if n < 0 else n

def _nested(w, item):
    p,n=item
    fields,end=_fields(w,p,p+n)
    if end!=p+n:
        raise RSDStructureError(end,"Trailing bytes in nested metadata.")
    return fields

def _list(w,item):
    p,n=item
    end=p+n
    count,p=_var(w,p,end)
    if count>min(4096,n):
        raise RSDStructureError(p,"Excessive metadata list count.")
    out=[]
    for _ in range(count):
        length,p=_var(w,p,end)
        if length>end-p:
            raise RSDStructureError(p,"Truncated metadata list item.")
        out.append((p,length));p+=length
    if p!=end:
        raise RSDStructureError(p,"Trailing bytes in metadata list.")
    return out

def _item_value(w,item):
    p,n=item
    val,end=_var(w,p,p+n)
    if end!=p+n:
        raise RSDStructureError(p,"Trailing bytes in metadata integer.")
    return val

def parse_header(w, ix):
    h={key:(p,n) for key,p,n in ix.header_fields}
    info=_nested(w,h[5]) if 5 in h else {}
    trans={}
    if 6 in h:
        p,n=h[6]; end=p+n
        count,p=_var(w,p,end)
        if count>min(4096,n):
            raise RSDStructureError(p,"Excessive channel metadata count.")
        for _ in range(count):
            ch,p=_fields(w,p,end)
            ids=_list(w,ch[0]) if 0 in ch else []
            props=_list(w,ch[2]) if 2 in ch else []
            for j,item in enumerate(ids):
                cid=_item_value(w,item)
                prop=_nested(w,props[j]) if j<len(props) else {}
                port=optional(_value(w,prop,0))
                tf=_nested(w,prop[1]) if 1 in prop else {}
                hz=tuple(sorted({v for k in (1,2) if (v:=_value(w,tf,k))>0}))
                m=Transducer(cid,port,hz)
                if cid in trans and trans[cid]!=m:
                    raise RSDStructureError(item[0],"Conflicting channel metadata.")
                trans[cid]=m
        if p!=end:
            raise RSDStructureError(p,"Trailing channel metadata.")
    return Header(*(optional(_fixed(w,info,k)) for k in range(4)),
                  tuple(trans[k] for k in sorted(trans)))

def _depth(w,g,k):
    v=_value(w,g,k)
    if v<0:return None
    z=(v>>1)^-(v&1)
    return z/1000 if z>=0 else None

def _coord(w,g,k):
    v=_fixed(w,g,k)
    if v<0 or v==2147483647:return None
    if v>0xffffffff:return None
    if v>=2**31:v-=2**32
    deg=v*360/2**32
    return deg if abs(deg)<=(90 if k==9 else 180) else None

@dataclass(frozen=True, slots=True)
class PingMetadata:
    record_offset: int
    channel: int
    beam: int
    samples: int
    bytes_per_sample: int
    time_ms: int | None
    depth_m: float | None
    range_start_m: float | None
    range_end_m: float | None
    latitude_deg: float | None
    longitude_deg: float | None
    @property
    def valid_range(self):
        return (self.samples>1 and self.range_start_m is not None and
                self.range_end_m is not None and self.range_end_m>self.range_start_m)

@dataclass(frozen=True, slots=True)
class Pulse:
    metadata: PingMetadata
    words: np.ndarray
    raw_payload: bytes
    @property
    def amplitude_unit(self):
        return "unsigned 16-bit counts" if self.metadata.bytes_per_sample==2 else "raw 3-byte groups (unvalidated sample layout)"
    def legacy_16bit_counts(self):
        """MATLAB planAmp interpretation; unvalidated for 3*N payloads."""
        return np.frombuffer(self.raw_payload[:2*self.metadata.samples],dtype="<u2")
    def ranges_m(self):
        m=self.metadata
        if not m.valid_range:return None
        return np.frombuffer(np.linspace(m.range_start_m,m.range_end_m,m.samples,dtype="<f8").tobytes(),dtype="<f8")

def _words(w, pos, count, width, end):
    if width not in (2,3) or count<=0:
        raise InvalidRecording("Unsupported RSD sample width.")
    if count*width>w.source.limits.block_bytes:
        raise BudgetExceeded("One pulse exceeds the read block budget.")
    raw=w.get(pos,count*width,end)
    if width==2:return np.frombuffer(raw,dtype="<u2"),raw
    b=np.frombuffer(raw,dtype=np.uint8).reshape(-1,3).astype(np.uint32)
    return np.frombuffer((b[:,0]|(b[:,1]<<8)|(b[:,2]<<16)).astype("<u4").tobytes(),dtype="<u4"),raw

class RSDRecording:
    """Read-only indexed acquisition. Individual pulses decoded on demand."""
    def __init__(self, path, *, token=None, progress=None, max_index_bytes=64*1024**2):
        self.source=path if isinstance(path,ByteSource) else ByteSource(path)
        self.index=index_rsd(self.source,token=token,progress=progress,max_index_bytes=max_index_bytes)
        self.header=parse_header(_Window(self.source,token or CancellationToken()),self.index)
        self.channels=self.index.channels

    def _channel_rows(self, channel, beam):
        channel=index(channel,"Channel")
        beam=index(beam,"Beam")
        r=self.index.records
        return np.flatnonzero((r["status"]==KNOWN)&(r["channel"]==channel)&(r["beam"]==beam))

    def transducer(self, channel):
        return next((t for t in self.header.transducers if t.channel==channel),None)

    def clock_datetime(self, time_ms):
        """Garmin epoch convention used by MATLAB; timezone not established."""
        if time_ms is None or self.header.epoch_seconds is None:return None
        return datetime(1989,12,31)+timedelta(seconds=self.header.epoch_seconds,milliseconds=time_ms)

    def _metadata(self,w,r):
        pos=int(r["offset"])
        stop=pos+int(r["length"])-12
        a,k=_fields(w,pos,stop)
        g,payload=_fields(w,k+4,stop)
        ns=int(r["samples"])
        if payload!=int(r["payload_offset"]) or stop-payload!=int(r["payload_bytes"]):
            raise SourceChanged("RSD indexed payload mismatch.")
        return PingMetadata(pos,int(r["channel"]),int(r["beam"]),ns,
                            (stop-payload)//ns,optional(int(r["time_raw"])),
                            _depth(w,g,1),_depth(w,g,3),_depth(w,g,4),
                            _coord(w,g,9),_coord(w,g,10))

    def iter_channel(self, channel, beam, *, start=0, stop=None, decode=True, token=None, progress=None):
        """Yield pulses (or metadata) in file order; repeated timestamps kept."""
        token=token or CancellationToken()
        rows=self._channel_rows(channel,beam)
        if not len(rows):raise KeyError((channel,beam))
        start=index(start,"Start")
        stop=len(rows) if stop is None else index(stop,"Stop")
        if not start<=stop<=len(rows):raise ValueError("Invalid channel slice.")
        w=_Window(self.source,token)
        report(token,progress,0,stop-start)
        for j,row in enumerate(rows[start:stop],1):
            token.check()
            r=self.index.records[row]
            m=self._metadata(w,r)
            obj=Pulse(m,*_words(w,int(r["payload_offset"]),m.samples,m.bytes_per_sample,
                               m.record_offset+int(r["length"])-12)) if decode else m
            if j%256==0 or j==stop-start:report(token,progress,j,stop-start)
            yield obj
        # Check even when the last window was cached.
        self.source.read(0,0,token=token)

    def summary(self, *, token=None, progress=None):
        """Scan all known ping metadata, without allocating amplitude matrices."""
        token=token or CancellationToken()
        result=self.index.summary()
        from dataclasses import asdict
        result["header"]=asdict(self.header)
        total=sum(c.pulses for c in self.channels);done=0
        report(token,progress,0,total)
        for entry,c in zip(result["channels"],self.channels):
            ranges=gps=depth=0
            first=last=None
            for m in self.iter_channel(c.channel,c.beam,decode=False,token=token):
                ranges+=m.valid_range
                gps+=m.latitude_deg is not None and m.longitude_deg is not None
                depth+=m.depth_m is not None
                if m.time_ms is not None:
                    first=m.time_ms if first is None else min(first,m.time_ms)
                    last=m.time_ms if last is None else max(last,m.time_ms)
                done+=1
                if done%2048==0:report(token,progress,done,total)
            entry.update(valid_range_pulses=ranges,gps_pulses=gps,depth_pulses=depth,
                         min_time_ms=first,max_time_ms=last,
                         transducer=asdict(t) if (t:=self.transducer(c.channel)) else None)
        report(token,progress,total,total)
        return result

def match_times(reference_ms, target_ms, *, tolerance_ms):
    """Nearest unique target per reference; no forced matches or interpolation.

    Returns target positions, -1 for missing, out-of-tolerance or tied candidates.
    Multiple references may match one target; no one-to-one claim.
    """
    if isinstance(tolerance_ms,bool) or not isinstance(tolerance_ms,(int,float)) or not np.isfinite(tolerance_ms) or tolerance_ms<0:
        raise ValueError("Explicit nonnegative finite tolerance required.")
    a=np.asarray(reference_ms,dtype=np.float64); b=np.asarray(target_ms,dtype=np.float64)
    if a.ndim!=1 or b.ndim!=1:raise ValueError("Time vectors must be one-dimensional.")
    ids=np.flatnonzero(np.isfinite(b)&(b>=0))
    ids=ids[np.argsort(b[ids],kind="stable")]
    t=b[ids]; out=np.full(len(a),-1,dtype=np.int64)
    for i,v in enumerate(a):
        if not np.isfinite(v) or v<0 or not len(t):continue
        k=np.searchsorted(t,v)
        candidates=[j for j in (k-1,k) if 0<=j<len(t)]
        d=min(abs(t[j]-v) for j in candidates)
        if d>tolerance_ms:continue
        best=[j for j in candidates if abs(t[j]-v)==d]
        if len(best)!=1:continue
        j=best[0]
        if (j>0 and t[j-1]==t[j]) or (j+1<len(t) and t[j+1]==t[j]):continue
        out[i]=ids[j]
    return np.frombuffer(out.tobytes(),dtype=out.dtype)
