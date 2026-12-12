"""Explicit synthetic demonstration; never presented as an imported recording."""
import hashlib
import numpy as np
from echodzpro.domain import Profile, Axis, SourceIdentity, Modality, NativeCoordinates
from echodzpro.projects import Entry, Project
from .session import ChannelInfo

def demo_project():
    x = np.arange(128)[None,:]
    y = np.arange(64)[:,None]
    rows = []
    metadata = []
    for i,(mod,stream,freq,side) in enumerate([
        ("Traditional","demo:20",50,None), ("Traditional","demo:21",200,None),
        ("ClearVu","demo:9",None,None), ("SideVu","demo:11",None,"Port"),
        ("Seismics","demo:seismic",None,None)]):
        sid = SourceIdentity(hashlib.sha256(b"synthetic-demo-seismic" if mod=="Seismics" else b"synthetic-demo-rsd").hexdigest(),stream)
        data = np.sin(x/9+y/4+i).astype(np.float32)
        kind,unit = ("two_way_time","ms") if mod=="Seismics" else (("slant_range","m") if mod=="SideVu" else ("depth","m"))
        p = Profile(source=sid,modality=mod,amplitudes=data,record_ids=np.arange(128),
                    coordinates=NativeCoordinates(np.arange(128,dtype=float)*2,10*np.sin(np.arange(128)/25),x_unit="m",y_unit="m"),
                    amplitude_unit="synthetic",sample_axes=[Axis(kind,np.arange(64)*.125,unit)])
        rows.append(Entry.create(str(i), "synthetic-demo.txt" if mod=="Seismics" else "synthetic-demo.rsd",p))
        metadata.append(ChannelInfo(sid,freq,side))
    return Project(rows),tuple(metadata)
