"""Sonar geometry in native sample centres; no changes to acquisition data.

GPS results use a labelled local spherical approximation (R=6371008.8 m),
not a CRS assignment or georeferenced product. SideVu assumes flat bottom
and heading inferred from local GPS course, not instrument heading.
"""
from dataclasses import dataclass
import math
import numpy as np
from .domain import AxisKind, Modality, TraceKey
from .domain.identity import index

RADIUS=6371008.8
FACTORS={"m":1.,"km":1000.,"ft":.3048}
TIME={"s":1.,"ms":.001,"us":1e-6,"ns":1e-9}

@dataclass(frozen=True,slots=True)
class Endpoint:
    key: TraceKey
    sample: int
    range_m: float

@dataclass(frozen=True,slots=True)
class Measurement:
    kind: str
    value_m: float
    horizontal_m: float | None
    vertical_m: float | None
    method: str

def endpoint(profile,j,i):
    j,i=index(j,"Trace position"),index(i,"Sample position")
    if profile.modality not in (Modality.TRADITIONAL,Modality.CLEARVU,Modality.SIDEVU):
        raise ValueError("Sonar measurements require a sonar profile.")
    if j>=profile.shape[1] or i>=profile.shape[0] or not profile.valid_mask[i,j]:
        raise ValueError("Select a valid native sample.")
    d=profile.ping_depth
    if d is not None:
        if not np.isfinite(d.start[j]) or i>=d.counts[j]:
            raise ValueError("No valid acoustic range for this ping.")
        r=d.start[j]+(d.end[j]-d.start[j])*i/(d.counts[j]-1)
    else:
        kind=AxisKind.SLANT_RANGE if profile.modality==Modality.SIDEVU else AxisKind.DEPTH
        a=next((a for a in profile.sample_axes if a.kind==kind),None)
        if a is None: raise ValueError("No metric sample axis.")
        r=float(a.values[i])*FACTORS[a.unit]
    if not math.isfinite(r) or r<0: raise ValueError("Invalid metric sample.")
    return Endpoint(profile.key_at(j),i,float(r))

def _resolve(p,e):
    if not isinstance(e,Endpoint): raise ValueError("Expected a measurement endpoint.")
    j=p.position_of(e.key)
    if j is None or endpoint(p,j,e.sample)!=e:
        raise ValueError("Endpoint does not belong to this native profile.")
    return j

def point_depth(p,a):
    _resolve(p,a)
    if p.modality==Modality.SIDEVU:
        raise ValueError("SideVu slant range is not point depth.")
    return Measurement("Point depth",a.range_m,None,a.range_m,"Acoustic depth below sonar origin; no vertical datum")

def _bottom(p,j):
    d=p.ping_depth
    if d is None or not np.isfinite(d.bottom[j]) or d.bottom[j]<=0:
        raise ValueError("No positive recorded bottom depth for this ping.")
    return float(d.bottom[j])

def shadow_height(p,a,b):
    j,k=_resolve(p,a),_resolve(p,b)
    if p.modality!=Modality.SIDEVU or j!=k:
        raise ValueError("Shadow endpoints must be in the same SideVu ping and channel.")
    H=_bottom(p,j)
    if not 0<a.range_m<b.range_m or b.range_m<=H:
        raise ValueError("Shadow end must be farther than echo edge and bottom depth.")
    h=H*(1-a.range_m/b.range_m)
    return Measurement("Shadow height",h,None,h,"Flat bottom; recorded depth; straight ray; echo top and shadow end")

