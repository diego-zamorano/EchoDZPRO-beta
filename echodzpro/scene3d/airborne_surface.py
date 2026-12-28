"""Align an explicitly supplied airborne surface reference to native traces."""
import numpy as np
from echodzpro.airborne_surface import SurfaceReference
from .geometry import SceneError


def aligned_surface_times(profile,reference,*,check=None,max_bytes=64*1024**2):
    if not isinstance(reference,SurfaceReference):raise SceneError('An explicit surface reference is required.')
    n=profile.shape[1]
    if n*32>max_bytes or len(reference.trace_keys)!=n:
        raise SceneError('Surface reference does not match the profile or exceeds the memory budget.')
    check=check or (lambda:None);check();out=np.full(n,np.nan);seen=np.zeros(n,dtype=bool)
    for j,key in enumerate(reference.trace_keys):
        if j%4096==0:check()
        index=profile.position_of(key)
        if index is None or seen[index]:raise SceneError('Surface reference contains incompatible trace identities.')
        out[index]=reference.surface_ns[j];seen[index]=True
    if not seen.all():raise SceneError('Surface reference does not identify every trace.')
    out.setflags(write=False);check();return out
