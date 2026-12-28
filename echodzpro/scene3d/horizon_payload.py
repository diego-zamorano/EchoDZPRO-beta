"""Bounded JSON-safe seismic horizon geometry."""
import json
import numpy as np
from .geometry import SceneError
from .horizons import seismic_horizon


def prepare_horizon(catalog,horizon_id,track,*,velocity_m_s,reference_z_m,vertical_reference,
                    max_vertices=50000,max_bytes=4*1024*1024,check=None,bottom_ms=None,sediment_velocity_m_s=None,bottom_horizon_id=None):
    if type(max_vertices) is not int or not 1<=max_vertices<=50000 or type(max_bytes) is not int or not 1024<=max_bytes<=16*1024*1024:
        raise SceneError('Invalid horizon transfer budget.')
    line=seismic_horizon(catalog,horizon_id,track,velocity_m_s=velocity_m_s,
                         reference_z_m=reference_z_m,vertical_reference=vertical_reference,check=check,
                         bottom_ms=bottom_ms,sediment_velocity_m_s=sediment_velocity_m_s)
    arrays=[]; segments=[]; offset=0
    for start,end in line.segments:
        segment=line.vertices[start:end]
        if not np.isfinite(segment).all(): raise SceneError('Horizon segments contain invalid points.')
        arrays.append(segment); segments.append([offset,offset+len(segment)]); offset+=len(segment)
    if not offset: raise SceneError('Horizon has no valid points.')
    if offset>max_vertices: raise SceneError('Horizon vertex budget exceeded.')
    result={'name':line.name,'color':line.color,'vertices':np.concatenate(arrays).tolist(),
            'segments':segments,'vertical_reference':line.vertical_reference,
            'velocity_m_s':float(velocity_m_s),'reference_z_m':float(reference_z_m),
            'horizon_id':int(horizon_id)}
    if bottom_ms is not None:
        if type(bottom_horizon_id) is not int or bottom_horizon_id<1:raise SceneError('A bottom horizon identifier is required.')
        result.update(sediment_velocity_m_s=float(sediment_velocity_m_s),bottom_horizon_id=bottom_horizon_id)
    if len(json.dumps(result,allow_nan=False,separators=(',',':')).encode())>max_bytes:
        raise SceneError('Horizon transfer budget exceeded.')
    if check: check()
    return result
