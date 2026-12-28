"""SonarDZPRO Merge: chronological or user-directed spatial chain.
Original samples only. New SEG-Y/TXT recording plus verified interpretation archive.
"""
from dataclasses import dataclass
from pathlib import Path
import datetime as dt
import math, re, os, tempfile, struct, json, hashlib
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
    selected: tuple = ()
    gap_counts: tuple = ()
    output_crs: str | None = None
    z_reference: str | None = None
    reverse: tuple = ()
    @property
    def count(self):
        if self.selected:
            return sum(b - a for _, a, b in self.selected) + sum(self.gap_counts)
        return sum(e.profile.shape[1] for e in self.entries)

    @property
    def mixed_sample_lengths(self):
        return len({e.profile.shape[0] for e in self.entries}) > 1

    @property
    def longest_profile(self):
        return max((e.profile for e in self.entries), key=lambda p:p.shape[0])


def make_ordered_plan(entries, ranges, *, gap_spacing=None, references=None, reverse=None):
    """Use the entered order and half-open native trace intervals."""
    entries, ranges = tuple(entries), tuple(ranges)
    if not 2 <= len(entries) <= 500 or len({e.id for e in entries}) != len(entries):
        raise ValueError("Select 2–500 distinct seismic profiles.")
    if len(entries) != len(ranges):
        raise ValueError("Each profile requires a trace interval.")
    reverse = (False,) * len(entries) if reverse is None else tuple(reverse)
    if len(reverse) != len(entries) or any(type(value) is not bool for value in reverse):
        raise ValueError('Each profile requires a valid direction.')
    axis = entries[0].profile.sample_axes[0]
    if len(axis.values)<2 or not np.isfinite(axis.values).all():
        raise ValueError("Merge requires a finite uniformly sampled time axis.")
    dt=float(axis.values[1]-axis.values[0])
    if dt<=0 or not np.allclose(np.diff(axis.values),dt,rtol=1e-10,atol=1e-9):
        raise ValueError("Merge requires a finite uniformly sampled time axis.")
    coords, steps, parts, resolved_crs = [], [], [], []
    for k, (entry, (first, stop)) in enumerate(zip(entries, ranges)):
        profile = entry.profile
        if not 0 <= first < stop <= profile.shape[1]:
            raise ValueError("Choose a valid interval in each selected profile.")
        a = profile.sample_axes[0]
        if (profile.modality is not Modality.SEISMICS or a.kind != AxisKind.TWO_WAY_TIME
                or a.unit != "ms" or len(a.values)<2 or not np.isfinite(a.values).all()
                or not np.isclose(a.values[0],axis.values[0],rtol=1e-10,atol=1e-9)
                or not np.allclose(np.diff(a.values),dt,rtol=1e-10,atol=1e-9)):
            raise ValueError("Incompatible sampling interval or start time; no resampling is performed.")
        reference = (references or {}).get(entry.id)
        points = geographic(profile, slice(first, stop), reference)
        if reverse[k]: points = points[::-1].copy()
        resolved_crs.append(reference or profile.coordinates.crs)
        coords.append(points)
        step = distance(points[:-1], points[1:])
        moving = np.flatnonzero(step > 0)
        if len(moving):
            steps.extend(step[moving] / np.diff(np.r_[-1, moving]))
        parts.append((k, first, stop))
    if any(resolved_crs) and not all(resolved_crs):
        raise ValueError("Confirm the CRS of all selected profiles before combining them.")
    gaps = tuple(float(distance(a[-1], b[0])) for a, b in zip(coords, coords[1:]))
    spacing = float(gap_spacing) if gap_spacing is not None else float(np.median(steps)) if steps else None
    if any(g > 0 for g in gaps) and (spacing is None or not math.isfinite(spacing) or spacing <= 0):
        raise ValueError("Enter a positive gap trace spacing (m).")
    if spacing is not None and (not math.isfinite(spacing) or spacing <= 0):
        raise ValueError("Enter a positive gap trace spacing (m).")
    if spacing is not None and max(gaps) / spacing > 10_000_000:
        raise ValueError("The gap spacing would produce more than ten million traces.")
    counts = tuple(max(0, math.ceil(g / spacing - 1e-9) - 1) if g else 0 for g in gaps)
    note = "User order and trace intervals."
    if len({entry.profile.shape[0] for entry in entries})>1:
        note += " Different trace lengths: missing tail samples remain NoData; SEG-Y required."
    if spacing is not None:
        note += f" Gap spacing: {spacing:.3g} m."
    output_crs = "EPSG:4326" if all(resolved_crs) else None
    from echodzpro.distances import METRES
    vertical=set()
    for entry,(_,first,stop) in zip(entries,parts):
        c=entry.profile.coordinates
        if c.z is not None and np.isfinite(c.z[first:stop]).any():
            if c.z_unit not in METRES:
                raise ValueError('Cannot preserve elevation: the source vertical unit is unknown or unsupported.')
            vertical.add(c.vertical_reference)
    z_reference = next(iter(vertical)) if len(vertical) == 1 else None
    if vertical and z_reference is None:
        note += " Elevations are retained in metres, but the vertical datum is unknown or differs between sources."
    return Plan(entries, tuple(coords), (), (), gaps, (), (), False, note, tuple(parts), counts,
                output_crs, z_reference, reverse)

