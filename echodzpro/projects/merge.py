"""SonarDZPRO Merge: chronological or unique directed spatial chain, no reversal.
Original samples only. New SEG-Y/TXT recording plus verified interpretation archive.
"""
from dataclasses import dataclass
from pathlib import Path
import datetime as dt
import math, re, os, tempfile, struct, json
import numpy as np
from pyproj import Transformer
from echodzpro.domain import Modality, NativeCoordinates, Axis, AxisKind
from echodzpro.readers.io import ByteSource, CancellationToken
from echodzpro.projects.storage import dump_catalog, load_catalog, fingerprint, encode, unique, MAX_MANIFEST_BYTES
from echodzpro.picking import PickingCatalog
from echodzpro.readers.bubbles_txt import _lines, _header, HEADER, MAX_LINE

@dataclass(frozen=True)
class Plan:
    entries: tuple
    coords: tuple
    utc: tuple
    starts: tuple
    gaps_m: tuple
    gaps_s: tuple
    turns: tuple
    spatial_only: bool
    note: str
    @property
    def count(self):return sum(e.profile.shape[1] for e in self.entries)

def geographic(profile):
    c=profile.coordinates
    if c is None:raise ValueError("Merge requires complete GPS.")
    if c.crs:
        x,y=Transformer.from_crs(c.crs,4326,always_xy=True,allow_ballpark=False).transform(c.x,c.y,errcheck=True)
    elif profile.source.stream=="bubbles:txt" and c.x_unit==c.y_unit=="deg":
        x,y=c.x,c.y
    else:raise ValueError("Merge requires a known horizontal CRS.")
    xy=np.column_stack([x,y])
    if not np.isfinite(xy).all() or np.any(abs(xy[:,0])>180) or np.any(abs(xy[:,1])>=85) or np.any(np.all(xy==0,axis=1)) or np.any(abs(np.diff(xy[:,0]))>180):
        raise ValueError("Invalid, incomplete or antimeridian GPS.")
    return xy

def distance(a,b):
    a,b=np.asarray(a),np.asarray(b)
    p,q=np.deg2rad(a[...,1]),np.deg2rad(b[...,1])
    dl=np.deg2rad((b[...,0]-a[...,0]+180)%360-180)
    h=np.sin((q-p)/2)**2+np.cos(p)*np.cos(q)*np.sin(dl/2)**2
    return 2*6371008.8*np.arcsin(np.sqrt(np.clip(h,0,1)))

def vector(a,b):
    return np.array([((b[0]-a[0]+180)%360-180)*np.cos(np.deg2rad((a[1]+b[1])/2)),b[1]-a[1]])
def heading(x,start):
    ds=distance(x[0] if start else x[-1],x)
    i=np.flatnonzero(ds>=8)
    j=(i[0] if start else i[-1]) if len(i) else np.argmax(ds)
    v=vector(x[0],x[j]) if start else vector(x[j],x[-1])
    return v/np.linalg.norm(v) if np.max(ds)>=1 and np.linalg.norm(v)>0 else None
def angle(a,b):
    return float(np.degrees(np.arccos(np.clip(np.dot(a,b),-1,1))))
def join(a,b,ma,md,minimum):
    d=float(distance(a[-1],b[0]));va,vb=heading(a,False),heading(b,True)
    turn=None if va is None or vb is None else angle(va,vb)
    if d>md or (turn is not None and turn>ma):return None
    if d>minimum:
        v=vector(a[-1],b[0]);v/=np.linalg.norm(v)
        if any(angle(v,h)>ma for h in (va,vb) if h is not None):return None
    return d,turn

def utc_values(e,token=None):
    p=e.profile;token=token or CancellationToken()
    a=next((a for a in p.trace_axes if a.kind is AxisKind.ACQUISITION_TIME and a.unit=="s"),None)
    if a is None or not np.isfinite(a.values).all():return None
    if p.source.stream=="bubbles:txt" and a.reference=="first retained UTC fix; repeats preserved":
        src=ByteSource(e.path)
        with src.path.open("rb") as f:
            f.readline(MAX_LINE+1);i=0
            for lo,hi,line in _lines(f,src,token):
                if not line.strip():continue
                i+=1
                if i==p.record_ids[0]:
                    h,_=_header(line.strip(),i,lo,hi)
                    return h.utc_seconds+a.values-a.values[0]
        raise ValueError("Original TXT trace not found.")
    if a.reference and "utc" in a.reference.lower() and "first retained" not in a.reference.lower() and "unknown values" not in a.reference.lower():
        return np.asarray(a.values,float)
    return None

