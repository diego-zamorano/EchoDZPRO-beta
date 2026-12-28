"""Portable, source-specific JSON picking file (no executable content)."""
import json,os,tempfile
from pathlib import Path
from echodzpro.projects.storage import dump_catalog,load_catalog,fingerprint,encode,unique,MAX_MANIFEST_BYTES


class PickingSourceMismatch(ValueError):
    """Picking identity differs from the selected profile."""

def save_picking(catalog,path,*,horizon_id=None):
    path=Path(path)
    if path.suffix.lower()!=".epick":raise ValueError("Use .epick extension.")
    if horizon_id is None:
        kind = "EchoDZPRO picking"
    else:
        # Keep a single native row, without adding a synthetic RSD bottom.
        h = catalog.get(horizon_id)
        catalog = catalog._copy(horizons=(h,), active_id=h.id)
        kind = "EchoDZPRO horizon"
    data=encode({"format":kind,"schema":1,
                 "fingerprint":fingerprint(catalog.profile, include_attached_navigation=False),
                 "catalog":dump_catalog(catalog)})
    if len(data)>MAX_MANIFEST_BYTES:raise ValueError("Picking file too large.")
    tmp=None
    try:
        with tempfile.NamedTemporaryFile("wb",dir=path.parent,delete=False) as f:
            tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def load_picking(profile,path,*,current=None):
    with open(path,"rb") as f:data=f.read(MAX_MANIFEST_BYTES+1)
    if len(data)>MAX_MANIFEST_BYTES:raise ValueError("Picking file too large.")
    obj=json.loads(data,object_pairs_hook=unique,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("Nonfinite JSON")))
    if (not isinstance(obj,dict) or set(obj)!={"format","schema","fingerprint","catalog"}
            or obj["format"] not in ("EchoDZPRO picking", "EchoDZPRO horizon")
            or type(obj["schema"]) is not int or obj["schema"]!=1):
        raise ValueError("Picking belongs to another source or geometry.")
    if obj["fingerprint"] != fingerprint(profile, include_attached_navigation=False):
        # Older files may include the exact navigation from the saving profile.
        if profile.navigation_sha256 is None or obj["fingerprint"] != fingerprint(profile):
            raise PickingSourceMismatch("Picking belongs to another source or geometry.")
    if obj["format"] == "EchoDZPRO picking":
        return load_catalog(profile,obj["catalog"])
    from .catalog import PickingCatalog
    from echodzpro.domain.identity import index
    if current is None:
        current = PickingCatalog(profile)
    if current.profile is not profile:
        raise ValueError("Destination profile changed.")
    src = obj["catalog"]
    if (not isinstance(src, dict) or set(src) != {"active","horizons","revision","unit","next_id"}
            or src["unit"] != current.unit or not isinstance(src["horizons"], list)
            or len(src["horizons"]) != 1 or not isinstance(src["horizons"][0], dict)):
        raise ValueError("Invalid individual horizon.")
    row = src["horizons"][0]
    source_id = index(row.get("id"))
    if (source_id < 1 or index(src["active"]) != source_id or index(src["next_id"]) <= source_id
            or index(row.get("data_revision")) > index(src["revision"])):
        raise ValueError("Invalid horizon identity or revision.")
    bottom = current.horizons[0].protected and source_id == 1
    if bottom and (current.get(1).locked or current.get(1).picks):
        raise ValueError("Cannot replace a locked or populated P1 bottom with an individual import.")
    destination = 1 if bottom else current.next_id
    row = dict(row, id=destination)
    # Use the full catalog validator for role, sample support, keys and locks.
    result = dump_catalog(current)
    if bottom:
        result["horizons"][0] = row
    else:
        result["horizons"].append(row)
    result.update(active=destination, next_id=max(current.next_id, destination+1),
                  revision=max(current.revision+1,src["revision"]))
    return load_catalog(profile, result)
