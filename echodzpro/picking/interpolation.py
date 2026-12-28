"""Anchor-preserving, support-aware picking interpolation choices."""
import numpy as np
from scipy.interpolate import PchipInterpolator, CubicSpline
from scipy.ndimage import gaussian_filter1d
from .catalog import Pick, Provenance
from echodzpro.domain import Modality

MODES=('Linear','Smooth','Smoother')

def guide(positions,knots,values,mode):
    if mode not in MODES:raise ValueError('Invalid interpolation mode.')
    positions=np.asarray(positions,dtype=float);knots=np.asarray(knots,dtype=float)
    values=np.asarray(values,dtype=float)
    if mode=='Linear' or len(knots)<3:return np.interp(positions,knots,values)
    if mode=='Smooth':return PchipInterpolator(knots,values,extrapolate=False)(positions)
    out=CubicSpline(knots,values,bc_type='natural',extrapolate=False)(positions)
    # Keep each interval within its two measured anchors, avoiding invented extrema.
    segment=np.clip(np.searchsorted(knots,positions,side='right')-1,0,len(knots)-2)
    return np.clip(out,np.minimum(values[segment],values[segment+1]),
                   np.maximum(values[segment],values[segment+1]))

def smooth_smart(profile,updates,anchors,mode,check=None):
    if mode not in MODES:raise ValueError('Invalid interpolation mode.')
    updates=tuple(updates)
    if mode=='Linear' or len(updates)<3:return updates
    from . import rsd, unified
    timed=profile.modality in (Modality.SEISMICS,Modality.GPR,Modality.AIRBORNE)
    axis=unified.axis(profile) if timed else None
    mask=profile.valid_mask
    anchors={int(j) for j,_ in anchors}
    out=list(updates)
    j=0
    while j<len(updates):
        if check:check()
        if updates[j][1] is None:j+=1;continue
        end=j+1
        while end<len(updates) and updates[end][1] is not None:
            previous=profile.position_of(updates[end-1][0]);current=profile.position_of(updates[end][0])
            if current != previous+1:break
            if profile.modality in (Modality.GPR,Modality.AIRBORNE) and profile.record_ids[current]-profile.record_ids[previous]!=1:break
            end+=1
        values=np.array([updates[k][1].value for k in range(j,end)],dtype=float)
        if len(values)>=3:
            filtered=gaussian_filter1d(values,1.25 if mode=='Smooth' else 3.,mode='nearest')
            knot=np.array([k-j for k in range(j,end) if profile.position_of(updates[k][0]) in anchors],dtype=int)
            if len(knot):filtered+=np.interp(np.arange(len(values)),knot,values[knot]-filtered[knot])
            for offset,value in enumerate(filtered):
                i=j+offset;key,old=updates[i];pos=profile.position_of(key)
                if pos in anchors:continue
                supported=(unified._supported(axis,mask,pos,value,signed_time=unified.signed_time_allowed(profile))
                           if timed else rsd._supported(profile,pos,value))
                if supported:out[i]=(key,Pick.for_profile(profile,float(value),Provenance.SMART))
        j=end
    return tuple(out)
