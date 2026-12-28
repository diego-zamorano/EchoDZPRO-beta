"""Project GPR and sonar picks without assuming an absolute vertical datum."""
from types import SimpleNamespace
import json
import numpy as np
from echodzpro.domain.profile import Modality
from echodzpro.ui.radar_display import RadarDisplay
from .geometry import SceneError
from .horizons import seismic_horizon


def prepare_multimodal_horizon(catalog, horizon_id, track, *, reference_z_m,
                              vertical_reference, velocity_m_ns=None, zero_ns=None,
                              offset_m=0., mode='physical', max_vertices=50000, max_bytes=4*1024**2, check=None):
    """Return JSON-safe picks in an explicitly declared relative metric frame.

    GPR uses the same bistatic depth equation as RadarDisplay and requires a
    confirmed time zero. Sonar picks are acoustic range, not verified physical
    depth; each value must fall within that ping's native range. Missing picks,
    navigation, and unsupported ranges break lines, including between sampled
    navigation vertices. No interpolation or source modification is performed.
    """
    p=catalog.profile
    if p.source != track.source or p.modality not in (Modality.GPR,Modality.TRADITIONAL,Modality.CLEARVU):
        raise SceneError('A matching GPR, Traditional or ClearVu profile is required.')
    if type(max_vertices) is not int or not 1<=max_vertices<=50000 or type(max_bytes) is not int or not 1024<=max_bytes<=16*1024**2:
        raise SceneError('Invalid horizon resource budget.')
    values=np.asarray(catalog.project(horizon_id)[0],dtype=float)
    if p.modality is Modality.GPR:
        if mode=='instrument_relative':
            if zero_ns is not None or offset_m!=0 or velocity_m_ns is None or not np.isfinite(velocity_m_ns) or not 0<velocity_m_ns<=.3:
                raise SceneError('Instrument-relative mode requires unknown zero, zero offset and explicit velocity.')
            depth=np.where(values>=0,values*velocity_m_ns/2,np.nan)
            quantity='Instrument-relative equivalent distance, not physical depth'
        elif mode!='physical':
            raise SceneError('Invalid GPR horizon mode.')
        elif velocity_m_ns is None or zero_ns is None:
            raise SceneError('GPR velocity and time zero must be explicit.')
        else:
            try: depth=RadarDisplay(zero_ns=zero_ns,velocity=velocity_m_ns,offset_m=offset_m).depth(values)
            except (ValueError,TypeError) as exc: raise SceneError(str(exc)) from exc
            quantity='GPR estimated depth relative to explicit time zero'
    else:
        if p.ping_depth is None: raise SceneError('Sonar per-ping range is required.')
        g=p.ping_depth
        valid=np.isfinite(g.start)&np.isfinite(g.end)&(values>=g.start)&(values<=g.end)&(g.counts>0)
        depth=np.where(valid,values,np.nan)
        quantity='Sonar acoustic range, not verified physical depth'
    proxy=SimpleNamespace(source=p.source,modality=Modality.SEISMICS,shape=p.shape,coordinates=p.coordinates)
    wrapped=SimpleNamespace(profile=proxy,project=lambda _: (depth*2000.,None,None),get=catalog.get)
    line=seismic_horizon(wrapped,horizon_id,track,velocity_m_s=1.,reference_z_m=reference_z_m,
                         vertical_reference=vertical_reference,check=check)
    arrays=[]; segments=[]; n=0
    for start,end in line.segments:
        chunk=line.vertices[start:end]; arrays.append(chunk); segments.append([n,n+len(chunk)]); n+=len(chunk)
    if not n or n>max_vertices: raise SceneError('No valid horizon points or vertex budget exceeded.')
    result=dict(name=line.name,color=line.color,horizon_id=int(horizon_id),vertices=np.concatenate(arrays).tolist(),
                segments=segments,vertical_reference=line.vertical_reference,reference_z_m=float(reference_z_m),
                modality=str(p.modality),vertical_quantity=quantity)
    if len(json.dumps(result,allow_nan=False,separators=(',',':')).encode())>max_bytes:
        raise SceneError('Horizon transfer budget exceeded.')
    if check: check()
    return result