def geographic(profile, selection=slice(None), source_crs=None):
    c=profile.coordinates
    if c is None:raise ValueError("Merge requires complete GPS.")
    if source_crs or c.crs:
        x,y=Transformer.from_crs(source_crs or c.crs,4326,always_xy=True,allow_ballpark=False).transform(c.x[selection],c.y[selection],errcheck=True)
    elif profile.source.stream=="bubbles:txt" and c.x_unit==c.y_unit=="deg":
        x,y=c.x[selection],c.y[selection]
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

def utc_values(e,token=None,*,allow_partial=False):
    p=e.profile;token=token or CancellationToken()
    a=next((a for a in p.trace_axes if a.kind is AxisKind.ACQUISITION_TIME and a.unit=="s"),None)
    if a is None or not np.isfinite(a.values).any() or (not allow_partial and not np.isfinite(a.values).all()):return None
    if p.source.stream=="bubbles:txt" and a.reference and a.reference.startswith("first retained UTC fix; repeats preserved"):
        anchor=int(np.flatnonzero(np.isfinite(a.values))[0])
        source_record=int(p.record_ids[anchor])
        src=ByteSource(e.path)
        with src.path.open("rb") as f:
            f.readline(MAX_LINE+1);i=0
            for lo,hi,line in _lines(f,src,token):
                if not line.strip():continue
                i+=1
                if i==source_record:
                    h,_=_header(line.strip(),i,lo,hi)
                    return h.utc_seconds+a.values-a.values[anchor]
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
                if pos is not None and a<=pos<b:
                    local = b-1-pos if plan.reverse and plan.reverse[k] else pos-a
                    groups[key].append((profile.key_at(offset+local),v))
        offset += b - a
        if plan.gap_counts and k < len(plan.gap_counts):
            offset += plan.gap_counts[k]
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
            mapped=remap_marks(marks,entry.profile,profile,start,stop,destination=destination)
            if plan.reverse and plan.reverse[k]:
                from dataclasses import replace
                from echodzpro.ui.viewer import geometry
                axis=geometry(profile).x
                pivot=2*axis.origin+(2*destination+stop-start-1)*axis.step
                mapped=tuple(replace(mark,points=tuple((float(pivot-x),y) for x,y in mark.points)) for mark in mapped)
            result.extend(mapped)
        destination += stop - start
        if plan.gap_counts and k < len(plan.gap_counts):
            destination += plan.gap_counts[k]
    return [m.dump() for m in validate_marks(result)]


def write_ordered_merge(plan, path, *, annotations=None, confirm_units=False,
                        token=None, progress=None, budget=1024**3):
    """Merge through private disk-backed grids with bounded RAM scratch space."""
    path=Path(path).absolute()
    with tempfile.TemporaryDirectory(prefix='.echo-merge-cache-',dir=path.parent) as cache:
        return _write_ordered_merge_cached(plan,path,annotations=annotations,
            confirm_units=confirm_units,token=token,progress=progress,budget=budget,cache=cache)


