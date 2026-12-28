"""Project seismic picks into a documented relative or absolute 3D frame."""
from dataclasses import dataclass
import numpy as np
from echodzpro.domain.profile import Modality
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class HorizonLine:
    name: str
    color: str
    vertices: np.ndarray
    segments: tuple
    vertical_reference: str


def seismic_horizon(catalog, horizon_id, track, *, velocity_m_s, reference_z_m,
                    vertical_reference, check=None,bottom_ms=None,sediment_velocity_m_s=None):
    """Project canonical seismic TWT ms using the selected velocity model.

    Zero-time elevation and datum are explicitly supplied; no water level or
    datum conversion is inferred. Positions omitted from a decimated navigation
    track are checked for valid picks, valid GPS and, for two layers, a valid
    bottom pick before joining ends. No gap is interpolated.
    """
    profile=catalog.profile
    if profile.modality is not Modality.SEISMICS or profile.source != track.source:
        raise SceneError('Horizon and seismic track must have the same source.')
    if (not isinstance(vertical_reference,str) or not vertical_reference.strip()
            or not np.isfinite(velocity_m_s) or velocity_m_s<=0 or not np.isfinite(reference_z_m)):
        raise SceneError('Explicit vertical reference, height and positive velocity are required.')
    positions=np.asarray(track.positions)
    points=np.asarray(track.points,dtype=float)
    if (positions.ndim!=1 or positions.dtype.kind not in 'iu' or len(positions)!=len(points)
            or points.shape!=(len(positions),3) or np.any(positions<0)
            or np.any(positions>=profile.shape[1]) or np.any(np.diff(positions)<=0)):
        raise SceneError('Invalid track positions.')
    check=check or (lambda:None)
    from .seismic_depth import validate_bottom,depth_ms
    bottom=validate_bottom(bottom_ms,sediment_velocity_m_s,profile.shape[1])
    values=np.asarray(catalog.project(horizon_id)[0],dtype=float)
    if values.shape!=(profile.shape[1],): raise SceneError('Invalid horizon values.')
    valid=np.isfinite(values)&(values>=0)
    if bottom is not None:valid &= np.isfinite(bottom)&(bottom>=0)
    if profile.coordinates is not None: valid &= profile.coordinates.horizontal_valid
    else: raise SceneError('Navigation coordinates are required.')
    picked=valid[positions]&np.isfinite(points[:,:2]).all(axis=1)
    depth=depth_ms(values[positions],velocity_m_s,bottom_ms=None if bottom is None else bottom[positions],
                   sediment_velocity_m_s=sediment_velocity_m_s)
    vertices=np.column_stack((points[:,:2],reference_z_m-depth))
    vertices[~picked]=np.nan
    runs=[]
    for start,end in track.segments:
        if not 0<=start<end<=len(positions): raise SceneError('Invalid navigation segments.')
        active=None
        for j in range(start,end):
            check()
            if not picked[j]:
                if active is not None: runs.append((active,j)); active=None
                continue
            if active is None: active=j
            if j+1<end and picked[j+1] and not valid[positions[j]:positions[j+1]+1].all():
                runs.append((active,j+1)); active=None
        if active is not None: runs.append((active,end))
    vertices.setflags(write=False)
    h=catalog.get(horizon_id)
    return HorizonLine(h.name,h.color,vertices,tuple(runs),vertical_reference.strip())
