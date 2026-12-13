"""Verified Bubbles DAT variant: invariant 158-byte header and IEEE float32."""
import csv, hashlib, math
from pathlib import Path
import numpy as np
from .io import ByteSource, CancellationToken, InvalidRecording, BudgetExceeded, SourceChanged
from .formats import default_registry, Format
from .traditional import TraditionalImport
from echodzpro.domain.arrays import decode_grid, grid_snapshots
from echodzpro.domain import Profile, SourceIdentity, Axis, NativeCoordinates
from echodzpro.projects import Entry, Project

def read_csv(path, nt, token=None):
    token=token or CancellationToken()
    aliases={"latitude":"latitude_deg","longitude":"longitude_deg","altitude":"altitude_m","tracenumber":"trace","lat":"latitude_deg","lon":"longitude_deg","lng":"longitude_deg","latitud":"latitude_deg","longitud":"longitude_deg","elevation_m":"altitude_m","elevation":"altitude_m","altitud":"altitude_m"}
    cols={}; rows=[]
    with open(path,encoding="utf-8-sig",newline="") as f:
        reader=csv.reader(f)
        names=next(reader,[])
        # The named LatLon export has no header. Keep the first trace and
        # never apply this convention to an arbitrary four-column CSV.
        if Path(path).name.casefold().endswith("_latlon.csv") and len(names)==4:
            try:
                tuple(map(float, names))
            except ValueError:
                pass  # Standard named columns can use the same file suffix.
            else:
                f.seek(0)
                reader = csv.reader(f)
                names = ["latitude_deg", "longitude_deg", "altitude_m", "trace"]
        for i,n in enumerate(names):
            k=n.strip().lower(); k=aliases.get(k,k)
            if k in cols:raise InvalidRecording("Duplicate CSV column.")
            cols[k]=i
        if not {"latitude_deg","longitude_deg"}<=cols.keys():raise InvalidRecording("CSV needs Latitude_deg and Longitude_deg.")
        for row in reader:
            token.check()
            if len(rows)>=nt or len(row)!=len(names):raise InvalidRecording("CSV row count or width mismatch.")
            def get(k):return row[cols[k]].strip()
            try:
                if "trace" in cols and float(get("trace"))!=len(rows)+1:raise ValueError("Trace must be 1..N in source order.")
                lat,lon=float(get("latitude_deg")),float(get("longitude_deg"))
                if not (-90<=lat<=90 and -180<=lon<=180):raise ValueError("Invalid GPS.")
                z=float(get("altitude_m") or "nan") if "altitude_m" in cols else math.nan
                utc=float(get("utc_seconds")) if "utc_seconds" in cols else None
                if math.isinf(z) or (utc is not None and (not 0<=utc<86400 or utc!=int(utc))):raise ValueError("Invalid altitude or UTC.")
            except (ValueError,OverflowError) as e:raise InvalidRecording(f"CSV row {len(rows)+1}: {e}") from e
            rows.append([lon,lat,None if math.isnan(z) else z,utc])
    if len(rows)!=nt:raise InvalidRecording("CSV must have exactly one row per source trace.")
    return rows

def metadata(profile):
    rate=float(profile.sample_axes[0].reference.split("rate=")[1])
    c=profile.coordinates
    utc=profile.trace_axes[0].values if profile.trace_axes else None
    rows=None if c is None else [[float(c.x[i]),float(c.y[i]),None if c.z is None or not np.isfinite(c.z[i]) else float(c.z[i]),None if utc is None else float(utc[i]%86400)] for i in range(profile.shape[1])]
    return {"sample_rate_hz":rate,"rows":rows}

