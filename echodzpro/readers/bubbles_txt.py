"""Bubbles TXT reader. Signed left-aligned words, not IEEE binary32."""
from dataclasses import dataclass
import hashlib
import math
import re
import numpy as np
from .io import ByteSource, CancellationToken, InvalidRecording, BudgetExceeded, SourceChanged, UnsupportedFormat
from .formats import default_registry, Format
from echodzpro.domain.arrays import decode_grid, grid_snapshots
from echodzpro.domain import Profile, SourceIdentity, Axis, NativeCoordinates
from echodzpro.projects import Entry, Project
from .traditional import TraditionalImport

MAX_LINE=4*1024**2
HEADER=re.compile(rb"SAMPLERATE[ \t]+([0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
PREFIX=re.compile(rb"TRAZA[ \t]+([NS])([0-9]{2})([0-9]{2}\.[0-9]+)[ \t]+([EW])([0-9]{3})([0-9]{2}\.[0-9]+)[ \t]+(?:Z(-?[0-9]+(?:\.[0-9]*)?)[ \t]+)?UTC([0-9]{6}(?:\.[0-9]+)?)[ \t]+0x")
HEX=re.compile(rb"[0-9a-fA-F]+")
@dataclass(frozen=True, slots=True)
class TraceHeader:
    record_id:int
    start:int
    end:int
    hex_length:int
    latitude:float
    longitude:float
    z:float
    utc_seconds:float

@dataclass(frozen=True, slots=True)
class BubblesTXT:
    profile:Profile
    sample_rate_hz:float
    headers:tuple
    rejected_record_ids:tuple
    has_24bit:bool
    invalid_utc_record_ids:tuple=()
    def summary(self):
        p=self.profile
        return {"format":"Bubbles TXT","sha256":p.source.sha256,"sample_rate_hz":self.sample_rate_hz,
                "traces":p.shape[1],"samples_per_trace":p.shape[0],"dt_ms":1000/self.sample_rate_hz,
                "twt_last_ms":float(p.sample_axes[0].values[-1]),"source_records":len(self.headers),
                "rejected_records":list(self.rejected_record_ids),"invalid_utc_records":list(self.invalid_utc_record_ids),"has_24bit":self.has_24bit,
                "amplitude_unit":p.amplitude_unit,"crs":p.coordinates.crs,"vertical_reference":p.coordinates.vertical_reference,
                "utc_first_seconds_of_day":next(h.utc_seconds for h in self.headers if h.record_id==p.record_ids[0]),
                "utc_last_seconds_of_day":next(h.utc_seconds for h in reversed(self.headers) if h.record_id==p.record_ids[-1]),
                "elapsed_seconds":float(p.trace_axes[0].values[-1]) if np.isfinite(p.trace_axes[0].values[-1]) else None,
                "latitude_bounds":[float(np.min(p.coordinates.y)),float(np.max(p.coordinates.y))],
                "longitude_bounds":[float(np.min(p.coordinates.x)),float(np.max(p.coordinates.x))],
                "z_present":p.coordinates.z is not None}

def _coordinate(sign,deg,minute,limit):
    d,m=int(deg),float(minute)
    if not 0<=m<60 or d>limit or (d==limit and m!=0):
        raise ValueError("Invalid coordinate degrees/minutes")
    return (-1 if sign in (b"S",b"W") else 1)*(d+m/60)

def _header(line,i,start,end):
    m=PREFIX.match(line)
    if m is None:raise InvalidRecording(f"Source trace {i}: invalid TRAZA header.")
    payload=line[m.end():]
    if not HEX.fullmatch(payload):
        raise InvalidRecording(f"Source trace {i}: invalid hexadecimal payload.")
    try:
        lat=_coordinate(*m.group(1,2,3),90)
        lon=_coordinate(*m.group(4,5,6),180)
        z=float(m[7]) if m[7] else math.nan
        clock=m[8]
        hh,mm,ss=int(clock[:2]),int(clock[2:4]),float(clock[4:])
        if hh>=24 or mm>=60 or ss>=60 or math.isinf(z):
            raise ValueError("Invalid UTC or Z")
    except ValueError as exc:
        raise InvalidRecording(f"Source trace {i}: {exc}.") from exc
    return TraceHeader(i,start,end,len(payload),lat,lon,z,hh*3600+mm*60+ss),payload

def _lines(f,source,token):
    while True:
        token.check()
        start=f.tell()
        line=f.readline(MAX_LINE+1)
        if not line:return
        if len(line)>MAX_LINE:raise BudgetExceeded("Bubbles TXT trace exceeds 4 MiB line budget.")
        yield start,f.tell(),line

def read_bubbles_txt(path,*,token=None,progress=None,max_profile_bytes=1024**3,cache_directory=None):
    """Two read-only passes with hash/stat verification and bounded line buffers.

    Like MATLAB, allow a minority of irregular-length records only if a
    unique dominant complete length accounts for >=90% of all records.
    Never silently interpolate GPS or timestamps; report excluded IDs.
    """
    if type(max_profile_bytes) is not int or max_profile_bytes<=0:
        raise ValueError("Invalid profile memory budget.")
    token=token or CancellationToken()
    source=ByteSource(path)
    if default_registry().detect(source,token=token).format is not Format.BUBBLES_TXT:
        raise UnsupportedFormat("Expected Bubbles TXT.")
    def stage(name,d,t):
        token.check()
        if progress:progress(name,d,t)
        token.check()
    rows=[]; counts={}; digest=hashlib.sha256()
    stage("Indexing Bubbles TXT",0,source.size)
    with source.path.open("rb") as f:
        source._verify(f)
        first=f.readline(MAX_LINE+1)
        m=HEADER.fullmatch(first.strip())
        if not m or len(first)>MAX_LINE:raise InvalidRecording("Invalid SAMPLERATE header.")
        rate=float(m[1])
        if not math.isfinite(rate) or rate<=0 or not math.isfinite(1000/rate) or 1000/rate==0:
            raise InvalidRecording("Invalid sample rate.")
        digest.update(first)
        for start,end,line in _lines(f,source,token):
            digest.update(line)
            clean=line.strip()
            if not clean:continue
            if (len(rows)+1)*1024>max_profile_bytes:
                raise BudgetExceeded("Bubbles TXT trace index exceeds memory budget.")
            row,_=_header(clean,len(rows)+1,start,end)
            rows.append(row)
            n=row.hex_length
            if n>=16 and n%8==0:counts[n]=counts.get(n,0)+1
            if len(rows)%128==0:stage("Indexing Bubbles TXT",end,source.size)
        source._verify(f)
    if not counts:raise InvalidRecording("No complete Bubbles TXT traces.")
    dominant=max(counts,key=counts.get)
    nt=counts[dominant]; ns=dominant//8
    if 10*nt<9*len(rows):raise InvalidRecording("Mixed/damaged TXT: dominant sample count covers less than 90% of records.")
    # Float32 input + immutable snapshot, validity masks, index, and line scratch.
    estimate=(12*ns*nt if cache_directory is None else 0)+1024*len(rows)+8*dominant+8*ns
    if estimate>max_profile_bytes:raise BudgetExceeded(f"Bubbles TXT requires about {estimate/1048576:.1f} MiB; budget {max_profile_bytes/1048576:.1f} MiB.")
    retained=[h for h in rows if h.hex_length==dominant]
    rejected=tuple(h.record_id for h in rows if h.hex_length!=dominant)
    utc=np.array([h.utc_seconds for h in retained],dtype=np.float64)
    offsets=np.r_[0,np.cumsum(np.diff(utc)<-43200)]*86400
    utc+=offsets
    time=utc-utc[0]
    # Preserve source identity and amplitudes. A trace with an out-of-order
    # clock remains in position but is explicitly masked as NoData.
    bad_utc=utc < np.maximum.accumulate(utc)
    invalid_utc=tuple(h.record_id for h,bad in zip(retained,bad_utc) if bad)
    time[bad_utc]=np.nan
    samples=decode_grid((ns,nt),np.float32,cache_directory)
    sha=digest.hexdigest(); second=hashlib.sha256(); j=0; i=0; has24=False
    stage("Decoding Bubbles TXT",0,source.size)
    with source.path.open("rb") as f:
        source._verify(f)
        second.update(f.readline(MAX_LINE+1))
        for start,end,line in _lines(f,source,token):
            second.update(line)
            clean=line.strip()
            if not clean:continue
            h,payload=_header(clean,i+1,start,end)
            if i>=len(rows) or h.start!=rows[i].start or h.end!=rows[i].end or h.hex_length!=rows[i].hex_length:
                raise SourceChanged("Bubbles TXT layout changed.")
            i+=1
            if h.hex_length!=dominant:continue
            raw=np.frombuffer(bytes.fromhex(payload.decode("ascii")),dtype=">i4")
            if np.any(raw & 255):
                raise UnsupportedFormat(f"Source trace {i}: unsupported Bubbles word; low byte must be zero.")
            has24=has24 or bool(np.any(raw & 0xff00))
            samples[:,j]=raw.astype(np.float32)/65536
            j+=1
            if j%128==0:stage("Decoding Bubbles TXT",end,source.size)
        source._verify(f)
    if j!=nt or i!=len(rows) or sha!=second.hexdigest():raise SourceChanged("Bubbles TXT content changed.")
    stage("Building immutable seismic profile",source.size,source.size)
    twt=np.arange(ns,dtype=np.float64)*(1000/rate)
    if not np.isfinite(twt).all():raise InvalidRecording("TWT axis overflow.")
    z=np.array([h.z for h in retained])
    coords=NativeCoordinates([h.longitude for h in retained],[h.latitude for h in retained],
        x_unit="deg",y_unit="deg",z=z if np.isfinite(z).any() else None,
        z_unit="m" if np.isfinite(z).any() else None)
    valid=None
    if invalid_utc:
        valid=decode_grid(samples.shape,np.bool_,cache_directory)
        valid[:]=True
        valid[:,bad_utc]=False
    samples,valid=grid_snapshots(samples,valid,cache_directory,max_profile_bytes,token.check)
    profile=Profile(source=SourceIdentity(sha,"bubbles:txt"),modality="Seismics",amplitudes=samples,
        record_ids=[h.record_id for h in retained],amplitude_unit="16-bit-equivalent counts",
        sample_axes=[Axis("two_way_time",twt,"ms","record start")],
        trace_axes=[Axis("acquisition_time",time,"s","first retained UTC fix; repeats preserved"+("; out-of-order UTC marked unknown" if invalid_utc else ""))],
        coordinates=coords,valid_mask=valid)
    token.check()
    return BubblesTXT(profile,rate,tuple(rows),rejected,has24,invalid_utc)

def import_bubbles_txt(path,**kwargs):
    result=read_bubbles_txt(path,**kwargs)
    p=result.profile
    entry=Entry.create(f"bubbles-{p.source.sha256}:txt",path,p)
    from echodzpro.projects.merge import read_archive
    from echodzpro.projects.storage import fingerprint,load_catalog
    from dataclasses import replace
    archive=read_archive(path,p.source.sha256)
    if archive is not None:
        if fingerprint(p)!=archive["fingerprint"]:raise InvalidRecording("Merge archive geometry differs from recording.")
        entry=replace(entry,catalog=load_catalog(p,archive["catalog"]))
    unavailable=[]
    if result.rejected_record_ids:
        unavailable.append(f"{len(result.rejected_record_ids)} irregular traces excluded; original IDs retained: "+", ".join(map(str,result.rejected_record_ids[:40]))+(" ..." if len(result.rejected_record_ids)>40 else ""))
    if result.invalid_utc_record_ids:
        unavailable.append(f"{len(result.invalid_utc_record_ids)} trace(s) masked as NoData due to out-of-order UTC timestamp(s). Source trace IDs: "+", ".join(map(str,result.invalid_utc_record_ids[:40]))+(" ..." if len(result.invalid_utc_record_ids)>40 else ""))
    from echodzpro.projects.merge import restore_annotations
    return TraditionalImport(restore_annotations(Project([entry]),entry,archive),(),tuple(unavailable))
