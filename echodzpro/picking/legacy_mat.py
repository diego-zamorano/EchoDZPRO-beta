"""SonarDZPRO v3.122 seismic single-horizon MAT interchange.

Only full, sequential Bubbles recordings with matching source identity
metadata are accepted; MAT has no cryptographic source hash. RSD's legacy
two-channel bottom format is intentionally not guessed.
"""
from pathlib import Path
import os,tempfile
import numpy as np
from scipy.io import loadmat,savemat
from echodzpro.domain import Modality
from .unified import axis
from .catalog import Pick,Provenance

def _geometry(profile,source_path):
    path=Path(source_path);ns,nt=profile.shape
    if profile.modality is not Modality.SEISMICS or profile.source.stream not in ("bubbles:txt","bubbles:dat") or not np.array_equal(profile.record_ids,np.arange(1,nt+1)):
        raise ValueError("Legacy MAT requires a complete sequential Bubbles profile.")
    d=axis(profile)
    if ns<2 or d[0]!=0 or not np.allclose(np.diff(d),d[1],rtol=1e-9,atol=1e-12) or d[1]<=0:raise ValueError("Legacy MAT requires uniform TWT from zero.")
    c=profile.coordinates
    if c is None:ll=np.full((nt,2),np.nan)
    elif c.x_unit==c.y_unit=="deg":ll=np.column_stack((c.y,c.x))
    else:raise ValueError("Legacy MAT requires geographic GPS or no GPS.")
    return path,ns,nt,1000/d[1],ll

def save_mat(catalog,horizon,source_path,destination):
    p=catalog.profile;path,ns,nt,rate,ll=_geometry(p,source_path)
    v=catalog.project(horizon)[0]
    if not np.isfinite(v).any():raise ValueError("No interpreted picks to export.")
    dest=Path(destination)
    if dest.suffix.lower()!=".mat":raise ValueError("Use .mat extension.")
    obj=dict(version=3,kind="Seismic",sourceFile=path.name,sourceFileBytes=path.stat().st_size,
             traceCount=nt,samplesPerTrace=ns,sampleRateHz=rate,twtMs=v[:,None],latlon=ll,
             originalTraceIds=np.arange(1,nt+1)[:,None],sourceTraceCount=nt)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,suffix=".mat",delete=False) as f:tmp=Path(f.name)
        savemat(str(tmp),{"pick":obj},appendmat=False)
        os.replace(tmp,dest)
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)

def load_mat(catalog,horizon,source_path,mat_path):
    p=catalog.profile;path,ns,nt,rate,ll=_geometry(p,source_path)
    if Path(mat_path).stat().st_size>min(32*1024**2, max(1024**2,nt*128+65536)):raise ValueError("Legacy picking MAT exceeds size limit.")
    obj=loadmat(str(mat_path),variable_names=["pick"],simplify_cells=True,verify_compressed_data_integrity=True).get("pick")
    if not isinstance(obj,dict) or obj.get("kind") not in ("Seismic","BubblesTXT"):raise ValueError("Not a SonarDZPRO seismic picking MAT.")
    if (str(obj.get("sourceFile","")).casefold()!=path.name.casefold() or obj.get("sourceFileBytes")!=path.stat().st_size or
        obj.get("samplesPerTrace")!=ns or not np.isclose(float(obj.get("sampleRateHz",0)),rate,rtol=0,atol=1e-8) or
        obj.get("sourceTraceCount",obj.get("traceCount"))!=nt):
        raise ValueError("Legacy MAT source filename, size or geometry mismatch.")
    ids=np.atleast_1d(obj.get("originalTraceIds",np.arange(1,nt+1)))
    if ids.ndim!=1 or ids.dtype.kind not in "iuf" or not np.isfinite(ids).all() or not np.equal(ids,np.floor(ids)).all() or np.any(ids<1) or np.any(ids>nt) or len(np.unique(ids))!=len(ids):raise ValueError("Invalid legacy trace IDs.")
    ids=ids.astype(int)-1
    gps=np.asarray(obj.get("latlon"))
    if len(ids)==1 and gps.shape==(2,):gps=gps.reshape(1,2)
    if gps.shape!=(len(ids),2) or not np.allclose(gps,ll[ids],atol=1e-7,rtol=0,equal_nan=True):raise ValueError("Legacy MAT GPS mismatch.")
    v=np.atleast_1d(obj.get("twtMs"))
    if v.shape!=(len(ids),) or v.dtype.kind not in "iuf" or np.isinf(v).any():raise ValueError("Invalid legacy picking coordinates.")
    updates=tuple((p.key_at(int(j)),None if np.isnan(y) else Pick(float(y),Provenance.IMPORTED)) for j,y in zip(ids,v))
    return catalog.edit(horizon,updates)