def _write_ordered_merge_cached(plan, path, *, annotations, confirm_units,
                                 token, progress, budget, cache):
    """Write selected intervals and zero-valued, explicitly invalid gap traces."""
    from echodzpro.domain import Profile, SourceIdentity
    from echodzpro.domain.arrays import decode_grid, grid_snapshots
    from echodzpro.readers.seismic_extended import read_extended
    from echodzpro.segy_export import export_segy,seismic_export_revision
    import shutil

    token = token or CancellationToken()
    path = Path(path).absolute()
    side = archive_path(path)
    txt = path.suffix.lower() == ".txt"
    if txt and (any(plan.reverse) or plan.output_crs is not None or plan.z_reference is not None or any(plan.gap_counts)
                or plan.mixed_sample_lengths or any(e.profile.source.stream != "bubbles:txt" for e in plan.entries)
                or any(not e.profile.valid_mask[:,a:b].all() for (k,a,b) in plan.selected for e in (plan.entries[k],))):
        raise ValueError("Use SEG-Y to preserve gap masks and source trace identities.")
    if not txt and path.suffix.lower() not in (".sgy", ".segy"):
        raise ValueError("Choose TXT or SEG-Y.")
    if any(p.exists() or p.is_symlink() for p in (path, side)):
        raise FileExistsError("Choose a new filename.")
    profiles = [entry.profile for entry in plan.entries]
    if len({p.amplitude_unit for p in profiles}) > 1 and not confirm_units:
        raise ValueError("Confirm compatible source amplitude units.")
    count, ns = plan.count, plan.longest_profile.shape[0]
    # The SEG-Y writer retains a packed mask and a base64/JSON copy; bound
    # that metadata alongside per-trace scratch rather than scaling a working
    # array to the entire output grid.
    packed_mask=((ns+7)//8)*count if not txt else 0
    fixed=32*1024**2 + count*4096 + ns*128 + 4*packed_mask
    per_trace=max(1,ns*40)
    if type(budget) is not int or budget < fixed+per_trace:
        raise ValueError("Merged output metadata and scratch buffers exceed the remaining memory budget.")
    block_traces=max(1,min(64,(budget-fixed)//per_trace))
    # Working grids, immutable snapshots, verification grids and staged file.
    # Keep an additional margin for metadata and filesystem allocation.
    required = ns*count*32 + count*4096 + 64*1024**2
    if shutil.disk_usage(cache).free < required:
        raise ValueError(f"Merge requires approximately {required/1024**3:.2f} GiB of free temporary disk space on the destination drive.")

    def verify(entry):
        if ByteSource(entry.path).sha256(token=token) != entry.profile.source.sha256:
            raise ValueError("Source changed: " + entry.path.name)
        if entry.profile.source.stream.startswith("reflex:"):
            from echodzpro.readers.seismic_extended import reflex_info
            if not entry.profile.sample_axes[0].reference.endswith(reflex_info(entry.path)["header_sha"]):
                raise ValueError("ReflexW header changed.")

    amplitudes = decode_grid((ns,count),np.float32,cache); amplitudes[:]=0
    valid = decode_grid((ns,count),bool,cache); valid[:]=False
    xy = np.full((count, 2), np.nan)
    z = np.full(count, np.nan)
    utc = np.full(count, np.nan)
    provenance, gaps = [], []
    offset = 0
    for k, start, stop in plan.selected:
        entry, profile = plan.entries[k], profiles[k]
        verify(entry)
        end = offset + stop - start
        reverse=bool(plan.reverse and plan.reverse[k])
        for i in range(0, stop-start, block_traces):
            token.check()
            n = min(block_traces, stop-start-i)
            sl = slice(stop-i-n,stop-i) if reverse else slice(start+i,start+i+n)
            samples, mask = profile.amplitudes[:, sl], profile.valid_mask[:, sl]
            if reverse: samples,mask=samples[:,::-1],mask[:,::-1]
            data = np.where(mask, samples, 0.)
            converted = data.astype(np.float32)
            if not np.array_equal(data[mask], converted[mask]):
                raise ValueError("SEG-Y Float32 would lose native amplitudes.")
            j = offset + i
            amplitudes[:profile.shape[0], j:j+n] = converted
            valid[:profile.shape[0], j:j+n] = mask
        xy[offset:end] = plan.coords[k]
        coords = profile.coordinates
        if coords.z is not None:
            from echodzpro.distances import METRES
            scale = METRES.get(coords.z_unit)
            if scale is None and np.isfinite(coords.z[start:stop]).any():
                raise ValueError('Cannot preserve elevation: the source vertical unit is unknown or unsupported.')
            if scale is not None:z[offset:end] = (coords.z[start:stop][::-1] if reverse else coords.z[start:stop]) * scale
        times = utc_values(entry, token, allow_partial=True)
        if times is not None:
            utc[offset:end] = (times[start:stop][::-1] if reverse else times[start:stop]) % 86400.
        provenance.append({"source_sha256": profile.source.sha256, "stream": profile.source.stream,
                           "filename": entry.path.name, "records": (profile.record_ids[start:stop][::-1] if reverse else profile.record_ids[start:stop]).tolist(),
                           "direction": "reverse" if reverse else "forward",
                           "first_output_record": offset + 1, "samples_per_trace":profile.shape[0]})
        gap = plan.gap_counts[k] if k < len(plan.gap_counts) else 0
        if gap:
            gaps.append({"first_output_record": end + 1, "count": gap,
                         "endpoint_separation_m": plan.gaps_m[k]})
        offset = end + gap
        if progress:progress('Preparing original traces',offset,count)
    trace_axes = () if not np.isfinite(utc).any() else (Axis(
        AxisKind.ACQUISITION_TIME, utc, "s", "Source UTC seconds of day; selected order, unknown values retained"),)
    composite = hashlib.sha256(encode({"sources": provenance, "gaps": gaps,
                                       "crs": plan.output_crs, "vertical_reference": plan.z_reference})).hexdigest()
    frozen_amplitudes,frozen_valid=grid_snapshots(amplitudes,valid,cache,budget,token.check)
    product = Profile(source=SourceIdentity(composite, "segy:merge-composite"),
                      modality=Modality.SEISMICS, amplitudes=frozen_amplitudes,
                      valid_mask=frozen_valid, record_ids=np.arange(1, count+1),
                      sample_axes=plan.longest_profile.sample_axes, trace_axes=trace_axes,
                      amplitude_unit=profiles[0].amplitude_unit,
                      coordinates=NativeCoordinates(xy[:, 0], xy[:, 1], x_unit="deg", y_unit="deg",
                                                    crs=plan.output_crs,
                                                    z=z if np.isfinite(z).any() else None,
                                                    z_unit="m" if np.isfinite(z).any() else None,
                                                    vertical_reference=plan.z_reference if np.isfinite(z).any() else None))
    with tempfile.TemporaryDirectory(prefix=".echo-merge-", dir=path.parent) as tmp:
        stage = Path(tmp) / path.name
        if txt:
            from .cut_export import _write_txt
            from echodzpro.readers.bubbles_txt import read_bubbles_txt
            with stage.open("xb") as output:
                for k, start, stop in plan.selected:
                    part = Path(tmp) / f"interval-{k}.txt"
                    _write_txt(ByteSource(plan.entries[k].path), part, profiles[k].record_ids[start:stop], token)
                    with part.open("rb") as stream:
                        header = stream.readline(MAX_LINE+1)
                        if k == 0:
                            output.write(header.rstrip(b"\r\n") + b"\n")
                        while block := stream.read(1024**2):
                            token.check()
                            output.write(block)
                    part.unlink()
                    if progress:progress('Writing original traces',min(count,stop-start+sum(b-a for _,a,b in plan.selected[:k])),count)
            try:
                checked = read_bubbles_txt(stage, token=token, progress=progress, max_profile_bytes=budget, cache_directory=cache).profile
            except ValueError as exc:
                raise ValueError("The selected order cannot be read as Bubbles TXT. Use SEG-Y.") from exc
        else:
            revision=seismic_export_revision(product)
            export_segy(product, stage, token=token, merged=True,revision=revision,
                        progress=lambda done, total: progress("Writing merge", done, total) if progress else None)
            checked = read_extended(stage, token=token, progress=progress, max_profile_bytes=budget, cache_directory=cache)
        if ((not txt and not np.array_equal(checked.coordinates.x, xy[:, 0], equal_nan=True))
                or (not txt and not np.array_equal(checked.coordinates.y, xy[:, 1], equal_nan=True))
                or not np.array_equal(checked.record_ids, np.arange(1, count+1))):
            raise ValueError("Merge readback differs from the selected source traces.")
        for start in range(0,count,block_traces):
            token.check()
            stop=min(count,start+block_traces)
            expected=valid[:,start:stop]
            if (not np.array_equal(checked.valid_mask[:,start:stop],expected)
                    or not np.array_equal(checked.amplitudes[:,start:stop][expected],amplitudes[:,start:stop][expected])):
                raise ValueError("Merge readback differs from the selected source traces.")
        catalog = merged_catalog(plan, plan.selected, checked)
        payload = encode({"format": "EchoDZPRO Merge", "schema": 1, "sha256": checked.source.sha256,
                          "fingerprint": fingerprint(checked), "metadata": None,
                          "catalog": dump_catalog(catalog), "sources": provenance, "gaps": gaps,
                          "annotations": merged_annotations(plan, plan.selected, checked, annotations or {}),
                          "note": plan.note})
        if len(payload) > MAX_MANIFEST_BYTES:
            raise ValueError("Merge archive exceeds size limit.")
        side_stage = Path(tmp) / side.name
        with side_stage.open("wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        for entry in plan.entries:
            verify(entry)
        token.check()
        os.link(side_stage, side)
        try:
            os.link(stage, path)
        except BaseException:
            if not side.is_symlink() and side.exists() and side.samefile(side_stage):
                side.unlink()
            raise
    return path


def write_merge(plan,path,*,annotations=None,start=0,stop=None,confirm_spatial=False,confirm_units=False,token=None,progress=None,budget=1024**3):
    """Write staged new file and SHA-bound archive. Never replace existing files."""
    if plan.selected:
        if start != 0 or stop is not None:
            raise ValueError("Set trace intervals in the ordered merge plan.")
        return write_ordered_merge(plan, path, annotations=annotations, confirm_units=confirm_units,
                                   token=token, progress=progress, budget=budget)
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
