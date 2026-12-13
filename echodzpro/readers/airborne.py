"""Trace-major, headerless airborne radar. Channel is part of source identity."""
from pathlib import Path
import hashlib
import math
import re
import shutil
import tempfile
import numpy as np

from echodzpro.domain import Axis, Modality, Profile, SourceIdentity, NativeCoordinates
from echodzpro.domain.arrays import decode_grid, grid_snapshots
from echodzpro.domain.profile import AIRBORNE_BIN_STREAMS
from echodzpro.projects import Entry, Project
from .io import ByteSource, CancellationToken, BudgetExceeded, InvalidRecording, SourceChanged
from .traditional import TraditionalImport

STREAMS = AIRBORNE_BIN_STREAMS


def channel(path):
    match = re.search(r"\.(ad[12])\.bin$", Path(path).name, re.I)
    return match[1].lower() if match else None


def campaign(path):
    """Scope the documented 400 MHz acquisition to the two supplied flight runs."""
    return bool(re.fullmatch(r"DGA_20190520_(134704_00(?:0[0-9]|1[0-4])|134253_0000)\.ad[12]\.bin",
                             Path(path).name,re.I))


def read_airborne(path, *, samples, dt_ns, token=None, progress=None,
                  navigation_path=None, navigation_metadata=None,
                  max_profile_bytes=1024**3, cache_directory=None):
    token=token or CancellationToken()
    token.check()
    ch=channel(path)
    if not ch:
        raise InvalidRecording("Choose a .ad1.bin or .ad2.bin airborne recording.")
    if (type(samples) is not int or not 2<=samples<=1000000 or type(dt_ns) not in (float,int)
            or not 0<dt_ns<=1e9 or not math.isfinite(dt_ns)):
        raise InvalidRecording("Check airborne samples per trace and interval in ns.")
    src=ByteSource(path)
    nt,extra=divmod(src.size,4*samples)
    if extra or not nt:
        raise InvalidRecording("Airborne BIN size does not match whole Float32 traces. Check sample count.")
    if navigation_path is not None and navigation_metadata is not None:
        raise InvalidRecording("Choose either a navigation file or saved navigation.")
    required=64*samples+1024*nt+min(src.size,src.limits.block_bytes)*2
    if cache_directory is None:
        required+=12*samples*nt
    elif shutil.disk_usage(cache_directory).free < 10*samples*nt+src.limits.reserve_bytes:
        raise BudgetExceeded("Insufficient disk space for the airborne grid and validity mask.")
    if type(max_profile_bytes) is not int or required>max_profile_bytes:
        raise BudgetExceeded("Airborne radar exceeds the remaining memory budget. Use the disk cache.")
    coordinates = None
    navigation_sha = None
    if navigation_path is not None:
        from .airborne_navigation import read_navigation
        coordinates,navigation_sha=read_navigation(navigation_path,nt,token=token)
    elif navigation_metadata is not None:
        if not isinstance(navigation_metadata,dict) or set(navigation_metadata)!={"x","y","z","sha256"}:
            raise InvalidRecording("Invalid saved airborne navigation.")
        navigation_sha = navigation_metadata["sha256"]
        if not isinstance(navigation_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", navigation_sha):
            raise InvalidRecording("Invalid saved airborne navigation SHA-256.")
        try:
            coordinates=NativeCoordinates(navigation_metadata["x"],navigation_metadata["y"],
                x_unit="m",y_unit="m",z=navigation_metadata["z"],z_unit="m")
        except (ValueError, TypeError, OverflowError) as exc:
            raise InvalidRecording("Invalid saved airborne navigation.") from exc
        if coordinates.x.shape != (nt,) or not all(
            np.isfinite(axis).all() for axis in (coordinates.x, coordinates.y, coordinates.z)
        ):
            raise InvalidRecording("Invalid saved airborne navigation: expected finite XYZ per trace.")
    raw=decode_grid((samples,nt),"<f4",cache_directory)
    digest=hashlib.sha256()
    step=max(1,src.limits.block_bytes//(4*samples))
    def notify(done):
        if progress:progress("Reading airborne "+ch.upper(),done,2*src.size)
        token.check()
    notify(0)
    for j in range(0,nt,step):
        width=min(step,nt-j)
        block=src.read(j*samples*4,width*samples*4,token=token)
        digest.update(block)
        values=np.frombuffer(block,dtype="<f4")
        if not np.isfinite(values).all():
            raise InvalidRecording("Nonfinite airborne sample. Check Float32 encoding and acquisition integrity.")
        raw[:,j:j+width]=values.reshape(width,samples).T
        notify((j+width)*samples*4)
    if src.sha256(token=token,progress=lambda n,total:notify(src.size+n))!=digest.hexdigest():
        raise SourceChanged("Airborne recording changed during import.")
    raw,valid=grid_snapshots(raw,None,cache_directory,max_profile_bytes,token.check)
    profile=Profile(source=SourceIdentity(digest.hexdigest(),"air:"+ch),modality=Modality.AIRBORNE,
        amplitudes=raw,valid_mask=valid,record_ids=np.arange(1,nt+1),amplitude_unit="native Float32",
        coordinates=coordinates,navigation_sha256=navigation_sha,
        sample_axes=[Axis("two_way_time",np.arange(samples)*float(dt_ns),"ns","instrument start")])
    token.check()
    return profile


def import_airborne(path,*,options=None,**kwargs):
    if options is None and campaign(path):
        options=dict(samples=8192,dt_ns=2.5)
    if isinstance(options,dict) and set(options)=={"dat_metadata"}:
        options=options["dat_metadata"]
    if not isinstance(options,dict) or not {"samples","dt_ns"} <= set(options) or set(options)-{"samples","dt_ns","navigation_path","navigation_metadata"}:
        raise InvalidRecording("Airborne BIN requires samples and dt_ns. GPS pairing is separate.")
    if kwargs.get("cache_directory") is None and Path(path).stat().st_size >= 32*1024**2:
        kwargs["cache_directory"]=tempfile.gettempdir()
    p=read_airborne(path,**options,**kwargs)
    entry=Entry.create(f"air-{p.source.sha256}:{p.source.stream}",path,p)
    return TraditionalImport(Project([entry]),(),() if p.coordinates is not None else ("Airborne BIN has no embedded GPS. External CSV not attached.",))