def _local(p,j,source_crs=None):
    c=p.coordinates
    if c is None: raise ValueError("No horizontal coordinates.")
    x,y=np.asarray(c.x,dtype=float),np.asarray(c.y,dtype=float)
    valid=np.isfinite(x)&np.isfinite(y)
    if c.x_unit==c.y_unit=="deg":
        valid &= (abs(x)<=180)&(abs(y)<90)
        if not valid[j]: raise ValueError("Selected ping has no valid GPS.")
        if source_crs or c.crs:
            from .rsd_crs import validate_rsd_crs
            from pyproj import CRS
            crs=CRS.from_user_input(validate_rsd_crs(c.crs or source_crs))
            from .distances import geodesic_inverse
            az,_,dist=geodesic_inverse(crs.get_geod(),np.full(valid.sum(),x[j]),np.full(valid.sum(),y[j]),x[valid],y[valid])
            xx=np.full(len(x),np.nan); yy=xx.copy()
            xx[valid]=dist*np.sin(np.deg2rad(az)); yy[valid]=dist*np.cos(np.deg2rad(az))
            label=f"Local geodesic coordinates on {crs.to_string()} ellipsoid"
        else:
            xx=RADIUS*math.cos(math.radians(y[j]))*np.deg2rad((x-x[j]+180)%360-180)
            yy=RADIUS*np.deg2rad(y-y[j])
            label="Local spherical GPS approximation; datum not assigned"
    elif c.x_unit==c.y_unit and c.x_unit in FACTORS:
        if not valid[j]: raise ValueError("Selected ping has no valid native XY.")
        xx=(x-x[j])*FACTORS[c.x_unit]; yy=(y-y[j])*FACTORS[c.y_unit]
        label="Native planar XY; not a geographic transform"
    else: raise ValueError("Unsupported coordinate units.")
    return np.column_stack((xx,yy)),valid,label

def _ground(p,j,r,xy,valid):
    H=_bottom(p,j)
    if r<=H: raise ValueError("Select bottom echo beyond recorded depth, not water column.")
    a=next((a for a in p.trace_axes if a.kind==AxisKind.ACQUISITION_TIME),None)
    if a is None or not valid[j]: raise ValueError("Valid GPS and acquisition clock required.")
    t=np.asarray(a.values,dtype=float)*TIME[a.unit]
    local=valid&np.isfinite(t)&(abs(t-t[j])<=1.5)
    if local.sum()<2: raise ValueError("Insufficient nearby GPS for heading.")
    dt=t[local]-t[local].mean()
    denom=dt@dt
    if denom<=0: raise ValueError("No temporal separation for heading.")
    d=dt@xy[local]/denom
    n=float(np.linalg.norm(d))
    if not np.isfinite(n) or n*np.ptp(t[local])<.5:
        raise ValueError("Local GPS displacement insufficient for heading.")
    parts=p.source.stream.split(":")
    side={"2":1,"3":-1}.get(parts[-1]) if len(parts)==3 and parts[0]=="rsd" else None
    if side is None: raise ValueError("Unknown SideVu side.")
    return xy[j]+side*np.array([-d[1],d[0]])/n*math.sqrt((r-H)*(r+H))

def measure_ab(p,a,b,*,source_crs=None):
    j,k=_resolve(p,a),_resolve(p,b)
    if p.modality==Modality.SIDEVU:
        h1,h2=_bottom(p,j),_bottom(p,k)
        if a.range_m<=h1 or b.range_m<=h2:
            raise ValueError("Select bottom echoes beyond recorded depth.")
        if j==k:
            dx=abs(math.sqrt((a.range_m-h1)*(a.range_m+h1))-math.sqrt((b.range_m-h2)*(b.range_m+h2)))
            method="Same ping; flat bottom; ground range difference"
        else:
            xy,valid,method=_local(p,j,source_crs)
            aa=_ground(p,j,a.range_m,xy,valid); bb=_ground(p,k,b.range_m,xy,valid)
            dx=float(np.linalg.norm(bb-aa))
            method+="; flat bottom; course-derived heading"
        return Measurement("AB ground distance",dx,dx,None,method)
    dz=abs(b.range_m-a.range_m)
    if j==k: dx=0.; method="Same ping"
    else:
        axis=next((a for a in p.trace_axes if a.kind==AxisKind.DISTANCE),None)
        if axis is not None and np.isfinite(axis.values[[j,k]]).all():
            dx=abs(float(axis.values[j])-float(axis.values[k]))*FACTORS[axis.unit]
            method="Unfolded profile distance axis"
        else:
            xy,valid,method=_local(p,j,source_crs)
            if not valid[k]: raise ValueError("Selected ping has no valid horizontal position.")
            dx=float(np.linalg.norm(xy[k]-xy[j]))
            method+="; endpoint chord"
    return Measurement("AB distance",math.hypot(dx,dz),dx,dz,method+"; acoustic vertical difference")
