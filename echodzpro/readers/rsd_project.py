"""Atomic multi-recording import and verified project reopen."""
from dataclasses import replace
from pathlib import Path
from .traditional import import_rsd, TraditionalImport
from .io import CancellationToken, BudgetExceeded
from echodzpro.projects import Project, load_project

DEFAULT_BUDGET = 1024**3

def retained(project):
    # Same conservative retained model as the single-file importer.
    return getattr(project,"_cut_reserved_bytes",0)+sum(e.profile._amplitudes.resident_bytes + e.profile._valid.resident_bytes
               + 512*e.profile.shape[1] for e in project.entries)

def import_many(paths, *, token=None, progress=None, max_profile_bytes=DEFAULT_BUDGET, existing=None, mixed=False, dat_options=None, cache_directory=None):
    token=token or CancellationToken()
    from .seismic_extended import canonical
    annotations=[]
    requested=tuple(Path(p).resolve() for p in paths)
    if len(set(requested))!=len(requested):raise ValueError("Select distinct recording paths.")
    paths=tuple(dict.fromkeys(canonical(p) for p in requested)) if mixed else requested
    if not paths or len(set(paths))!=len(paths):
        raise ValueError("Select one or more distinct RSD paths.")
    if type(max_profile_bytes) is not int or max_profile_bytes<=0:
        raise ValueError("Invalid project memory budget.")
    existing_entries=() if existing is None else existing.entries
    if set(paths) & {e.path for e in existing_entries}:
        raise ValueError("A selected recording is already loaded.")
    entries=[]; frequencies=[]; unavailable=[]
    digests={e.profile.source.sha256 for e in existing_entries}
    used=0 if existing is None else retained(existing)
    for i,path in enumerate(paths,1):
        token.check()
        remaining=max_profile_bytes-used
        if remaining<=0: raise BudgetExceeded("Project memory budget exhausted.")
        result=(import_recording if mixed else import_rsd)(path,token=token,max_profile_bytes=remaining,cache_directory=cache_directory,
            **({"dat_options":(dat_options or {}).get(str(path))} if mixed else {}),
            progress=lambda s,d,t: progress(f"File {i}/{len(paths)}: {path.name} — {s}",d,t) if progress else None)
        digest=result.project.entries[0].profile.source.sha256
        if digest in digests: raise ValueError(f"Duplicate recording content: {path.name}")
        digests.add(digest)
        entries.extend(replace(e,id=f"{'rsd' if e.profile.source.stream.startswith('rsd:') else 'air' if e.profile.source.stream.startswith('air:') else 'gpr' if e.profile.source.stream=='gpr:txt' else 'seismic'}-{digest}:{e.profile.source.stream}") for e in result.project.entries)
        for src,dst in zip(result.project.entries,entries[-len(result.project.entries):]):
            for paired in (False,True):
                marks=result.project.marks(src.id,paired)
                if marks:annotations.append((dst.id,paired,marks))
        used+=retained(result.project)
        frequencies.extend(result.frequencies)
        unavailable.extend(f"{path.name}: {m}" for m in result.unavailable)
    token.check()
    project=Project(entries)
    for item in annotations:project.set_marks(*item)
    return TraditionalImport(project,tuple(frequencies),tuple(unavailable))

def reopen_rsd(path, *, token=None, progress=None, max_profile_bytes=DEFAULT_BUDGET, mixed=False, cache_directory=None, relocations=None):
    token=token or CancellationToken()
    if type(max_profile_bytes) is not int or max_profile_bytes<=0:
        raise ValueError("Invalid project memory budget.")
    cache={}; used=0
    def loader(source,sid,modality,dat_metadata=None):
        nonlocal used
        token.check()
        if source not in cache:
            remaining=max_profile_bytes-used
            if remaining<=0: raise BudgetExceeded("Project memory budget exhausted.")
            result=(import_recording if mixed else import_rsd)(source,token=token,max_profile_bytes=remaining,cache_directory=cache_directory,
                **({"dat_options":{"dat_metadata":dat_metadata}} if mixed and dat_metadata is not None else {}),
                progress=lambda s,d,t: progress(f"{source.name} — {s}",d,t) if progress else None)
            cache[source]=result
            used+=retained(result.project)
        profile=next((e.profile for e in cache[source].project.entries if e.profile.source==sid),None)
        if profile is None: raise ValueError("Saved stream not available.")
        return profile
    def reserve_cut(amount):
        nonlocal used
        if amount+used>max_profile_bytes:raise BudgetExceeded("Cut replay exceeds shared memory budget.")
        used+=amount
    project=load_project(path,loader,token=token,reserve_cut=reserve_cut,cache_directory=cache_directory,relocations=relocations)
    sources={e.profile.source for e in project.entries}
    return TraditionalImport(project,tuple(f for r in cache.values() for f in r.frequencies if f[0] in sources),
                             tuple(f"{p.name}: {m}" for p,r in cache.items() for m in r.unavailable))

def import_recording(path, *, token=None, dat_options=None, **kwargs):
    from .formats import Format, default_registry
    from .io import ByteSource, UnsupportedFormat
    from .bubbles_txt import import_bubbles_txt
    from .seismic_extended import canonical, reflex_header, import_extended, sibling
    import re
    path=canonical(path)
    ext=path.suffix.lower()
    from .airborne import channel, import_airborne
    if channel(path):
        return import_airborne(path,options=dat_options,token=token,**kwargs)
    if re.fullmatch(r"\.\d{2}t",ext) or (ext==".dat" and reflex_header(path) is not None):
        from .radar_reflex import is_radar, import_radar
        if is_radar(path):
            return import_radar(path,token=token,**kwargs)
    if ext in (".bin",".sgy",".segy") or re.fullmatch(r"\.\d{2}t",ext) or (ext==".dat" and reflex_header(path) is not None):
        return import_extended(path,token=token,**(dat_options or {}),**kwargs)
    candidate=default_registry().detect(ByteSource(path),token=token)
    if candidate.format is Format.RSD:
        return import_rsd(path,token=token,**kwargs)
    if candidate.format is Format.GPR_TXT:
        from .gpr_txt import import_gpr
        return import_gpr(path,token=token,options=dat_options,**kwargs)
    if candidate.format is Format.BUBBLES_TXT:
        return import_bubbles_txt(path,token=token,**kwargs)
    if candidate.format is Format.BUBBLES_DAT:
        from .bubbles_dat import import_bubbles_dat
        options=dict(dat_options or {})
        if "dat_metadata" not in options and not options.get("csv_path"):
            options["csv_path"]=sibling(path,".csv")
        return import_bubbles_dat(path,token=token,**options,**kwargs)
    raise UnsupportedFormat(f"{candidate.format} decoder not implemented yet.")
