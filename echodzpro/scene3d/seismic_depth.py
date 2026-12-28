"""Explicit, trace-local seismic two-way-time depth conversion."""
import numpy as np
from .geometry import SceneError


def validate_bottom(bottom_ms,sediment_velocity_m_s,n):
    if bottom_ms is None and sediment_velocity_m_s is None:return None
    if bottom_ms is None or sediment_velocity_m_s is None:
        raise SceneError('Two-velocity conversion requires both bottom picks and sediment velocity.')
    if (isinstance(sediment_velocity_m_s,bool) or not np.isfinite(sediment_velocity_m_s)
            or sediment_velocity_m_s<=0):
        raise SceneError('A positive sediment velocity is required.')
    bottom=np.asarray(bottom_ms,dtype=float)
    if bottom.shape!=(n,):raise SceneError('Bottom picking must contain one value per source trace.')
    return bottom


def depth_ms(time_ms,water_velocity_m_s,*,bottom_ms=None,sediment_velocity_m_s=None):
    """Depth relative to zero time, with missing or negative inputs kept blank."""
    t=np.asarray(time_ms,dtype=float)
    if bottom_ms is None:return np.where(np.isfinite(t)&(t>=0),t*water_velocity_m_s/2000.,np.nan)
    b=np.asarray(bottom_ms,dtype=float)
    return np.where(np.isfinite(t)&(t>=0)&np.isfinite(b)&(b>=0),
        (np.minimum(t,b)*water_velocity_m_s+np.maximum(0,t-b)*sediment_velocity_m_s)/2000.,np.nan)
