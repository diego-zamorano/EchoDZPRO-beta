"""Display colours and edge style for a validated terrain mesh."""
import numpy as np
from .geometry import SceneError

def elevation_rgba(terrain):
    z=np.asarray(terrain.vertices,dtype=float)[:,2];finite=np.isfinite(z)
    if not finite.any():raise SceneError('Terrain has no valid elevations.')
    lo,hi=np.percentile(z[finite],[2.,98.]);span=float(hi-lo)
    t=np.zeros_like(z);t[finite]=np.clip((z[finite]-lo)/span,0,1) if span>0 else .5
    colors=np.zeros((len(z),4),dtype=np.uint8)
    # Neutral-to-natural tones; this is a display stretch, not a measurement.
    points=np.array([0.,.25,.5,.75,1.]);palette=np.array([[29,83,66],[76,124,67],[168,161,104],[157,126,94],[244,242,230]])
    for i in range(3):colors[finite,i]=np.rint(np.interp(t[finite],points,palette[:,i])).astype('u1')
    colors[finite,3]=255
    return colors

def apply_wireframe(actors,enabled):
    for actor in (actors.textured,actors.neutral):
        if actor is None:continue
        prop=actor.GetProperty()
        if enabled:
            prop.SetRepresentationToWireframe();prop.SetLineWidth(1.)
        else:prop.SetRepresentationToSurface()
