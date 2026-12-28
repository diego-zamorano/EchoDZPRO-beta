"""Fixed-trace seismic import: ReflexW paired headers, SEG-Y rev0/1 and explicit raw BIN.
ReflexW layout reference: https://www.sandmeier-geo.de/Download/dataformat.pdf
Modern 32-bit integer/double PAR layout verified against supplied 01R.
No guessing of projection, raw matrix dimensions or sampling frequency.
"""
import hashlib, math, re, struct
from pathlib import Path
import numpy as np
from .io import ByteSource, CancellationToken, InvalidRecording, UnsupportedFormat, BudgetExceeded, SourceChanged
from .bubbles_dat import read_csv
from .traditional import TraditionalImport
from echodzpro.domain.arrays import decode_grid, grid_snapshots
from echodzpro.domain import Profile, SourceIdentity, Axis, NativeCoordinates
from echodzpro.projects import Entry, Project

STREAMS=("reflex:raw","reflex:processed","segy:section","bubbles:bin")
def sibling(path,suffix):
    path=Path(path)
    matches=[p for p in path.parent.iterdir() if p.is_file() and p.stem.casefold()==path.stem.casefold() and p.suffix.casefold()==suffix.casefold()]
    if len(matches)>1:raise InvalidRecording(f"Ambiguous {suffix} companion for {path.name}.")
    return matches[0] if matches else None

def canonical(path):
    p=Path(path).resolve()
    ext=p.suffix.lower()
    if ext==".par" or re.fullmatch(r"\.\d{2}r",ext):
        q=sibling(p,".dat" if ext==".par" else ext[:-1]+"t")
        if q is None:raise InvalidRecording(f"Missing data companion for {p.name}.")
        return q.resolve()
    return p

def reflex_header(path):
    p=Path(path); ext=p.suffix.lower()
    if ext==".dat":return sibling(p,".par")
    if re.fullmatch(r"\.\d{2}t",ext):return sibling(p,ext[:-1]+"r")
    return None

def reflex_info(path):
    p=canonical(path); q=reflex_header(p)
    if q is None:raise InvalidRecording("ReflexW requires the matching PAR or processing R header.")
    src=ByteSource(q)
    if not 532<=src.size<=1024**2:raise InvalidRecording("Unsupported ReflexW parameter header size.")
    b=src.read(0,src.size)
    def s(i):
        off=(i-1)*21;n=b[off]
        return b[off+1:off+1+n].decode("ascii",errors="replace").strip().lower() if n<=20 else ""
    timeunit=s(14); dist=s(13)
    if timeunit not in ("ms","s","us","ns"):raise UnsupportedFormat("Unrecognized ReflexW time unit.")
    if timeunit in ("ns","us"):raise UnsupportedFormat("ReflexW radar/short-time files outside current seismic scope.")
    factor={"ms":1.,"s":1000.}[timeunit]
    candidates=[]
    for fmt in ("<16h2i20f","<16i2i20d"):
        if len(b)<420+struct.calcsize(fmt):continue
        a=struct.unpack_from(fmt,b,420)
        ns,nt,code=a[0],a[16],a[8]; dt,tmax,t0=a[19:22]
        if not (2<=ns<=65000 and 1<=nt<=1048576 and code in (2,3) and math.isfinite(dt) and dt>0 and math.isfinite(t0) and math.isfinite(tmax)):continue
        width=2 if code==2 else 4
        if p.stat().st_size != nt*(158+ns*width):continue
        candidates.append(dict(ns=ns,nt=nt,dtype="<i2" if code==2 else "<f4",dt=dt*factor,t0=t0*factor,dist=dist,header_sha=hashlib.sha256(b).hexdigest()))
    if len(candidates)!=1:raise InvalidRecording("Unsupported or inconsistent ReflexW header/data geometry.")
    return candidates[0]

def segy_info(path,token=None):
    from .formats import default_registry,Format
    src=ByteSource(path)
    c=default_registry().detect(src,token=token)
    if c.format is not Format.SEGY:raise UnsupportedFormat("Expected SEG-Y.")
    b=src.read(3200,400,token=token)
    endian=">" if c.evidence.startswith("big") else "<"
    dt,ns,code,ext=[struct.unpack_from(endian+"H",b,i)[0] for i in (16,20,24,304)]
    rev2='EchoDZPRO seismic SEG-Y Rev 2.1' in c.evidence
    if rev2:
        ns=struct.unpack_from('>I',b,68)[0]
        dt=struct.unpack_from('>d',b,72)[0]
    start=3600+3200*ext; width=2 if code==3 else 4
    nt=(src.size-start)//(240+ns*width)
    return dict(ns=ns,nt=nt,dt=dt/1000.,start=start,code=code,width=width,endian=endian,measure=struct.unpack_from(endian+"H",b,54)[0],rev2=rev2)

