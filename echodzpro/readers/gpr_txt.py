"""Cipreses-style GPR TXT. Source numbers include every TRAZA marker."""
from dataclasses import dataclass
import hashlib
import math
import re

import numpy as np

from echodzpro.domain import Axis, NativeCoordinates, Profile, SourceIdentity
from .io import ByteSource, BudgetExceeded, CancellationToken, InvalidRecording, SourceChanged


_HEADER = re.compile(
    rb"\s+T(\d{2})(\d{2})(\d{2}(?:\.\d+)?)\s+"
    rb"([NS])(\d{2})(\d{2}\.\d+)\s+([EW])(\d{3})(\d{2}\.\d+)\s+"
    rb"Z(-?\d+(?:\.\d+)?)\s+0x"
)
_HEX = re.compile(rb"[0-9a-fA-F]+")


@dataclass(frozen=True)
class GprRecording:
    profile: Profile
    partial: tuple  # (source id, complete samples, unused hex digits)
    rejected: tuple
    joined: int
    battery_lines: int


def _position(sign, degrees, minutes, limit):
    minute = float(minutes)
    value = int(degrees) + minute / 60
    if minute >= 60 or value > limit:
        return np.nan
    return -value if sign in (b"S", b"W") else value


def read_gpr_txt(path, *, samples, dt_ns, gps_crs=None, token=None, progress=None,
                 max_profile_bytes=512*1024**2):
    """Require instrument settings. Do not infer time zero, velocity or vertical datum."""
    if type(samples) is not int or not 2 <= samples <= 1_000_000:
        raise InvalidRecording("Confirm samples per GPR trace.")
    if type(dt_ns) not in (float,int) or not 0 < dt_ns <= 1e9 or not math.isfinite(dt_ns):
        raise InvalidRecording("Confirm the GPR interval in nanoseconds.")
    if gps_crs not in (None,"EPSG:4326"):
        raise InvalidRecording("Embedded GPS requires geographic degrees.")
    token = token or CancellationToken()
    source = ByteSource(path)
    if source.size * 3 + samples * 24 > max_profile_bytes:
        raise BudgetExceeded("GPR TXT exceeds the in-memory reader budget.")
    def notify(done):
        token.check()
        if progress:
            progress(done, 3*source.size)
        token.check()

    data = b"".join(source.blocks(token=token,progress=lambda n,_: notify(n)))
    digest = hashlib.sha256(data).hexdigest()
    total = data.count(b"TRAZA")
    if total == 0:
        raise InvalidRecording("No TRAZA records.")
    if source.size * 3 + total * (samples * 20 + 2048) + samples * 24 > max_profile_bytes:
        raise BudgetExceeded("GPR grid exceeds the in-memory reader budget.")
    raw = np.full((samples,total),np.nan,dtype=np.float64,order="F")
    partial, rejected, rows = [], [], []
    number = joined = battery = 0
    for line in data.splitlines():
        token.check()
        battery += int(line.startswith(b"BATT "))
        records = line.split(b"TRAZA")[1:]
        joined += max(0,len(records)-1)
        for record in records:
            token.check()
            number += 1
            header = _HEADER.match(record,0,256)
            payload = _HEX.match(record,header.end()) if header else None
            if not payload or len(payload[0]) < 8:
                rejected.append(number)
                continue
            count,tail = divmod(len(payload[0]),8)
            if count > samples:
                raise InvalidRecording(f"GPR trace {number} exceeds the selected sample count.")
            if record[payload.end():].strip():
                raise InvalidRecording(f"Unexpected characters in GPR trace {number}.")
            if count < samples or tail:
                partial.append((number,count,tail))
            h,m,s,ns,lat,lm,ew,lon,om,z = header.groups()
            sec = int(h)*3600 + int(m)*60 + float(s)
            if int(h)>=24 or int(m)>=60 or float(s)>=60:
                sec = np.nan
            y = _position(ns,lat,lm,90)
            x = _position(ew,lon,om,180)
            if not np.isfinite([x,y]).all():
                x = y = np.nan
            # Exact representation of every signed 32-bit word, including values
            # outside float32's consecutive integer range. NaN marks absent samples.
            buf = bytes.fromhex(payload[0][:count*8].decode("ascii"))
            raw[:count,len(rows)] = np.frombuffer(buf,dtype=">i4")
            rows.append((number,x,y,float(z),sec))
            if progress and (number % 64 == 0 or number == total):
                notify(source.size + source.size*number//total)
    if not rows:
        raise InvalidRecording("No valid GPR traces.")
    if source.sha256(token=token,progress=lambda n,_: notify(2*source.size+n)) != digest:
        raise SourceChanged("GPR TXT changed while reading.")
    ids,x,y,z,clock = np.asarray(rows).T
    profile = Profile(source=SourceIdentity(digest,"gpr:txt"),modality="GPR",
        amplitudes=raw[:,:len(rows)],record_ids=ids.astype(np.int64),amplitude_unit="digital counts",
        sample_axes=[Axis("two_way_time",np.arange(samples)*float(dt_ns),"ns","instrument start")],
        trace_axes=[Axis("acquisition_time",clock,"s","instrument time of day")],
        coordinates=NativeCoordinates(x,y,x_unit="deg",y_unit="deg",crs=gps_crs,z=z,z_unit="m"))
    token.check()
    return GprRecording(profile,tuple(partial),tuple(rejected),joined,battery)


def import_gpr(path, *, options, token=None, progress=None, max_profile_bytes=512*1024**2,
               cache_directory=None):
    from .traditional import TraditionalImport
    from echodzpro.projects import Entry, Project
    options = options or {}
    settings = options.get("dat_metadata",options)
    if (not isinstance(settings,dict) or not {"samples","dt_ns"} <= settings.keys()
            or settings.keys()-{"samples","dt_ns","gps_crs"}):
        raise InvalidRecording("GPR requires samples per trace and interval in ns.")
    callback = (lambda n,total: progress("Reading GPR TXT",n,total)) if progress else None
    result = read_gpr_txt(path,token=token,progress=callback,max_profile_bytes=max_profile_bytes,**settings)
    p = result.profile
    entry = Entry.create("gpr-"+p.source.sha256+":gpr:txt",path,p)
    notes = []
    if result.partial:
        notes.append(f"GPR: {len(result.partial)} partial traces retained with missing samples.")
    if result.rejected:
        notes.append(f"GPR: {len(result.rejected)} invalid records rejected.")
    return TraditionalImport(Project([entry]),(),tuple(notes))
