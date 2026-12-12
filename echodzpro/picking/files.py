"""Portable, source-specific JSON picking file (no executable content)."""
import json,os,tempfile
from pathlib import Path
from echodzpro.projects.storage import dump_catalog,load_catalog,fingerprint,encode,unique,MAX_MANIFEST_BYTES

def save_picking(catalog,path):
    path=Path(path)
    if path.suffix.lower()!=".epick":raise ValueError("Use .epick extension.")
    data=encode({"format":"EchoDZPRO picking","schema":1,"fingerprint":fingerprint(catalog.profile),"catalog":dump_catalog(catalog)})
    if len(data)>MAX_MANIFEST_BYTES:raise ValueError("Picking file too large.")
    tmp=None
    try:
        with tempfile.NamedTemporaryFile("wb",dir=path.parent,delete=False) as f:
            tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def load_picking(profile,path):
    with open(path,"rb") as f:data=f.read(MAX_MANIFEST_BYTES+1)
    if len(data)>MAX_MANIFEST_BYTES:raise ValueError("Picking file too large.")
    obj=json.loads(data,object_pairs_hook=unique,parse_constant=lambda x:(_ for _ in ()).throw(ValueError("Nonfinite JSON")))
    if not isinstance(obj,dict) or set(obj)!={"format","schema","fingerprint","catalog"} or obj["format"]!="EchoDZPRO picking" or obj["schema"]!=1 or obj["fingerprint"]!=fingerprint(profile):raise ValueError("Picking belongs to another source or geometry.")
    return load_catalog(profile,obj["catalog"])