def ibm32(data,endian):
    """IBM hexadecimal float, computed in float64 before checked conversion."""
    u=np.frombuffer(data,dtype=endian+"u4")
    v=np.ldexp((u&0xffffff).astype(np.float64),4*((u>>24)&127).astype(np.int32)-280)
    v=np.where(u>>31,-v,v)
    # Float64 preserves all 24-bit mantissas, including values outside IEEE32 range.
    return v

def _budget(ns,nt,dtype,budget,cache_directory):
    if type(budget) is not int or budget<=0:raise ValueError("Invalid memory budget.")
    if ns<2 or nt<1 or ((2*np.dtype(dtype).itemsize+4)*ns*nt if cache_directory is None else 0)+1024*nt+64*ns>budget:
        raise BudgetExceeded("Seismic profile exceeds memory budget.")

def _snapshot(c,axes):
    def vec(a):return [float(v) if np.isfinite(v) else None for v in a]
    return {"coordinates":None if c is None else {"x":vec(c.x),"y":vec(c.y),"x_unit":c.x_unit,"y_unit":c.y_unit,"crs":c.crs,"z":None if c.z is None else vec(c.z),"z_unit":c.z_unit,"vertical_reference":c.vertical_reference},
            "axes":[{"kind":str(a.kind),"values":vec(a.values),"unit":a.unit,"reference":a.reference} for a in axes]}

def metadata(profile):
    m=_snapshot(profile.coordinates,profile.trace_axes)
    m.update(ns=profile.shape[0],dt=float(profile.sample_axes[0].values[1]-profile.sample_axes[0].values[0]),reference=profile.sample_axes[0].reference)
    return m

def _restore(m):
    c=m["coordinates"]
    if c is not None:
        c=dict(c)
        for k in ("x","y","z"):
            if c[k] is not None:c[k]=np.asarray(c[k],dtype=float)
        c=NativeCoordinates(**c)
    axes=[Axis(a["kind"],np.asarray(a["values"],dtype=float),a["unit"],a["reference"]) for a in m["axes"]]
    return c,axes

def _projected_bin_csv(path, nt, crs, token):
    """Explicit headerless Easting, Northing, elevation (m), one-based trace."""
    from pyproj import CRS
    from pyproj.exceptions import CRSError
    try:
        projection = CRS.from_user_input(crs) if crs else None
    except (CRSError, ValueError) as exc:
        raise InvalidRecording("Invalid projected CRS.") from exc
    if projection is not None and (not projection.is_projected or any(
        axis.unit_name not in ("metre", "meter") for axis in projection.axis_info[:2]
    )):
        raise InvalidRecording("BIN coordinates require a projected CRS in metres.")
    xyz = np.empty((nt, 3), dtype=float)
    count = 0
    with Path(path).open(encoding="utf-8-sig") as stream:
        for count, line in enumerate(stream, 1):
            token.check()
            fields = line.strip().split(",")
            if count > nt or len(fields) != 4 or fields[3].strip() != str(count):
                raise InvalidRecording(f"Expected E,N,Z,trace with sequential IDs from 1 at row {count}.")
            try:
                xyz[count-1] = fields[:3]
            except ValueError as exc:
                raise InvalidRecording(f"Invalid numeric field at row {count}.") from exc
    if count != nt or not np.isfinite(xyz).all():
        raise InvalidRecording("Expected one finite E,N,Z row per BIN trace.")
    return NativeCoordinates(xyz[:,0], xyz[:,1], x_unit="m", y_unit="m",
                             z=xyz[:,2], z_unit="m", crs=projection.to_string() if projection else None)


