"""SEG-Y rev 1, IEEE Float32. Original trace identity and mask in extended text."""
import base64
from contextlib import closing
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import numpy as np

from .domain import Modality, AxisKind
from .exports import _atomic, _source, metadata
from .filters1d import sample_rate
from .readers.io import CancellationToken, InvalidRecording
from .spatial import grid

MARKER = b"C01 ECHODZPRO SEG-Y REV 1 | SEISMIC SECTION"
EXTENSION_LABEL = "EXTENDED TEXT: ECHODZPRO JSON V1."
LIMIT = 32*1024**2


def sampling(profile):
    if profile.modality is not Modality.SEISMICS:
        raise ValueError("Use a seismic section.")
    axis=next(a for a in profile.sample_axes if a.kind==AxisKind.TWO_WAY_TIME)
    origin=float(axis.values[0])*{"s":1e3,"ms":1.,"us":1e-3,"ns":1e-6}[axis.unit]
    dt=1e6/sample_rate(profile)
    return origin,dt


def blocks(profile,stack,token):
    ns,nt=profile.shape
    if stack is not None:stack.validate_profile(profile)
    size=max(1,min(256,1_500_000//ns))
    for start in range(0,nt,size):
        token.check()
        stop=min(nt,start+size)
        if stack is not None and stack.layers:
            y=grid(stack,profile,np.arange(ns),np.arange(start,stop))
        else:
            sl=slice(start,stop)
            y=np.where(profile.valid_mask[:,sl],profile.amplitudes[:,sl].astype(float),np.nan)
        yield start,y


def _scale(values):
    maximum=np.max(np.abs(values),initial=0.)
    for factor in (10000,1000,100,10,1):
        if maximum*factor<=2147483647:return factor
    raise ValueError("Coordinate outside SEG-Y range.")


def _geometry(profile,crs):
    c=profile.coordinates
    if c is None:return None,1,0,1,1
    if c.crs or crs:_source(profile,crs)
    if c.x_unit!=c.y_unit or c.x_unit not in ("m","ft","deg"):
        raise ValueError("SEG-Y requires metres, feet or degrees.")
    geographic=c.x_unit=="deg"
    xy=np.column_stack((c.x,c.y))*(3600 if geographic else 1)
    xy[~c.horizontal_valid]=np.nan
    measure=2 if c.x_unit=="ft" else 1
    factor=_scale(xy[np.isfinite(xy)])
    zfactor=1
    if c.z is not None and c.z_unit==("ft" if measure==2 else "m"):
        zfactor=_scale(c.z[np.isfinite(c.z)])
    return xy,factor,2 if geographic else 1,measure,zfactor


def _headers(ns,dt,measure,payload,info):
    count=(len(payload)+3199)//3200
    if len(payload)>LIMIT or count>32767:
        raise ValueError("Extended metadata exceeds the SEG-Y export limit.")
    lines=[MARKER.decode()[4:], "IEEE FLOAT32 BIG ENDIAN | FIXED TRACE LENGTH | TWT",
           "PRODUCT "+info["product"], "UNIT "+info["amplitude_unit"],
           "SOURCE SHA256 "+info["source_sha256"],
           "CRS "+str(info["crs"] or "UNASSIGNED"),
           "NODATA: ZERO IN TRACE DATA. SEE PACKED VALIDITY MASK IN EXTENDED TEXT.",
           EXTENSION_LABEL + " TRACE-MAJOR MASK, BIG BIT ORDER.",
           "ORIGINAL RECORD IDS AND EXACT COORDINATES IN EXTENDED TEXT."]
    lines.append("META SHA256 "+hashlib.sha256(payload).hexdigest())
    lines += [""]*(39-len(lines))+["END TEXTUAL HEADER"]
    text=b"".join(f"C{i:02d} {s[:76]:76}".encode("ascii","replace") for i,s in enumerate(lines,1))
    binary=bytearray(400)
    for pos,value in ((16,dt),(18,dt),(20,ns),(22,ns),(24,5),(54,measure),(300,256),(302,1),(304,count)):
        struct.pack_into(">H",binary,pos,value)
    return text+binary+payload.ljust(3200*count,b" ")


def export_segy(profile,path,*,stack=None,source_crs=None,token=None,progress=None):
    from .readers.seismic_extended import _snapshot
    token=token or CancellationToken()
    if Path(path).suffix.lower() not in (".sgy",".segy"):raise ValueError("Use .sgy or .segy.")
    t0,dt=sampling(profile)
    ns,nt=profile.shape
    if (not 2<=ns<=65535 or not 1<=dt<=65535 or abs(dt-round(dt))>1e-6
            or abs(t0-round(t0))>1e-7 or not -32768<=t0<=32767):
        raise ValueError("Rev 1 requires integer microseconds, integer delay in ms and <=65535 samples.")
    dt,t0=round(dt),round(t0)
    xy,factor,units,measure,zfactor=_geometry(profile,source_crs)
    c=profile.coordinates
    info=metadata(profile,product="original" if stack is None else "filtered",
                  schema=1,ns=ns,nt=nt,dt_us=dt,delay_ms=t0,
                  processing=None if stack is None else stack.dump(),
                  records=profile.record_ids.tolist(),geometry=_snapshot(c,profile.trace_axes),
                  crs=(c.crs or source_crs) if c is not None else None)
    if info["geometry"]["coordinates"] is not None:
        info["geometry"]["coordinates"]["crs"]=info["crs"]
    def write(q):
        digest=hashlib.sha256()
        mask=bytearray()
        missing=False
        with tempfile.TemporaryFile(dir=q.parent) as data:
            for start,block in blocks(profile,stack,token):
                good=np.isfinite(block)
                if np.any(abs(block[good])>np.finfo(np.float32).max):
                    raise ValueError("Amplitude outside Float32 range.")
                missing |= not good.all()
                mask.extend(np.packbits(good.T,axis=1).tobytes())
                if len(mask)>LIMIT:raise ValueError("Validity mask exceeds export limit.")
                for k,trace in enumerate(block.T):
                    j=start+k
                    token.check()
                    header=bytearray(240)
                    struct.pack_into(">ii",header,0,j+1,j+1)
                    record=int(profile.record_ids[j])
                    if 0<=record<=2147483647:struct.pack_into(">i",header,8,record)
                    struct.pack_into(">h",header,28,1 if good[:,k].any() else 2)
                    struct.pack_into(">h",header,108,t0)
                    struct.pack_into(">HH",header,114,ns,dt)
                    if xy is not None and np.isfinite(xy[j]).all():
                        struct.pack_into(">hii",header,70,-factor,*np.rint(xy[j]*factor).astype(int))
                        struct.pack_into(">h",header,88,units)
                        if c.z is not None and np.isfinite(c.z[j]) and c.z_unit==("ft" if measure==2 else "m"):
                            struct.pack_into(">h",header,68,-zfactor)
                            struct.pack_into(">i",header,44,round(c.z[j]*zfactor))
                    payload=np.where(good[:,k],trace,0.).astype(">f4").tobytes()
                    data.write(header)
                    data.write(payload)
                    digest.update(header)
                    digest.update(payload)
                if progress:progress(start+block.shape[1],nt)
            info["valid"]=base64.b64encode(mask).decode("ascii") if missing else None
            info["trace_sha256"]=digest.hexdigest()
            extra=json.dumps(info,ensure_ascii=True,allow_nan=False,separators=(",",":")).encode("ascii")
            with q.open("wb") as f:
                f.write(_headers(ns,dt,measure,extra,info))
                data.seek(0)
                while chunk:=data.read(1024**2):
                    token.check()
                    f.write(chunk)
    return _atomic(path,write,token)


def read_extension(src,start,ns,nt,dt,token,*,cache_directory=None,max_profile_bytes=1024**3):
    from .projects.storage import unique
    if src.read(0,len(MARKER),token=token)!=MARKER:
        label = f"C08 {EXTENSION_LABEL}".encode("ascii")
        if src.read(7*80,len(label),token=token)==label:
            raise InvalidRecording("Invalid EchoDZPRO SEG-Y textual header.")
        return None
    if not 0<start-3600<=LIMIT+3200:raise InvalidRecording("Missing or oversized extended text.")
    try:
        with closing(src.blocks(offset=3600,count=start-3600,token=token)) as blocks:
            text=b"".join(blocks).rstrip(b" ")
        if src.read(9*80+16,64,token=token)!=hashlib.sha256(text).hexdigest().encode("ascii"):
            raise ValueError
        d=json.loads(text.decode("ascii"),object_pairs_hook=unique,
                     parse_constant=lambda _: (_ for _ in ()).throw(ValueError()))
        if (d["schema"]!=1 or d["ns"]!=ns or d["nt"]!=nt or d["dt_us"]!=round(dt*1000)
                or not isinstance(d["amplitude_unit"],str) or not d["amplitude_unit"]
                or len(d["records"])!=nt or any(type(i) is not int or not 0<=i<2**63 for i in d["records"])
                or len(set(d["records"]))!=nt or not isinstance(d["geometry"],dict)):
            raise ValueError
        mask=None
        if d["valid"] is not None:
            raw=base64.b64decode(d["valid"],validate=True)
            if len(raw)!=nt*((ns+7)//8):raise ValueError
            bits=np.frombuffer(raw,dtype=np.uint8).reshape(nt,-1)
            if cache_directory is None:
                mask=np.unpackbits(bits,axis=1,count=ns).T.view(bool)
            else:
                from .domain.arrays import decode_grid
                mask=decode_grid((ns,nt),bool,cache_directory)
                width=max(1,min(256,max_profile_bytes//(4*ns)))
                for start in range(0,nt,width):
                    token.check()
                    part=slice(start,start+width)
                    mask[:,part]=np.unpackbits(bits[part],axis=1,count=ns).T.view(bool)
            # The expanded mask is returned separately from the provenance.
            d.pop("valid")
        return d,mask
    except (TypeError,ValueError,KeyError,RecursionError,OverflowError) as exc:
        raise InvalidRecording("Invalid EchoDZPRO extended text.") from exc