def source_date(e):
    if e.profile.source.stream!="bubbles:txt":return None
    m=re.search(r'(?<!\d)(\d{4})[-_](\d{2})[-_](\d{2})(?!\d)',e.path.stem)
    if m:
        try:return dt.date(*map(int,m.groups())).toordinal()
        except ValueError:pass
    return None

def make_plan(entries,*,max_distance=30.,max_seconds=30.,max_angle=60.,token=None):
    token=token or CancellationToken(); entries=tuple(entries)
    if not 2<=len(entries)<=500 or len({e.id for e in entries})!=len(entries):raise ValueError("Select 2–500 distinct seismic profiles.")
    if not all(math.isfinite(v) for v in (max_distance,max_seconds,max_angle)) or not (max_distance>0 and 0<=max_seconds<=3600 and 0<max_angle<=180):raise ValueError("Invalid join limits.")
    xy=[];utc=[];dates=[]
    axis=entries[0].profile.sample_axes[0]
    for e in entries:
        token.check();p=e.profile
        if p.modality is not Modality.SEISMICS or p.shape[0]<2:raise ValueError("Merge requires seismic profiles.")
        a=p.sample_axes[0]
        if a.kind!=AxisKind.TWO_WAY_TIME or a.unit!="ms" or a.values.shape!=axis.values.shape or not np.allclose(a.values,axis.values,rtol=1e-10,atol=1e-9):raise ValueError("Incompatible sampling interval, delay or samples per trace.")
        xy.append(geographic(p));u=utc_values(e,token)
        if u is not None and (np.any(np.diff(u)<0) or u[0]<0):raise ValueError("Invalid UTC order.")
        utc.append(u);dates.append(source_date(e))
    n=len(entries);spatial=any(u is None for u in utc)
    if not spatial:
        start=np.array([u[0]%86400 for u in utc]);duration=np.array([u[-1]-u[0] for u in utc])
        if all(d is not None for d in dates):
            t=(np.array(dates)-min(dates))*86400+start
            note="Dates from original TXT filenames; UTC from traces."
        else:
            s=np.sort(start);cut=np.argmax(np.diff(np.r_[s,s[0]+86400]));t=(start-s[(cut+1)%n])%86400
            if max(t+duration)>43200:raise ValueError("Ambiguous UTC dates (>12 hours).")
            known=[i for i,d in enumerate(dates) if d is not None]
            if len(known)>1:
                k=known[0]
                if any(abs((dates[i]-dates[k])*86400+start[i]-start[k]-(t[i]-t[k]))>.1 for i in known):raise ValueError("Filename dates contradict UTC order.")
            note="Incomplete dates: assumes one continuous acquisition (<=12 h)."
        order=list(np.argsort(t));gaps=[float(t[b]-t[a]-duration[a]) for a,b in zip(order,order[1:])]
        if any(t[b]<=t[a] for a,b in zip(order,order[1:])) or any(g<0 or g>max_seconds for g in gaps):raise ValueError("Ambiguous, overlapping or excessive UTC gap.")
        joins=[join(xy[a],xy[b],max_angle,max_distance,5) for a,b in zip(order,order[1:])]
        if any(j is None for j in joins):raise ValueError("Join rejected: distance or heading limit exceeded.")
        # UTC time relative to first actual clock, preserving midnight.
        starts=[float(t[i]-t[order[0]]+start[order[0]]) for i in order]
    else:
        if any(heading(x,True) is None or heading(x,False) is None for x in xy):raise ValueError("Indeterminate heading in spatial Merge.")
        edges={};indeg=[0]*n
        for i in range(n):
            token.check()
            for j in range(n):
                if i==j:continue
                v=join(xy[i],xy[j],max_angle,max_distance,1)
                if v is not None:
                    if i in edges or indeg[j]:raise ValueError("Ambiguous spatial joins. Reduce limits or selection.")
                    edges[i]=(j,v);indeg[j]+=1
        first=[i for i in range(n) if not indeg[i]]
        if len(first)!=1:raise ValueError("No unique directed spatial chain.")
        order=first;joins=[]
        while order[-1] in edges:
            j,v=edges[order[-1]]
            if j in order:raise ValueError("Circular spatial chain.")
            order.append(j);joins.append(v)
        if len(order)!=n:raise ValueError("Disconnected spatial chain.")
        starts=[None]*n;gaps=[None]*(n-1);note="UTC unavailable: confirm one acquisition; unique spatial chain only."
    return Plan(tuple(entries[i] for i in order),tuple(xy[i] for i in order),tuple(utc[i] for i in order),tuple(starts),tuple(j[0] for j in joins),tuple(gaps),tuple(j[1] for j in joins),spatial,note)