def _gps(path,nt,coords,axes,csv_path,crs,token,dat_metadata,reverse_csv):
    if dat_metadata is not None:return _restore(dat_metadata)
    if csv_path is None and (coords is None or coords.crs is None):
        csv_path=sibling(path,".csv")
    if csv_path and (crs or str(csv_path).lower().endswith("_utm.csv")) and Path(path).suffix.lower() == ".bin":
        return _projected_bin_csv(csv_path, nt, crs, token), axes
    if csv_path:
        rows=np.asarray(read_csv(csv_path,nt,token),dtype=float)
        if reverse_csv:
            if np.isfinite(rows[:,3]).any():
                raise InvalidRecording("Cannot reverse time-stamped GPS rows. Supply a trace-matched CSV.")
            rows = rows[::-1]
        z=rows[:,2];utc=rows[:,3]
        coords=NativeCoordinates(rows[:,0],rows[:,1],x_unit="deg",y_unit="deg",crs="EPSG:4326",
                                 z=z if np.isfinite(z).any() else None,z_unit="m" if np.isfinite(z).any() else None)
        if np.isfinite(utc).all():
            utc=utc+np.r_[0,np.cumsum(np.diff(utc)<-43200)]*86400
            if np.any(np.diff(utc)<0):raise InvalidRecording("Non-monotonic CSV UTC.")
            axes=[Axis("acquisition_time",utc,"s","CSV UTC seconds of day, unwrapped")]
    elif crs and coords is not None:
        from pyproj import CRS
        c=CRS.from_user_input(crs)
        if not (c.is_projected or c.is_geographic):raise InvalidRecording("Expected horizontal geographic/projected CRS.")
        coords=NativeCoordinates(coords.x,coords.y,x_unit=coords.x_unit,y_unit=coords.y_unit,crs=c.to_string(),z=coords.z,z_unit=coords.z_unit)
        # Check units and geographic bounds using the same conventions as the map.
        unit=c.axis_info[0].unit_name.lower()
        if (coords.x_unit=="m" and unit not in ("metre","meter")) or (coords.x_unit=="deg" and unit!="degree") or (coords.x_unit=="ft" and unit!="foot") or coords.x_unit not in ("m","deg","ft"):raise InvalidRecording("CRS units do not match native coordinates.")
        if c.is_geographic and (np.any(abs(coords.x[coords.horizontal_valid])>180) or np.any(abs(coords.y[coords.horizontal_valid])>90)):raise InvalidRecording("Geographic coordinates out of bounds.")
    return coords,axes

def _native(x,y,z,unit):
    x=np.asarray(x,float);y=np.asarray(y,float);z=np.asarray(z,float)
    ok=np.isfinite(x)&np.isfinite(y)&((x!=0)|(y!=0))
    if not ok.any():return None
    x[~ok]=np.nan;y[~ok]=np.nan;z[~np.isfinite(z)|~ok]=np.nan
    if unit=="deg" and (np.any(abs(x[ok])>180) or np.any(abs(y[ok])>90)):raise InvalidRecording("Geographic coordinates out of bounds.")
    return NativeCoordinates(x,y,x_unit=unit,y_unit=unit,z=z if np.isfinite(z).any() else None,z_unit="m" if np.isfinite(z).any() else None)