def read_bubbles_dat(path, *, sample_rate_hz=None, csv_path=None, dat_metadata=None, token=None,progress=None,max_profile_bytes=1024**3,cache_directory=None):
    token=token or CancellationToken()
    source=ByteSource(path)
    if default_registry().detect(source,token=token).format!=Format.BUBBLES_DAT:raise InvalidRecording("Expected Bubbles DAT.")
    header=source.read(0,158,token=token); ns=int.from_bytes(header[4:8],"little")
    stride=158+4*ns; nt=source.size//stride
    if type(max_profile_bytes) is not int or max_profile_bytes<=0:raise ValueError("Invalid memory budget.")
    if (12*ns*nt if cache_directory is None else 0)+1024*nt+16*ns>max_profile_bytes:raise BudgetExceeded("Bubbles DAT exceeds memory budget.")
    if dat_metadata is not None:
        if not isinstance(dat_metadata,dict) or set(dat_metadata)!={"sample_rate_hz","rows"} or csv_path is not None or sample_rate_hz is not None:raise InvalidRecording("Invalid DAT metadata.")
        sample_rate_hz=dat_metadata["sample_rate_hz"]
    if isinstance(sample_rate_hz,bool) or not isinstance(sample_rate_hz,(float,int)) or not math.isfinite(sample_rate_hz) or sample_rate_hz<=0:raise InvalidRecording("DAT needs an explicit sampling frequency (Hz).")
    rate=float(sample_rate_hz)
    dt=1000/rate
    if not math.isfinite(dt) or dt<=0 or not math.isfinite((ns-1)*dt):raise InvalidRecording("Invalid sample interval.")
    if dat_metadata is None and csv_path is None:
        from .seismic_extended import sibling
        csv_path=sibling(path,".csv")
    rows=dat_metadata["rows"] if dat_metadata is not None else (read_csv(csv_path,nt,token) if csv_path else None)
    coords=None; axes=[]
    if rows is not None:
        if not isinstance(rows,list) or len(rows)!=nt or any(not isinstance(row,list) or len(row)!=4 for row in rows):raise InvalidRecording("DAT metadata row mismatch.")
        try:
            a=np.array(rows,dtype=np.float64)
            if not (np.isfinite(a[:,:2]).all() and np.all(np.abs(a[:,0])<=180) and np.all(np.abs(a[:,1])<=90)) or np.isinf(a).any():raise ValueError("Invalid coordinates.")
            z=a[:,2]; utc=a[:,3]
            coords=NativeCoordinates(a[:,0],a[:,1],x_unit="deg",y_unit="deg",crs="EPSG:4326",z=z if np.isfinite(z).any() else None,z_unit="m" if np.isfinite(z).any() else None)
            if np.isfinite(utc).any():
                if not (np.isfinite(utc).all() and np.all((utc>=0)&(utc<86400)&(utc==np.floor(utc)))):raise ValueError("Invalid UTC.")
                utc=utc+np.r_[0,np.cumsum(np.diff(utc)<-43200)]*86400
                if np.any(np.diff(utc)<0):raise ValueError("Non-monotonic UTC.")
                axes=[Axis("acquisition_time",utc,"s","UTC seconds of day, unwrapped; date unknown")]
        except (TypeError,ValueError) as e:raise InvalidRecording(str(e)) from e
    raw=decode_grid((ns,nt),np.float32,cache_directory); digest=hashlib.sha256()
    with source.path.open("rb") as f:
        source._verify(f)
        for i in range(nt):
            token.check()
            h=f.read(158); b=f.read(4*ns)
            if h!=header or len(b)!=4*ns:raise InvalidRecording(f"Invalid DAT record {i+1}.")
            v=np.frombuffer(b,dtype="<f4")
            if not np.isfinite(v).all():raise InvalidRecording(f"Nonfinite DAT samples at trace {i+1}.")
            raw[:,i]=v; digest.update(h);digest.update(b)
            if progress and i%64==0:progress("Decoding Bubbles DAT",i,nt)
        if f.read(1):raise SourceChanged("DAT size changed.")
        source._verify(f)
    if source.sha256(token=token)!=digest.hexdigest():raise SourceChanged("DAT changed during decoding.")
    raw,valid=grid_snapshots(raw,None,cache_directory,max_profile_bytes,token.check)
    p=Profile(source=SourceIdentity(digest.hexdigest(),"bubbles:dat"),modality="Seismics",amplitudes=raw,record_ids=np.arange(1,nt+1,dtype=np.int64),amplitude_unit="native float32",sample_axes=[Axis("two_way_time",np.arange(ns,dtype=float)*dt,"ms",f"record start; rate={rate!r}")],trace_axes=axes,coordinates=coords,valid_mask=valid)
    if progress:progress("Decoded Bubbles DAT",nt,nt)
    token.check()
    return p

def import_bubbles_dat(path,**kwargs):
    p=read_bubbles_dat(path,**kwargs)
    return TraditionalImport(Project([Entry.create(f"bubbles-{p.source.sha256}:dat",path,p)]),(),())
