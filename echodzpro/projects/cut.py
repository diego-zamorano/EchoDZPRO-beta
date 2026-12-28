"""Non-destructive seismic interval selection and reproducible processing.
The original source remains authoritative; original TraceKeys are retained.
"""
from dataclasses import dataclass, replace
from types import MappingProxyType
import numpy as np
from echodzpro.domain import Modality, Profile
from echodzpro.domain.arrays import decode_grid, grid_snapshots
from echodzpro.picking import PickingCatalog
from echodzpro.processing import Stack, LayerHistory
from echodzpro.ui.viewer import geometry
from .model import Entry
from .history import History
from .storage import fingerprint
from echodzpro.annotations import Mark, validate_marks

MAX_STAGES=20
DEFAULT_BUDGET=1024**3

def cost(profile):
    return profile._amplitudes.resident_bytes+profile._valid.resident_bytes+512*profile.shape[1]

def source_metadata(profile):
    stream=profile.source.stream
    if stream=="bubbles:dat":
        from echodzpro.readers.bubbles_dat import metadata
        return metadata(profile)
    from echodzpro.readers.seismic_extended import STREAMS,metadata
    return metadata(profile) if stream in STREAMS else None

def subset(profile, records, stack=None, *, cache_directory=None, check=None, allow_noncontiguous=False):
    if profile.modality is not Modality.SEISMICS:raise ValueError("Cut is currently supported for seismic profiles.")
    if not isinstance(records,list) or not records or any(type(x) is not int for x in records):raise ValueError("Invalid cut record IDs.")
    pos=[profile._positions.get(x) for x in records]
    if any(x is None for x in pos) or (any(a>=b for a,b in zip(pos,pos[1:])) if allow_noncontiguous else pos!=list(range(pos[0],pos[0]+len(pos)))):
        raise ValueError("Cut requires a contiguous interval of existing original traces.")
    if cache_directory is not None:
        if pos!=list(range(pos[0],pos[0]+len(pos))):
            return _disk_sparse_subset(profile,pos,stack,cache_directory,check)
        return _disk_subset(profile,pos,stack,cache_directory,check)
    q=profile.take_traces(pos)
    if stack is None:return q
    stack.validate_profile(profile)
    if stack.spatial_grid:
        from echodzpro.spatial import grid
        data=grid(stack,profile,np.arange(profile.shape[0]),np.asarray(pos))
    elif stack.full_trace:
        from echodzpro.filters1d import sample_rate
        data=np.empty(q.shape,dtype=float)
        block=max(1,min(48,1000000//q.shape[0]))
        fs=sample_rate(q)
        distance=stack.distance(profile)
        if distance is not None:distance=distance[pos]
        for k in range(0,q.shape[1],block):
            data[:,k:k+block]=stack.evaluate(q.amplitudes[:,k:k+block],q.valid_mask[:,k:k+block],fs=fs,records=q.record_ids[k:k+block],distance=None if distance is None else distance[k:k+block],profile=q)
    else:data=stack.evaluate(q.amplitudes,q.valid_mask)
    return Profile(source=q.source,modality=q.modality,amplitudes=data,valid_mask=np.isfinite(data),
                   record_ids=q.record_ids,amplitude_unit=q.amplitude_unit,sample_axes=q.sample_axes,
                   trace_axes=q.trace_axes,coordinates=q.coordinates,ping_depth=q.ping_depth,
                   segy_delays_ms=q.segy_delays_ms,segy_native_samples=q.segy_native_samples)

def _disk_subset(profile, positions, stack, directory, check):
    selection=slice(positions[0],positions[-1]+1)
    samples=profile.amplitudes[:,selection]
    valid=profile.valid_mask[:,selection]
    if stack is not None:
        stack.validate_profile(profile)
        data=decode_grid(samples.shape,np.float64,directory)
        mask=decode_grid(samples.shape,bool,directory)
        width=max(1,min(48,1000000//samples.shape[0]))
        if stack.spatial_grid:
            from echodzpro.spatial import grid
            grid(stack,profile,np.arange(samples.shape[0]),np.asarray(positions),out=data,check=check)
        elif stack.full_trace:
            from echodzpro.filters1d import sample_rate
            fs=sample_rate(profile)
            distance=stack.distance(profile)
            if distance is not None:distance=distance[selection]
        for start in range(0,len(positions),width):
            if check:check()
            part=slice(start,start+width)
            if not stack.spatial_grid:
                kwargs={}
                if stack.full_trace:
                    kwargs=dict(fs=fs,records=profile.record_ids[selection][part],
                                distance=None if distance is None else distance[part],profile=profile)
                data[:,part]=stack.evaluate(samples[:,part],valid[:,part],**kwargs)
            mask[:,part]=np.isfinite(data[:,part])
        samples,valid=data,mask
    samples,valid=grid_snapshots(samples,valid,directory,8*1024**2,check)
    return Profile(source=profile.source,modality=profile.modality,amplitudes=samples,
                   valid_mask=valid,record_ids=profile.record_ids[selection],
                   amplitude_unit=profile.amplitude_unit,sample_axes=profile.sample_axes,
                   trace_axes=tuple(axis.take(positions) for axis in profile.trace_axes),
                   coordinates=None if profile.coordinates is None else profile.coordinates.take(positions),
                   ping_depth=None if profile.ping_depth is None else profile.ping_depth.take(positions),
                   trace_headers=None if profile.trace_headers is None else b''.join(
                       profile.trace_headers[i*154:(i+1)*154] for i in positions),
                   companion_sha256=profile.companion_sha256,
                   navigation_sha256=profile.navigation_sha256,
                   segy_delays_ms=None if profile.segy_delays_ms is None else tuple(profile.segy_delays_ms[i] for i in positions),
                   segy_native_samples=profile.segy_native_samples)


def _disk_sparse_subset(profile,positions,stack,directory,check):
    """Bounded, ordered gather; optional processing is computed before removal."""
    positions=np.asarray(positions,dtype=np.intp)
    ns=profile.shape[0];shape=(ns,len(positions))
    samples=decode_grid(shape,np.float64 if stack is not None else profile.amplitudes.dtype,directory)
    valid=decode_grid(shape,bool,directory)
    width=max(1,min(48,1000000//ns))
    if stack is not None:
        stack.validate_profile(profile)
        if stack.spatial_grid:
            from echodzpro.spatial import grid
            grid(stack,profile,np.arange(ns),positions,out=samples,check=check)
        if stack.full_trace:
            from echodzpro.filters1d import sample_rate
            fs=sample_rate(profile);distance=stack.distance(profile)
    for start in range(0,len(positions),width):
        if check:check()
        stop=min(start+width,len(positions));part=positions[start:stop]
        if stack is None:
            samples[:,start:stop]=profile.amplitudes[:,part]
            valid[:,start:stop]=profile.valid_mask[:,part]
        else:
            if not stack.spatial_grid:
                kwargs={}
                if stack.full_trace:
                    kwargs=dict(fs=fs,records=profile.record_ids[part],distance=None if distance is None else distance[part],profile=profile)
                samples[:,start:stop]=stack.evaluate(profile.amplitudes[:,part],profile.valid_mask[:,part],**kwargs)
            valid[:,start:stop]=np.isfinite(samples[:,start:stop])
    samples,valid=grid_snapshots(samples,valid,directory,8*1024**2,check)
    return Profile(source=profile.source,modality=profile.modality,amplitudes=samples,
                   valid_mask=valid,record_ids=profile.record_ids[positions],
                   amplitude_unit=profile.amplitude_unit,sample_axes=profile.sample_axes,
                   trace_axes=tuple(axis.take(positions) for axis in profile.trace_axes),
                   coordinates=None if profile.coordinates is None else profile.coordinates.take(positions),
                   ping_depth=None if profile.ping_depth is None else profile.ping_depth.take(positions),
                   segy_delays_ms=None if profile.segy_delays_ms is None else tuple(profile.segy_delays_ms[i] for i in positions),
                   segy_native_samples=profile.segy_native_samples)


def _removal_selection(selection,profile,kept):
    """Validate optional scientific provenance against the pre-removal view."""
    if not isinstance(selection,dict) or set(selection)!={'method','threshold','examples','automatic','basis'}:
        raise ValueError('Invalid trace-removal selection metadata.')
    if selection['method']!='Waveform Similarity' or type(selection['automatic']) is not bool or selection['basis'] not in ('visible_processing','original'):
        raise ValueError('Invalid trace-removal selection method or basis.')
    threshold=selection['threshold']
    if selection['automatic']:
        if type(threshold) not in (int,float) or not np.isfinite(threshold) or not 0<=threshold<=1:
            raise ValueError('Invalid waveform similarity threshold.')
        threshold=float(threshold)
    elif threshold is not None:
        raise ValueError('Manual trace selection requires no automatic threshold.')
    examples=selection['examples']
    if not isinstance(examples,list) or not examples or len(examples)>4096 or any(type(i) is not int for i in examples) or len(set(examples))!=len(examples):
        raise ValueError('Invalid waveform example trace IDs.')
    kept=set(kept)
    if any(i not in profile._positions or i in kept for i in examples):
        raise ValueError('Every waveform example must be a removed trace from this view.')
    return {'method':'Waveform Similarity','threshold':threshold,'examples':list(examples),'automatic':selection['automatic'],'basis':selection['basis']}


def replay(profile,recipe,reserve=None,*,cache_directory=None,check=None):
    if not isinstance(recipe,dict) or set(recipe)!={"original_fingerprint","stages"} or fingerprint(profile)!=recipe["original_fingerprint"]:
        raise ValueError("Cut original profile fingerprint mismatch.")
    stages=recipe["stages"]
    if not isinstance(stages,list) or not 1<=len(stages)<=MAX_STAGES:raise ValueError("Invalid cut stages.")
    for stage in stages:
        if not isinstance(stage,dict) or (set(stage)!={"records","baked"} and not (set(stage) in ({"records","baked","kind"},{"records","baked","kind","selection"}) and stage.get("kind")=="remove_traces")):raise ValueError("Invalid cut stage.")
        stack=None if stage["baked"] is None else Stack.load(stage["baked"])
        records=stage["records"]
        if not isinstance(records,list) or not records or len(records)>profile.shape[1] or any(type(record) is not int for record in records):raise ValueError("Invalid cut length.")
        if 'selection' in stage:_removal_selection(stage['selection'],profile,records)
        if reserve:reserve(cut_estimate(profile,len(records),stack is not None,cache_directory))
        profile=subset(profile,records,stack,cache_directory=cache_directory,check=check,allow_noncontiguous=stage.get("kind")=="remove_traces")
    return profile

def cut_catalog(catalog,profile):
    # Rebind to the smaller immutable profile without changing original keys.
    base=PickingCatalog(profile)
    horizons=[]
    for h in catalog.horizons:
        picks={k:v for k,v in h.picks.items() if profile.position_of(k) is not None}
        for k,v in picks.items():
            if not base._supports(profile.position_of(k),v.value,profile.valid_mask):
                raise ValueError("Filtered cut would invalidate an existing pick.")
        horizons.append(replace(h,picks=MappingProxyType(picks)))
    return base._copy(horizons=tuple(horizons),active_id=catalog.active_id,next_id=catalog.next_id,revision=catalog.revision)

def remap_marks(marks,old,new,start,stop,*,destination=0):
    """Clip brush segments at trace interval edges; rebase native display x.
    Coordinates are display coordinates, not fabricated geographic positions.
    """
    g,h=geometry(old),geometry(new)
    a,b=g.x,h.x
    lo,hi=start-.5,stop-.5
    def mapped(x,y):
        return (float(b.origin+((x-a.origin)/a.step-start+destination)*b.step),
                float(y if g.y==h.y else h.y.origin+(y-g.y.origin)*h.y.step/g.y.step))
    def clip(p,q):
        u,v=(p[0]-a.origin)/a.step,(q[0]-a.origin)/a.step
        if u==v:
            return (mapped(*p),mapped(*q)) if lo<=u<=hi else None
        t0,t1=sorted(((lo-u)/(v-u),(hi-u)/(v-u)))
        t0,t1=max(0.,t0),min(1.,t1)
        if t0>t1:return None
        return tuple(mapped(p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])) for t in (t0,t1))
    result=[]
    for mark in marks:
        if len(mark.points)==1:
            x,y=mark.points[0]
            if lo<=(x-a.origin)/a.step<hi:result.append(replace(mark,points=(mapped(x,y),)))
            continue
        current=[]
        for p,q in zip(mark.points,mark.points[1:]):
            s=clip(p,q)
            if s is None or (current and current[-1]!=s[0]):
                if current:result.append(replace(mark,points=tuple(current)));current=[]
            if s is not None:
                if not current:current.append(s[0])
                if current[-1]!=s[1]:current.append(s[1])
        if current:result.append(replace(mark,points=tuple(current)))
    return validate_marks(result)

@dataclass(frozen=True)
class CutState:
    entry: Entry
    history: History
    processing: LayerHistory
    marks: tuple
    recipe: dict|None
    metadata: dict|None

def state(project,id):
    return CutState(project._entries[id],project.history(id),project.processing_history(id),project.marks(id),project._cuts.get(id),project._cut_metadata.get(id))

def install(project,s,expected):
    id=s.entry.id
    if project._entries.get(id) is not expected.entry or project.history(id) is not expected.history or project.processing_history(id) is not expected.processing:
        raise RuntimeError("Cut history no longer matches the active source.")
    project._entries[id]=s.entry
    project._histories[id]=s.history
    project._processing[id]=s.processing
    project.set_marks(id,False,s.marks)
    for mapping,value in ((project._cuts,s.recipe),(project._cut_metadata,s.metadata)):
        if value is None:mapping.pop(id,None)
        else:mapping[id]=value
    project.select(id)

def cut_estimate(profile,count,filtered,cache_directory):
    width=count if cache_directory is None else min(count,max(1,min(48,1000000//profile.shape[0])))
    return profile.shape[0]*(32 if filtered else 3*(profile.amplitudes.dtype.itemsize+1))*width+512*count


def apply_cut(project,id,start,stop,*,filtered=False,budget=DEFAULT_BUDGET,cache_directory=None):
    """Commit after validating all state, keeping before/after for Undo/Redo.
    start inclusive, stop exclusive, zero-based original display positions.
    Conservative session allocation accounting reserves prior cut snapshots.
    """
    from echodzpro.readers.rsd_project import retained
    before=state(project,id);p=before.entry.profile
    if p.modality is not Modality.SEISMICS or type(start) is not int or type(stop) is not int or not 0<=start<stop<=p.shape[1] or (start==0 and stop==p.shape[1]):
        raise ValueError("Select a proper nonempty seismic interval.")
    stages=[] if before.recipe is None else before.recipe["stages"]
    if len(stages)>=MAX_STAGES:raise ValueError("Cut stage limit reached.")
    estimate=cut_estimate(p,stop-start,filtered,cache_directory)
    if retained(project)+estimate>budget:raise ValueError("Cut exceeds the shared memory budget; select a smaller interval.")
    records=list(map(int,p.record_ids[start:stop]))
    stack=before.processing.current if filtered else None
    q=subset(p,records,stack,cache_directory=cache_directory)
    cat=cut_catalog(before.history.current,q)
    layers=Stack() if filtered else before.processing.current
    entry=Entry(id,before.entry.path,q,cat,layers)
    recipe={"original_fingerprint":fingerprint(p) if before.recipe is None else before.recipe["original_fingerprint"],
            "stages":stages+[{"records":records,"baked":None if stack is None else stack.dump()}]}
    metadata=source_metadata(p) if before.recipe is None else before.metadata
    marks=remap_marks(before.marks,p,q,start,stop)
    after=CutState(entry,History(cat,max_commands=project._max_commands,
                   max_bytes=project._history_budget(entry),pool=project._history_pool),LayerHistory(layers),marks,recipe,metadata)
    install(project,after,before)
    # Charge both profiles conservatively until this session ends. Old
    # journal callbacks may still hold them even after undo.
    project._cut_reserved_bytes+=cost(p)+cost(q)
    return before,after


@dataclass(frozen=True)
class PreparedRemoval:
    before: CutState
    after: CutState
    estimated_bytes: int
    budget: int
    catalog: object
    stack: Stack


def prepare_remove_traces(project,id,records,*,filtered=False,budget=DEFAULT_BUDGET,cache_directory=None,check=None,selection=None):
    """Prepare a reversible snapshot without mutating project state.

    The caller may run this in a worker with `check` for cancellation. When
    filtered, visible processing is baked into the new reversible snapshot.
    """
    from echodzpro.readers.rsd_project import retained
    if check:check()
    before=state(project,id);p=before.entry.profile
    catalog=before.history.current;current_stack=before.processing.current
    if p.modality is not Modality.SEISMICS:raise ValueError("Trace removal requires a seismic profile.")
    if not isinstance(records,(tuple,list)) or not records or any(type(x) is not int for x in records) or len(records)!=len(set(records)):
        raise ValueError("Select distinct original trace IDs.")
    if type(filtered) is not bool:raise ValueError("Invalid filtered state.")
    removed=set(records)
    if any(record not in p._positions for record in removed):raise ValueError("Selected trace no longer belongs to this profile.")
    positions=[i for i,record in enumerate(p.record_ids) if int(record) not in removed]
    if not positions:raise ValueError("Cannot remove every trace.")
    stages=[] if before.recipe is None else before.recipe["stages"]
    if len(stages)>=MAX_STAGES:raise ValueError("Cut stage limit reached.")
    estimate=cut_estimate(p,len(positions),filtered,cache_directory)
    if retained(project)+estimate>budget:raise ValueError("Trace removal exceeds the shared memory budget.")
    keep=[int(p.record_ids[i]) for i in positions]
    selection=None if selection is None else _removal_selection(selection,p,keep)
    stack=current_stack if filtered else None
    q=subset(p,keep,stack,cache_directory=cache_directory,check=check,allow_noncontiguous=True)
    cat=cut_catalog(catalog,q)
    layers=Stack() if filtered else current_stack
    layers.validate_profile(q)
    entry=Entry(id,before.entry.path,q,cat,layers)
    stage={"records":keep,"baked":None if stack is None else stack.dump(),"kind":"remove_traces"}
    if selection is not None:stage['selection']=selection
    recipe={"original_fingerprint":fingerprint(p) if before.recipe is None else before.recipe["original_fingerprint"],"stages":stages+[stage]}
    metadata=source_metadata(p) if before.recipe is None else before.metadata
    # Remap each uninterrupted run separately so no stroke is invented across
    # removed traces; a point on a removed trace disappears from the result.
    marks=[];begin=0
    if before.marks:
        run_count=1+sum(b!=a+1 for a,b in zip(positions,positions[1:]))
        if run_count*sum(len(m.points) for m in before.marks)>2000000:
            raise ValueError("Trace removal exceeds the annotation remapping budget.")
        for i in range(1,len(positions)+1):
            if i==len(positions) or positions[i]!=positions[i-1]+1:
                if check:check()
                marks.extend(remap_marks(before.marks,p,q,positions[begin],positions[i-1]+1,destination=begin))
                begin=i
    marks=validate_marks(marks)
    after=CutState(entry,History(cat,max_commands=project._max_commands,
                   max_bytes=project._history_budget(entry),pool=project._history_pool),LayerHistory(layers),marks,recipe,metadata)
    if check:check()
    return PreparedRemoval(before,after,estimate,budget,catalog,current_stack)


def commit_remove_traces(project,prepared):
    """Atomically publish a prepared snapshot if the source remains current."""
    from echodzpro.readers.rsd_project import retained
    if not isinstance(prepared,PreparedRemoval):raise TypeError("Expected a prepared trace removal.")
    if retained(project)+prepared.estimated_bytes>prepared.budget:
        raise ValueError("Trace removal exceeds the shared memory budget.")
    before,after=prepared.before,prepared.after
    if project.active_id!=before.entry.id or before.history.current is not prepared.catalog or before.processing.current is not prepared.stack or project.marks(before.entry.id)!=before.marks:
        raise RuntimeError("Profile history, processing or annotations changed during trace removal.")
    install(project,after,before)
    project._cut_reserved_bytes+=cost(before.entry.profile)+cost(after.entry.profile)
    return before,after


def apply_remove_traces(project,id,records,*,filtered=False,budget=DEFAULT_BUDGET,cache_directory=None,check=None,selection=None):
    """Synchronous wrapper; GUI callers should use prepare then commit."""
    prepared=prepare_remove_traces(project,id,records,filtered=filtered,budget=budget,cache_directory=cache_directory,check=check,selection=selection)
    return commit_remove_traces(project,prepared)