def read_extended(path,*,sample_rate_hz=None,samples_per_trace=None,csv_path=None,reverse_csv=False,crs=None,dat_metadata=None,token=None,progress=None,max_profile_bytes=1024**3,cache_directory=None):
    token=token or CancellationToken();path=canonical(path);src=ByteSource(path);ext=path.suffix.lower()
    token.check()
    if ext==".bin":
        if dat_metadata is not None:
            samples_per_trace=dat_metadata["ns"];sample_rate_hz=1000/dat_metadata["dt"]
        if type(samples_per_trace) is not int or samples_per_trace<2 or src.size%(4*samples_per_trace):raise InvalidRecording("BIN requires confirmed samples per trace and exact Float32 trace-major size.")
        if not isinstance(sample_rate_hz,(int,float)) or not math.isfinite(sample_rate_hz) or sample_rate_hz<=0:raise InvalidRecording("BIN requires confirmed sampling frequency.")
        ns=samples_per_trace;nt=src.size//(4*ns);dt=1000/sample_rate_hz;t0=0.;start=0;head=0;dtype="<f4";stream="bubbles:bin";ref="raw trace-major little-endian Float32";unit=None
    elif ext in (".sgy",".segy",".seg"):
        info=segy_info(path,token);ns,nt,dt,start,code,width,en,measure=[info[k] for k in ("ns","nt","dt","start","code","width","endian","measure")]
        t0=None;head=240;dtype={1:"f8",2:"i4",3:"i2",5:"f4"}[code];stream="segy:section";ref=f"SEG-Y format {code}; {en}";unit="m" if measure==1 else "ft" if measure==2 else "unknown"
    else:
        info=reflex_info(path);ns,nt,dt,t0,dtype=[info[k] for k in ("ns","nt","dt","t0","dtype")]
        start=0;head=158;stream="reflex:raw" if ext==".dat" else "reflex:processed";ref=f"ReflexW {stream}; companion SHA256={info['header_sha']}";unit="m" if info["dist"]=="meter" else "unknown"
    if type(reverse_csv) is not bool or (reverse_csv and (
            not stream.startswith("reflex:") or dat_metadata is not None
            or not csv_path or not str(csv_path).lower().endswith("_latlon.csv"))):
        raise InvalidRecording("Reverse GPS requires a newly selected ReflexW LatLon CSV.")
    if stream.startswith("reflex:"):
        reversed_ref = "Reversed GPS rows; " + ref
        if reverse_csv or (dat_metadata is not None and dat_metadata["reference"] == reversed_ref):
            ref = reversed_ref
    if not math.isfinite(dt) or dt<=0:raise InvalidRecording("Invalid sample interval.")
    delay_geometry=None
    if stream=="segy:section" and not info.get('rev2',False):
        from .segy_delay_preflight import inspect_delay_geometry
        candidate=inspect_delay_geometry(path,token=token,max_traces=max(1,nt),max_grid_cells=2**63-1)
        if len(set(candidate.delays_ms))>1 or candidate.delays_ms[0]<0:
            if not candidate.aligned:raise UnsupportedFormat("Variable SEG-Y delays are not aligned to the sampling interval.")
            if candidate.grid_samples*nt>100_000_000:raise BudgetExceeded("Aligned SEG-Y grid exceeds cell budget.")
            delay_geometry=candidate
    grid_ns=delay_geometry.grid_samples if delay_geometry else ns
    _budget(grid_ns,nt,dtype,max_profile_bytes,cache_directory)
    extension=None
    valid=None
    records=np.arange(1,nt+1,dtype=np.int64)
    amplitude_unit="imported native amplitudes"
    if stream=="segy:section":
        from echodzpro.segy_export import read_extension
        extension=read_extension(src,start,ns,nt,dt,token,cache_directory=cache_directory,max_profile_bytes=max_profile_bytes)
        if extension is not None:
            product,valid=extension
            traces=hashlib.sha256()
            records=product["records"]
            amplitude_unit=product["amplitude_unit"]
    if delay_geometry and extension is not None:raise UnsupportedFormat("Variable delay in an EchoDZPRO extension is unsupported.")
    raw=decode_grid((grid_ns,nt),np.dtype(dtype).newbyteorder("="),cache_directory)
    if delay_geometry:
        raw[:]=0
        valid=decode_grid((grid_ns,nt),bool,cache_directory);valid[:]=False
    xyz=np.full((nt,3),np.nan); units=set()
    digest=hashlib.sha256()
    with src.path.open("rb") as f:
        src._verify(f)
        if start:
            left=start
            while left:
                token.check()
                prefix=f.read(min(left,1024**2))
                if not prefix:raise InvalidRecording("Truncated SEG-Y headers.")
                digest.update(prefix);left-=len(prefix)
        for j in range(nt):
            token.check();h=f.read(head)
            nbytes=ns*(width if stream=="segy:section" else np.dtype(dtype).itemsize)
            b=f.read(nbytes)
            if len(h)!=head or len(b)!=nbytes:raise InvalidRecording(f"Truncated trace {j+1}.")
            digest.update(h);digest.update(b)
            if extension is not None:
                traces.update(h)
                traces.update(b)
            if stream=="segy:section":
                tr_ns,tr_dt=struct.unpack_from(en+"HH",h,114)
                delay=struct.unpack_from(en+"h",h,108)[0]
                if tr_ns not in (0,ns) or tr_dt not in (0,round(dt*1000)):raise UnsupportedFormat("Variable SEG-Y sampling not supported.")
                if t0 is None:t0=float(delay)
                elif t0!=delay and not delay_geometry:raise UnsupportedFormat("Variable SEG-Y trace delay not supported.")
                v=ibm32(b,en) if code==1 else np.frombuffer(b,dtype=en+dtype)
                sc,cs,cu=struct.unpack_from(en+"hh",h,68)+(struct.unpack_from(en+"h",h,88)[0],)
                scale=lambda n:1. if n==0 else n if n>0 else 1./abs(n)
                x,y=struct.unpack_from(en+"ii",h,72)
                z=struct.unpack_from(en+"i",h,44)[0]*scale(sc)
                if x or y:
                    if cu==2:x=x*scale(cs)/3600;y=y*scale(cs)/3600;u="deg"
                    elif cu==3:x=x*scale(cs);y=y*scale(cs);u="deg"
                    elif cu in (0,1):x=x*scale(cs);y=y*scale(cs);u=unit
                    else:raise UnsupportedFormat("SEG-Y coordinate units unsupported; use a supported export.")
                    units.add(u);xyz[j]=[x,y,z if unit=="m" else z*.3048 if unit=="ft" else np.nan]
            elif head:
                tr_ns=struct.unpack_from("<i",h,4)[0]
                if tr_ns not in (0,ns):raise InvalidRecording(f"ReflexW trace {j+1} sample count mismatch.")
                v=np.frombuffer(b,dtype=dtype)
                x,y=struct.unpack_from("<dd",h,54)
                z=struct.unpack_from("<d",h,38)[0]
                xyz[j]=[x,y,z]
            else:v=np.frombuffer(b,dtype=dtype)
            if not np.isfinite(v).all():raise InvalidRecording(f"Nonfinite sample in trace {j+1}.")
            if delay_geometry:
                k=(delay*1000-delay_geometry.first_us)//delay_geometry.interval_us
                raw[k:k+ns,j]=v;valid[k:k+ns,j]=True
            else:raw[:,j]=v
            if progress and j%64==0:progress("Reading "+stream,j,nt)
        if f.read(1):raise InvalidRecording("Unexpected trailing bytes.")
        src._verify(f)
    if len(units)>1:raise UnsupportedFormat("Mixed SEG-Y coordinate units.")
    if stream=="segy:section" and units:unit=units.pop()
    coords=None if unit is None else _native(*xyz.T,unit)
    if stream=="segy:section" and dat_metadata is None and csv_path is None:
        from echodzpro.projects.merge import read_archive
        archive=read_archive(path,digest.hexdigest())
        if archive is not None:dat_metadata=archive["metadata"]
    if extension is not None:
        if traces.hexdigest()!=product.get("trace_sha256") or t0!=product.get("delay_ms"):
            raise InvalidRecording("EchoDZPRO trace integrity mismatch.")
        if dat_metadata is None and csv_path is None:
            dat_metadata=dict(product["geometry"],ns=ns,dt=dt,reference=ref)
            if crs and dat_metadata.get("coordinates") is not None:
                from pyproj import CRS
                saved=dat_metadata["coordinates"].get("crs")
                if saved and not CRS.from_user_input(saved).equals(CRS.from_user_input(crs)):
                    raise InvalidRecording("Conflicting SEG-Y CRS.")
                dat_metadata["coordinates"]["crs"]=crs
    coords,axes=_gps(path,nt,coords,[],csv_path,crs,token,dat_metadata,reverse_csv)
    if dat_metadata is not None and (dat_metadata["ns"]!=grid_ns or not math.isclose(dat_metadata["dt"],dt,rel_tol=1e-12) or dat_metadata["reference"]!=ref):raise InvalidRecording("Saved seismic geometry/header differs from source.")
    sha=digest.hexdigest()
    if src.sha256(token=token)!=sha:raise SourceChanged("Seismic source changed during import.")
    if stream.startswith("reflex:") and reflex_info(path)["header_sha"]!=info["header_sha"]:raise SourceChanged("ReflexW companion changed during import.")
    raw,valid=grid_snapshots(raw,valid,cache_directory,max_profile_bytes,token.check)
    grid_t0=delay_geometry.first_us/1000 if delay_geometry else float(t0)
    p=Profile(source=SourceIdentity(sha,stream),modality="Seismics",amplitudes=raw,record_ids=records,valid_mask=valid,
              amplitude_unit=amplitude_unit,sample_axes=[Axis("two_way_time",grid_t0+np.arange(grid_ns,dtype=float)*dt,"ms",ref)],trace_axes=axes,coordinates=coords,
              segy_delays_ms=None if delay_geometry is None else delay_geometry.delays_ms,
              segy_native_samples=None if delay_geometry is None else ns)
    if progress:progress("Decoded "+stream,nt,nt)
    token.check()
    return p

def import_extended(path,**kwargs):
    path=canonical(path);p=read_extended(path,**kwargs)
    entry=Entry.create(f"seismic-{p.source.sha256}:{p.source.stream}",path,p)
    archive=None
    if p.source.stream=="segy:section" and kwargs.get("dat_metadata") is None:
        from echodzpro.projects.merge import read_archive
        from echodzpro.projects.storage import fingerprint,load_catalog
        from dataclasses import replace
        archive=read_archive(path,p.source.sha256)
        if archive is not None:
            if fingerprint(p)!=archive["fingerprint"]:raise InvalidRecording("Merge archive geometry differs from recording.")
            entry=replace(entry,catalog=load_catalog(p,archive["catalog"]))
    from echodzpro.projects.merge import restore_annotations
    return TraditionalImport(restore_annotations(Project([entry]),entry,archive),(),())