def intervals(plan,start=0,stop=None):
    stop=plan.count if stop is None else stop
    if type(start) is not int or type(stop) is not int or not 0<=start<stop<=plan.count:raise ValueError("Invalid merge interval.")
    offset=0;out=[]
    for k,e in enumerate(plan.entries):
        n=e.profile.shape[1];a=max(0,start-offset);b=min(n,stop-offset)
        if a<b:out.append((k,a,b))
        offset+=n
    return out

def archive_path(path):return Path(str(path)+".merge.json")
def read_archive(path,digest):
    f=archive_path(path)
    if not f.exists():return None
    with f.open("rb") as h:data=h.read(MAX_MANIFEST_BYTES+1)
    if len(data)>MAX_MANIFEST_BYTES:raise ValueError("Merge archive too large.")
    obj=json.loads(data,object_pairs_hook=unique,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("Nonfinite archive value.")))
    if obj.get("format")!="EchoDZPRO Merge" or obj.get("schema")!=1 or obj.get("sha256")!=digest:raise ValueError("Merge archive does not match recording.")
    return obj

def merged_catalog(plan,parts,profile):
    # Same-name horizons with identical properties can continue across files.
    # Conflicting properties remain distinct, not silently conflated.
    c=PickingCatalog(profile);groups={};offset=0
    for k,a,b in parts:
        e=plan.entries[k]
        seen={}
        for h in e.catalog.horizons:
            prop=(h.name,h.color,h.visible,h.locked)
            seen[prop]=seen.get(prop,0)+1
            key=(*prop,seen[prop])
            if key not in groups:groups[key]=[]
            for pk,v in h.picks.items():
                pos=e.profile.position_of(pk)
                if pos is not None and a<=pos<b:groups[key].append((profile.key_at(offset+pos-a),v))
        offset+=b-a
    for i,(key,updates) in enumerate(groups.items()):
        if i:c=c.add()
        name,color,visible,locked,_=key;id=c.active_id
        c=c.properties(id,name=name,color=color,visible=visible)
        if updates:c=c.edit(id,updates)
        c=c.properties(id,locked=locked)
    return c

def restore_annotations(project,entry,archive):
    from echodzpro.annotations import Mark
    if archive is not None:
        items=archive.get("annotations",[])
        if not isinstance(items,list):raise ValueError("Invalid merged annotations.")
        project.set_marks(entry.id,False,tuple(Mark.load(item) for item in items))
    return project


def merged_annotations(plan,parts,profile,annotations):
    from .cut import remap_marks
    from echodzpro.annotations import validate_marks
    result=[]
    destination=0
    for k,start,stop in parts:
        entry=plan.entries[k]
        marks=annotations.get(entry.id,())
        if marks:
            result.extend(remap_marks(marks,entry.profile,profile,start,stop,destination=destination))
        destination+=stop-start
    return [m.dump() for m in validate_marks(result)]


