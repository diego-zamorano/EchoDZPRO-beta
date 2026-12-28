"""Versioned JSON project manifests. No code execution or embedded amplitudes."""
import hashlib
import json
import math
import os
import re
import tempfile
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
import numpy as np
from echodzpro.airborne_surface import SurfaceReference
from echodzpro.domain import Profile, SourceIdentity, TraceKey, Modality
from echodzpro.domain.identity import index, text
from echodzpro.picking import PickingCatalog, Horizon, Pick, Role
from echodzpro.readers import ByteSource, ReaderError, CancellationToken, Cancelled
from echodzpro.readers.io import stamp
from .model import Entry, Project

from echodzpro.processing import Stack

SCHEMA = 2
SURFACE_SCHEMA = 7
SCENE_SCHEMA = 8
MAX_MANIFEST_BYTES = 64 * 1024**2


class ProjectError(ValueError): pass


class MissingSource(ProjectError):
    def __init__(self, path, digest):
        self.path, self.digest = path, digest
        super().__init__(f"Recording not found: {path}")


def fields(obj, *names):
    if not isinstance(obj, dict) or set(obj) != set(names):
        raise ProjectError("Invalid manifest object fields.")
    return obj


def unique(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ProjectError("Duplicate JSON key.")
        result[k] = v
    return result


def encode(obj):
    return json.dumps(obj, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def fingerprint(p, *, include_attached_navigation=True):
    """Detect geometry, identity, validity, or amplitude changes in a reloaded profile."""
    h = hashlib.sha256()
    def put(x):
        b = encode(x)
        h.update(len(b).to_bytes(8, "big"))
        h.update(b)
    def arr(a):
        put([a.dtype.str, a.shape])
        if a.flags.c_contiguous:
            h.update(memoryview(a).cast("B"))
        else:
            # Keep fingerprints identical to the original C-order encoding.
            with np.nditer(a, flags=["external_loop", "buffered"], order="C",
                           buffersize=262144) as blocks:
                for block in blocks:
                    h.update(block.tobytes())
    put([p.source.sha256, p.source.stream, p.modality, p.amplitude_unit])
    for a in (p.amplitudes, p.valid_mask, p.record_ids):
        arr(a)
    for axes in (p.sample_axes, p.trace_axes):
        put(len(axes))
        for a in axes:
            put([a.kind, a.unit, a.reference])
            arr(a.values)
    has_attached_navigation = p.navigation_sha256 is not None
    c = p.coordinates if include_attached_navigation or not has_attached_navigation else None
    put(c is not None)
    if c is not None:
        put([c.x_unit, c.y_unit, c.crs, c.z_unit, c.vertical_reference])
        arr(c.x); arr(c.y)
        if c.z is not None:
            arr(c.z)
    if p.ping_depth is not None:
        put("ping-depth-v1")
        for a in (p.ping_depth.start,p.ping_depth.end,p.ping_depth.counts,p.ping_depth.bottom): arr(a)
    if p.trace_headers is not None:
        put(["reflex-radar-headers-v1",p.companion_sha256])
        if p.trace_header_sources is not None:
            put(["reflex-radar-header-sources-v1",p.trace_header_sources])
        h.update(p.trace_headers)
    if p.segy_delays_ms is not None:
        put(["segy-trace-delays-v1",p.segy_native_samples,p.segy_delays_ms])
    if include_attached_navigation and has_attached_navigation:
        put(["airborne-navigation-v1",p.navigation_sha256])
    return h.hexdigest()


def dump_catalog(c):
    if c is None:
        return None
    return dict(active=c.active_id, next_id=c.next_id, revision=c.revision, unit=c.unit,
                horizons=[dict(id=h.id, name=h.name, color=h.color, role=h.role,
                               visible=h.visible, locked=h.locked, data_revision=h.data_revision,
                               picks=[[k.record, p.value, p.provenance, p.uncertainty]
                                      for k,p in sorted(h.picks.items(),key=lambda x:x[0].record)])
                          for h in c.horizons])


def load_catalog(profile, obj, *, legacy_radar=False):
    if legacy_radar and profile.modality in (Modality.GPR, Modality.AIRBORNE) and obj is None:
        return PickingCatalog(profile)
    if profile.modality is Modality.SIDEVU:
        if obj is not None:
            raise ProjectError(f"{profile.modality} cannot contain picking.")
        return None
    fields(obj,"active","next_id","revision","unit","horizons")
    base = PickingCatalog(profile)
    protected_bottom = base.horizons[0].protected
    if obj["unit"] != base.unit or not isinstance(obj["horizons"], list) or not obj["horizons"]:
        raise ProjectError("Invalid catalog unit or empty horizons.")
    horizons = []
    last = 0
    revision = index(obj["revision"], "Catalog revision")
    for row in obj["horizons"]:
        fields(row,"id","name","color","role","visible","locked","data_revision","picks")
        id = index(row["id"], "Horizon ID")
        role = Role(row["role"])
        expected = Role.BATHYMETRY if id == 1 and protected_bottom else Role.HORIZON
        if id <= last or role is not expected:
            raise ProjectError("Invalid horizon ID order or role.")
        last = id
        data_revision = index(row["data_revision"], "Data revision")
        if data_revision > revision or (row["picks"] and not data_revision):
            raise ProjectError("Invalid horizon data revision.")
        if not isinstance(row["picks"], list):
            raise ProjectError("Invalid pick list.")
        # Reuse the actual editing validation (sample support, keys, duplicate
        # records, role). Restore the saved lock only after loading picks.
        h = Horizon(id, "Temporary", "#000000", role, True, False, MappingProxyType({}))
        temp = base._copy(horizons=(h,), active_id=id)
        temp = temp.properties(id, name=row["name"], color=row["color"],
                               visible=row["visible"], locked=False)
        edits = []
        for pick in row["picks"]:
            if not isinstance(pick, list) or len(pick) != 4:
                raise ProjectError("Invalid pick record.")
            record, value, prov, uncertainty = pick
            edits.append((TraceKey(profile.source, record), Pick.for_profile(profile, value, prov, uncertainty)))
        temp = temp.edit_bottom(edits) if role is Role.BATHYMETRY else temp.edit(id, edits)
        temp = temp.properties(id, locked=row["locked"])
        from echodzpro.picking.catalog import distinct_color
        color=distinct_color(row["color"],horizons)
        horizons.append(replace(temp.get(id), color=color, data_revision=data_revision))
    active, next_id = index(obj["active"]), index(obj["next_id"])
    ids = {h.id for h in horizons}
    if active not in ids or next_id <= last or (protected_bottom and 1 not in ids):
        raise ProjectError("Invalid catalog identifiers.")
    return base._copy(horizons=tuple(horizons), active_id=active, next_id=next_id, revision=revision)


def verify_source(path, digest, checked, token=None):
    p = Path(path).resolve(strict=True)
    if p not in checked:
        checked[p] = ByteSource(p).sha256(token=token)
    if checked[p] != digest:
        raise ProjectError("Source SHA-256 mismatch: " + str(p))
    return p


def protect_project_destination(destination, source, description):
    if destination == source.resolve() or (destination.exists() and destination.samefile(source)):
        raise ProjectError(f"Project cannot overwrite {description}.")


def dump_surface_reference(entry):
    reference = entry.surface_reference
    source = entry.profile.source
    result = dict(
        sha256=source.sha256, stream=source.stream, unit="ns", reference="instrument",
        picks=[[key.record, None if math.isnan(value) else float(value)]
               for key, value in zip(reference.trace_keys, reference.surface_ns, strict=True)],
    )
    if entry.surface_csv_sha256 is not None:
        result["csv_sha256"] = entry.surface_csv_sha256
    return result


def load_surface_reference(profile, obj):
    fields(obj, "sha256", "stream", "unit", "reference", "picks",
           *(("csv_sha256",) if isinstance(obj, dict) and "csv_sha256" in obj else ()))
    source = SourceIdentity(obj["sha256"], obj["stream"])
    if source != profile.source:
        raise ProjectError("Surface reference belongs to a different source stream.")
    if (obj["unit"], obj["reference"]) != ("ns", "instrument"):
        raise ProjectError("Surface reference requires instrument time in nanoseconds.")
    picks = obj["picks"]
    if not isinstance(picks, list) or len(picks) != profile.shape[1]:
        raise ProjectError("Surface reference requires one pick entry per original trace.")
    keys, values = [], []
    for row in picks:
        if not isinstance(row, list) or len(row) != 2:
            raise ProjectError("Invalid surface pick record.")
        record, value = row
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            raise ProjectError("Surface pick time must be a finite number or null.")
        keys.append(TraceKey(source, record))
        values.append(float("nan") if value is None else float(value))
    if "csv_sha256" in obj and not isinstance(obj["csv_sha256"], str):
        raise ProjectError("Invalid surface CSV SHA-256.")
    return dict(surface_reference=SurfaceReference(keys, values), surface_csv_sha256=obj.get("csv_sha256"))


def save_project(project, path, *, token=None, progress=None):
    """Write manifest atomically in the target directory; preserve previous file on failure."""
    if not isinstance(project, Project):
        raise TypeError("Expected Project.")
    token = token or CancellationToken()
    token.check()
    path = Path(path).absolute()
    if path.suffix.lower() != ".echo":
        raise ProjectError("Project file must use .echo extension.")
    path = path.parent.resolve() / path.name
    if path.is_symlink():
        raise ProjectError("Project destination must not be a symbolic link.")
    from echodzpro.readers.seismic_extended import (
        STREAMS, metadata as extended_metadata, reflex_header, reflex_info,
    )
    checked = {}
    source_stamps = {}
    companions = {}
    rows = []
    entries = project.entries
    for index, e in enumerate(entries):
        if progress:
            progress(f"Verifying profile {index + 1} of {len(entries)}...", index, len(entries) + 1)
        token.check()
        p = Path(e.path).resolve(strict=True)
        if p not in source_stamps:
            source_stamps[p] = stamp(p.stat())
        p = verify_source(p, e.profile.source.sha256, checked, token)
        protect_project_destination(path, p, "an original recording")
        stream = e.profile.source.stream
        seismic_reflex = stream in STREAMS and stream.startswith("reflex:")
        external_header = e.profile.companion_sha256 is not None and stream != "air:segy"
        if external_header or seismic_reflex:
            header = reflex_header(p)
            if header is None:
                raise ProjectError("ReflexW companion header is missing.")
            protect_project_destination(path, header, "a ReflexW companion header")
            if header not in source_stamps:
                source_stamps[header] = stamp(header.stat())
        if external_header:
            from echodzpro.readers.radar_reflex import radar_info
            if radar_info(p)["header_sha256"] != e.profile.companion_sha256:
                raise ProjectError("ReflexW radar companion header changed since import.")
            companions[p] = (header, e.profile.companion_sha256)
        try:
            locator = os.path.relpath(p, path.parent)
            locator = Path(locator).as_posix()
            relative = True
        except ValueError:  # Different Windows drives.
            locator, relative = str(p), False
        rows.append(dict(id=e.id, path=locator, relative=relative, sha256=e.profile.source.sha256,
                         stream=e.profile.source.stream, modality=e.profile.modality,
                         fingerprint=fingerprint(e.profile), catalog=dump_catalog(e.catalog), processing=e.processing.dump()))
        if e.id in project._cuts:
            rows[-1]["cut"]=project._cuts[e.id]
        if e.id in project._air_references:
            rows[-1]["air_reference"]=project._air_references[e.id].dump()
        if e.surface_reference is not None:
            rows[-1]["surface_reference"] = dump_surface_reference(e)
        if e.profile.source.stream in ("air:ad1","air:ad2"):
            rows[-1]["dat_metadata"] = dict(samples=e.profile.shape[0],
                dt_ns=float(e.profile.sample_axes[0].values[1]))
            if e.profile.navigation_sha256 is not None:
                c=e.profile.coordinates
                rows[-1]["dat_metadata"]["navigation_metadata"]=dict(
                    x=c.x.tolist(),y=c.y.tolist(),z=c.z.tolist(),sha256=e.profile.navigation_sha256)
        elif e.profile.source.stream=="gpr:txt":
            rows[-1]["dat_metadata"] = dict(samples=e.profile.shape[0],
                dt_ns=float(e.profile.sample_axes[0].values[1]),gps_crs=e.profile.coordinates.crs)
        elif e.profile.source.stream=="bubbles:dat":
            from echodzpro.readers.bubbles_dat import metadata
            rows[-1]["dat_metadata"]=project._cut_metadata[e.id] if e.id in project._cuts else metadata(e.profile)
        elif e.profile.source.stream in STREAMS:
            if seismic_reflex:
                header_sha = reflex_info(p)["header_sha"]
                if not e.profile.sample_axes[0].reference.endswith(header_sha):
                    raise ProjectError("ReflexW companion header changed since import.")
                companions[p] = (header, header_sha)
            rows[-1]["dat_metadata"]=project._cut_metadata[e.id] if e.id in project._cuts else extended_metadata(e.profile)
    token.check()
    manifest=dict(format="EchoDZPRO", schema=SCHEMA, active=project.active_id, profiles=rows)
    if project.has_rsd:
        manifest.update(schema=3, rsd_crs=project.rsd_crs, rsd_crs_origin=project.rsd_crs_origin)
    if project._annotations:
        manifest["annotations"]=[{"id":id,"paired":paired,"marks":[m.dump() for m in marks]} for (id,paired),marks in project._annotations.items()]
    if any("dat_metadata" in row for row in rows) or "annotations" in manifest:manifest["schema"]=4
    if project._cuts:manifest["schema"]=5
    if project._air_references:manifest["schema"]=6
    if any("surface_reference" in row for row in rows):
        manifest["schema"] = SURFACE_SCHEMA
    scene=getattr(project,'_scene3d_state',None)
    if scene is not None:
        from echodzpro.scene3d.project_scene import validate
        manifest['scene3d']=validate(scene)
        manifest['schema']=SCENE_SCHEMA
    if progress:
        progress("Writing project...", len(entries), len(entries) + 1)
        token.check()
    tmp = None;resource=None;committed=False
    try:
        if 'scene3d' in manifest and 'terrain' in manifest['scene3d']:
            from echodzpro.scene3d.project_scene_resource import materialize
            resource=materialize(manifest['scene3d'],project,path,token)
            manifest['scene3d']=resource.state
        payload = encode(manifest)
        if len(payload) > MAX_MANIFEST_BYTES:
            raise ProjectError("Project manifest exceeds byte limit.")
        with tempfile.NamedTemporaryFile("wb", dir=path.parent, prefix=".echo-", suffix=".tmp", delete=False) as f:
            tmp = Path(f.name)
            f.write(payload); f.flush(); os.fsync(f.fileno())
        token.check()
        rechecked = {}
        try:
            for source, digest in checked.items():
                verify_source(source, digest, rechecked, token)
                protect_project_destination(path, source, "an original recording")
            for source, (header, digest) in companions.items():
                if reflex_header(source) != header:
                    raise ProjectError("ReflexW companion header changed during save: " + str(header))
                verify_source(header, digest, rechecked, token)
                protect_project_destination(path, header, "a ReflexW companion header")
            for source, initial_stamp in source_stamps.items():
                if stamp(source.stat()) != initial_stamp:
                    raise ProjectError("Source changed during save: " + str(source))
        except Cancelled:
            raise
        except (OSError, ReaderError) as exc:
            raise ProjectError("Cannot revalidate project sources: " + str(exc)) from exc
        token.check()
        if path.is_symlink():
            raise ProjectError("Project destination must not be a symbolic link.")
        if resource is not None:
            from echodzpro.scene3d.project_scene_resource import resolve
            resolve(resource.state['terrain'],path.parent,token=token)
        os.replace(tmp, path)
        committed=True
        if resource is not None:
            project._scene3d_state=resource.state;project._scene3d_base=path.parent;project._scene3d_staging_root=None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
        if resource is not None and not committed:resource.rollback()
    return path


def load_project(path, loader, *, relocations=None, max_commands=100, max_bytes=None, token=None,reserve_cut=None,cache_directory=None):
    """Reopen using a trusted application-supplied loader(path, source, modality).
    Relocations maps SHA-256 to explicit replacement paths. No dynamic imports.
    The full project is returned only after all profiles have been verified.
    """
    from echodzpro.readers.seismic_extended import STREAMS, reflex_header
    token = token or CancellationToken()
    token.check()
    path = Path(path).resolve(strict=True)
    with path.open("rb") as f:
        payload = f.read(MAX_MANIFEST_BYTES+1)
    if len(payload) > MAX_MANIFEST_BYTES:
        raise ProjectError("Project manifest exceeds byte limit.")
    try:
        obj = json.loads(payload, object_pairs_hook=unique,
                         parse_constant=lambda x: (_ for _ in ()).throw(ProjectError("Nonfinite JSON value.")))
        schema = obj.get("schema") if isinstance(obj, dict) else None
        fields(obj, "format", "schema", "active", "profiles",
               *(("annotations",) if schema in (4,5,6,SURFACE_SCHEMA,SCENE_SCHEMA) and "annotations" in obj else ()),
               *(("rsd_crs", "rsd_crs_origin")
                 if schema == 3 or (schema in (4,5,6,SURFACE_SCHEMA,SCENE_SCHEMA) and "rsd_crs" in obj) else ()),
               *(("scene3d",) if schema == SCENE_SCHEMA else ()))
        if obj["format"] != "EchoDZPRO" or type(schema) is not int or schema not in (1, SCHEMA, 3, 4, 5, 6, SURFACE_SCHEMA, SCENE_SCHEMA):
            raise ProjectError("Unsupported project schema.")
        if not isinstance(obj["profiles"], list) or not obj["profiles"]:
            raise ProjectError("Empty project.")
        # Validate IDs before reading sources.
        ids = set()
        for row in obj["profiles"]:
            if not isinstance(row, dict):
                raise ProjectError("Invalid profile record.")
            names=("id","path","relative","sha256","stream","modality","fingerprint","catalog")
            fields(row, *names,
                   *(("processing",) if schema >= 2 else ()),
                   *(("dat_metadata",) if schema in (4,5,6,SURFACE_SCHEMA,SCENE_SCHEMA) and row.get("stream") in
                     ("bubbles:dat","gpr:txt","air:ad1","air:ad2",*STREAMS) else ()),
                   *(("cut",) if schema in (5,6,SURFACE_SCHEMA,SCENE_SCHEMA) and "cut" in row else ()),
                   *(("air_reference",) if schema in (6,SURFACE_SCHEMA,SCENE_SCHEMA) and "air_reference" in row else ()),
                   *(("surface_reference",) if schema in (SURFACE_SCHEMA,SCENE_SCHEMA) and "surface_reference" in row else ()))
            id = text(row["id"], "Profile ID")
            if id in ids:
                raise ProjectError("Duplicate profile ID.")
            ids.add(id)
        if obj["active"] not in ids:
            raise ProjectError("Unknown active profile.")
        entries, checked = [], {}
        for row in obj["profiles"]:
            sid = SourceIdentity(row["sha256"], row["stream"])
            modality = Modality(row["modality"])
            if type(row["relative"]) is not bool:
                raise ProjectError("Invalid source path type.")
            if not isinstance(row["path"], str) or not row["path"] or "\x00" in row["path"]:
                raise ProjectError("Invalid source path.")
            locator = Path(row["path"])
            if row["relative"] and locator.anchor:
                raise ProjectError("Invalid relative source path.")
            if not re.fullmatch(r"[0-9a-f]{64}", row["fingerprint"]):
                raise ProjectError("Invalid profile fingerprint.")
            replacement = (relocations or {}).get(sid.sha256)
            if replacement is None and not row["relative"] and not locator.is_absolute():
                raise ProjectError("Source path requires explicit relocation.")
            source = Path(replacement) if replacement is not None else (path.parent / locator if row["relative"] else locator)
            token.check()
            try:
                source = verify_source(source, sid.sha256, checked, token)
            except FileNotFoundError as exc:
                raise MissingSource(source, sid.sha256) from exc
            profile = loader(source, sid, modality, row["dat_metadata"]) if "dat_metadata" in row else loader(source, sid, modality)
            token.check()
            if not isinstance(profile, Profile) or profile.source != sid or profile.modality != modality:
                raise ProjectError("Loader returned incompatible profile.")
            if "cut" in row:
                from .cut import replay
                profile=replay(profile,row["cut"],reserve=reserve_cut,cache_directory=cache_directory,check=token.check)
            if fingerprint(profile) != row["fingerprint"]:
                raise ProjectError("Reloaded profile differs from saved original.")
            catalog = load_catalog(profile, row["catalog"], legacy_radar=True)
            surface = load_surface_reference(profile, row["surface_reference"]) if "surface_reference" in row else {}
            entries.append(Entry(row["id"], source, profile, catalog,
                                 Stack.load(row["processing"]) if schema >= 2 else Stack(), **surface))
        # Recheck after decoding to catch source changes during load.
        checked = {}
        for e in entries:
            verify_source(e.path, e.profile.source.sha256, checked, token)
        for e in entries:
            profile = e.profile
            digest = profile.companion_sha256
            stream = profile.source.stream
            if stream == "air:segy":
                # The radar SEG-Y reader verifies its embedded trace headers.
                continue
            if stream in STREAMS and stream.startswith("reflex:"):
                digest = profile.sample_axes[0].reference.partition("companion SHA256=")[2]
            if digest is not None:
                token.check()
                header = reflex_header(e.path)
                if header is None:
                    raise ProjectError("ReflexW companion header is missing.")
                verify_source(header, digest, checked, token)
        token.check()
        settings = dict(rsd_crs=obj["rsd_crs"],rsd_crs_origin=obj["rsd_crs_origin"]) if "rsd_crs" in obj else {}
        project=Project(entries, obj["active"], max_commands=max_commands, max_bytes=max_bytes, **settings)
        if schema == SCENE_SCHEMA:
            from echodzpro.scene3d.project_scene import validate
            project._scene3d_state=validate(obj['scene3d'])
            if 'terrain' in project._scene3d_state:
                from echodzpro.scene3d.project_scene_resource import resolve
                resolve(project._scene3d_state['terrain'],path.parent,token=token)
            project._scene3d_base=path.parent
        for row in obj["profiles"]:
            if "air_reference" in row:
                from echodzpro.airborne_geometry import AirReference
                project.set_air_reference(row["id"],AirReference.load(row["air_reference"]))
            if "cut" in row:
                project._cuts[row["id"]]=row["cut"]
                project._cut_metadata[row["id"]]=row.get("dat_metadata")
        if "rsd_crs" in obj and not project.has_rsd:
            raise ProjectError("RSD settings require an RSD stream.")
        if "annotations" in obj:
            from echodzpro.annotations import Mark
            seen=set()
            for row in obj["annotations"]:
                fields(row,"id","paired","marks")
                key=(row["id"],row["paired"])
                if key in seen:raise ProjectError("Duplicate annotation view.")
                seen.add(key)
                project.set_marks(*key,[Mark.load(m) for m in row["marks"]])
        return project
    except Cancelled:
        raise
    except (ValueError, TypeError, KeyError, OSError, RecursionError, OverflowError, ReaderError) as exc:
        if isinstance(exc, ProjectError):
            raise
        raise ProjectError("Cannot open project: " + str(exc)) from exc