def write_merge(plan,path,*,annotations=None,start=0,stop=None,confirm_spatial=False,confirm_units=False,token=None,progress=None,budget=1024**3):
    """Write staged new file and SHA-bound archive. Never replace existing files."""
    token=token or CancellationToken();path=Path(path).absolute();side=archive_path(path)
    parts=intervals(plan,start,stop);count=sum(b-a for _,a,b in parts)
    if plan.spatial_only and not confirm_spatial:raise ValueError("Confirm spatial-only acquisition continuity.")
    units={plan.entries[k].profile.amplitude_unit for k,_,_ in parts}
    if len(units)>1 and not confirm_units:raise ValueError("Confirm compatible source amplitude units.")
    txt=path.suffix.lower()==".txt"
    if not txt and path.suffix.lower() not in (".sgy",".segy"):raise ValueError("Choose TXT or SEG-Y.")
    if txt and any(plan.entries[k].profile.source.stream!="bubbles:txt" for k,_,_ in parts):raise ValueError("Mixed or binary sources require SEG-Y.")
    if path.exists() or side.exists():raise FileExistsError("Choose a new filename.")
    from echodzpro.readers.seismic_extended import read_extended,metadata
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.readers.rsd_project import DEFAULT_BUDGET
    sources={}
    for k,a,b in parts:
        e=plan.entries[k];s=ByteSource(e.path)
        if s.sha256(token=token)!=e.profile.source.sha256:raise ValueError("Source changed: "+e.path.name)
        if e.profile.source.stream.startswith("reflex:"):
            from echodzpro.readers.seismic_extended import reflex_info
            if not e.profile.sample_axes[0].reference.endswith(reflex_info(e.path)["header_sha"]):raise ValueError("ReflexW header changed.")
        sources[k]=s
    p=plan.entries[0].profile;ns=p.shape[0];axis=p.sample_axes[0].values;delta=float(axis[1]-axis[0]);delay=float(axis[0])
    if not txt and (not 1<=round(delta*1000)<=65535 or abs(delta*1000-round(delta*1000))>1e-8 or ns>65535 or delay!=round(delay) or not -32768<=delay<=32767):raise ValueError("Sampling geometry cannot be represented exactly in SEG-Y rev1.")
    if delta<=0 or not np.allclose(axis,delay+np.arange(ns)*delta,rtol=1e-10,atol=1e-9):raise ValueError("Merge requires a uniform increasing TWT axis.")
    coords=np.concatenate([plan.coords[k][a:b] for k,a,b in parts]);z=[];times=[];provenance=[]
    for k,a,b in parts:
        e=plan.entries[k];c=e.profile.coordinates
        z.extend([None if c.z is None or c.z_unit!="m" or not np.isfinite(c.z[i]) else float(c.z[i]) for i in range(a,b)])
        u=plan.utc[k];s=plan.starts[k]
        times.extend([None if u is None else float(u[i] if s is None else s+u[i]-u[0]) for i in range(a,b)])
        provenance.append({"source_sha256":e.profile.source.sha256,"stream":e.profile.source.stream,"filename":e.path.name,"records":list(map(int,e.profile.record_ids[a:b]))})
    if count*(ns*24+2048)>budget:raise ValueError("Merged output verification exceeds memory budget.")
    # No whole-profile concatenation while writing. Read back in bounded budget.
    stage=None;side_stage=None;published=False
    try:
        fd,name=tempfile.mkstemp(dir=path.parent,suffix=path.suffix);os.close(fd);stage=Path(name)
        with stage.open("wb") as f:
            if txt:
                with sources[parts[0][0]].path.open("rb") as h:
                    header=h.readline(MAX_LINE+1).strip()
                m=HEADER.fullmatch(header)
                if not m or not math.isclose(1000/float(m[1]),delta,rel_tol=1e-10):raise ValueError("Source sample rate changed.")
                f.write(header+b"\n")
            else:
                f.write(b"C01 ECHODZPRO MERGE - ORIGINAL IMPORTED AMPLITUDES".ljust(3200,b" "))
                bh=bytearray(400)
                for off,val in ((16,round(delta*1000)),(20,ns),(24,5),(54,1),(300,256),(302,1)):struct.pack_into(">H",bh,off,val)
                f.write(bh)
            j=0
            for k,a,b in parts:
                e=plan.entries[k];p=e.profile;src=sources[k]
                if txt:
                    wanted={int(p.record_ids[i]):i for i in range(a,b)}
                    with src.path.open("rb") as h:
                        src._verify(h);h.readline(MAX_LINE+1);rec=0
                        for lo,hi,line in _lines(h,src,token):
                            if not line.strip():continue
                            rec+=1
                            if rec not in wanted:continue
                            i=wanted.pop(rec);_,payload=_header(line.strip(),rec,lo,hi)
                            raw=np.frombuffer(bytes.fromhex(payload.decode("ascii")),dtype=">i4")
                            if len(raw)!=ns or np.any(raw&255) or not np.array_equal(raw.astype(np.float32)/65536,p.amplitudes[:,i]) or not p.valid_mask[:,i].all():raise ValueError("TXT trace does not match imported original.")
                            f.write(line.rstrip(b"\r\n")+b"\n");j+=1
                            if progress and j%64==0:progress("Writing original traces",j,count)
                            if not wanted:break
                        src._verify(h)
                    if wanted:raise ValueError("Missing TXT records.")
                else:
                    for i in range(a,b):
                        token.check();v=p.amplitudes[:,i];v32=v.astype(">f4")
                        if not p.valid_mask[:,i].all() or not np.isfinite(v32).all() or not np.array_equal(v32.astype(v.dtype),v):raise ValueError("SEG-Y Float32 would lose native amplitudes or validity.")
                        h=bytearray(240);struct.pack_into(">ii",h,0,j+1,j+1)
                        struct.pack_into(">h",h,70,-1000);struct.pack_into(">ii",h,72,*[round(v*3600000) for v in coords[j]])
                        struct.pack_into(">h",h,88,2);struct.pack_into(">h",h,108,int(delay));struct.pack_into(">HH",h,114,ns,round(delta*1000))
                        if z[j] is not None and abs(z[j]*1000)<2**31:
                            struct.pack_into(">h",h,68,-1000);struct.pack_into(">i",h,44,round(z[j]*1000))
                        if times[j] is not None:
                            t=int(times[j]%86400);struct.pack_into(">HHH",h,160,t//3600,t//60%60,t%60);struct.pack_into(">H",h,166,4)
                        f.write(h);f.write(v32.tobytes());j+=1
                        if progress and j%64==0:progress("Writing original traces",j,count)
            if j!=count:raise ValueError("Output trace count mismatch.")
            f.flush();os.fsync(f.fileno())
        token.check()
        if txt:
            result=read_bubbles_txt(stage,token=token,max_profile_bytes=budget);q=result.profile;meta=None
        else:
            q=read_extended(stage,token=token,max_profile_bytes=budget)
            meta=metadata(q)
            meta["coordinates"]={"x":coords[:,0].tolist(),"y":coords[:,1].tolist(),"x_unit":"deg","y_unit":"deg","crs":None if any(plan.entries[k].profile.coordinates.crs is None for k,_,_ in parts) else "EPSG:4326","z":z if any(v is not None for v in z) else None,"z_unit":"m" if any(v is not None for v in z) else None,"vertical_reference":None}
            meta["axes"]=[] if all(t is None for t in times) else [{"kind":"acquisition_time","values":times,"unit":"s","reference":"Source UTC seconds; unknown values retained" if plan.spatial_only else "UTC seconds of day, unwrapped"}]
            from echodzpro.readers.seismic_extended import _restore
            from echodzpro.domain import Profile
            c,axes=_restore(meta)
            q=Profile(source=q.source,modality=q.modality,amplitudes=q.amplitudes,record_ids=q.record_ids,amplitude_unit=q.amplitude_unit,sample_axes=q.sample_axes,coordinates=c,trace_axes=axes)
        off=0
        for k,a,b in parts:
            e=plan.entries[k]
            for j in range(a,b):
                token.check()
                if not np.array_equal(q.amplitudes[:,off],e.profile.amplitudes[:,j]):raise ValueError("Verification of merged amplitudes failed.")
                off+=1
            if sources[k].sha256(token=token)!=e.profile.source.sha256:raise ValueError("Source changed while merging.")
        catalog=merged_catalog(plan,parts,q)
        payload=encode({"format":"EchoDZPRO Merge","schema":1,"sha256":q.source.sha256,"fingerprint":fingerprint(q),"metadata":meta,"catalog":dump_catalog(catalog),"annotations":merged_annotations(plan,parts,q,annotations or {}),"sources":provenance,"note":plan.note})
        if len(payload)>MAX_MANIFEST_BYTES:raise ValueError("Merge archive exceeds size limit.")
        fd,name=tempfile.mkstemp(dir=path.parent,suffix=".tmp");side_stage=Path(name)
        with os.fdopen(fd,"wb") as f:f.write(payload);f.flush();os.fsync(f.fileno())
        token.check()
        # Hard links publish without replacing any existing destination.
        os.link(side_stage,side);published=True
        try:os.link(stage,path)
        except BaseException:
            side.unlink();published=False;raise
        return path
    finally:
        if stage is not None:stage.unlink(missing_ok=True)
        if side_stage is not None:side_stage.unlink(missing_ok=True)
