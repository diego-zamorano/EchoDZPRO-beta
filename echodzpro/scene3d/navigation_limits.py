"""Bound interactive camera motion using the currently visible scene."""


def clamp_camera(camera, bounds):
    """Constrain orbit, pan and zoom without changing the scene geometry.

    The lower visible bound is a *display* limit, not a datum or an inferred
    geological surface. Invalid or empty bounds leave the camera unchanged.
    """
    import math
    import numpy as np
    if bounds is None or len(bounds)!=6 or not all(math.isfinite(v) for v in bounds):return False
    if any(bounds[i]>bounds[i+1] for i in (0,2,4)):return False
    extent=np.array([bounds[i+1]-bounds[i] for i in (0,2,4)],dtype=float)
    diagonal=float(np.linalg.norm(extent))
    if not math.isfinite(diagonal) or diagonal<=0:return False
    position=np.asarray(camera.GetPosition(),dtype=float)
    focal=np.asarray(camera.GetFocalPoint(),dtype=float)
    if not np.isfinite(position).all() or not np.isfinite(focal).all():return False
    old_position=position.copy();old_focal=focal.copy()
    lower=np.array(bounds[::2],dtype=float);upper=np.array(bounds[1::2],dtype=float)
    margin=max(2*diagonal,1.)
    limited=np.clip(focal,lower-margin,upper+margin)
    position+=limited-focal;focal=limited
    vector=position-focal;distance=float(np.linalg.norm(vector))
    if not math.isfinite(distance):return False
    if distance<=1e-15:vector=np.array([1.,0.,0.]);distance=1.
    horizontal=math.hypot(float(vector[0]),float(vector[1]))
    azimuth=math.atan2(float(vector[1]),float(vector[0])) if horizontal>1e-15 else 0.
    elevation=max(0.,min(math.radians(89.9),math.atan2(float(vector[2]),horizontal)))
    distance=max(diagonal*1e-4,min(diagonal*100.,distance))
    vector=distance*np.array([math.cos(elevation)*math.cos(azimuth),
                              math.cos(elevation)*math.sin(azimuth),math.sin(elevation)])
    position=focal+vector
    # Translate camera and target together if interaction goes beneath the
    # lowest displayed object; this is not a bathymetric constraint.
    if position[2]<lower[2]:
        shift=lower[2]-position[2];position[2]+=shift;focal[2]+=shift
    angle=max(.05,min(110.,float(camera.GetViewAngle())))
    parallel=max(diagonal*1e-4,min(diagonal*100.,float(camera.GetParallelScale())))
    changed=(not np.allclose(position,old_position,rtol=1e-12,atol=1e-10) or
             not np.allclose(focal,old_focal,rtol=1e-12,atol=1e-10) or
             angle!=camera.GetViewAngle() or parallel!=camera.GetParallelScale())
    if changed:
        camera.SetFocalPoint(*focal);camera.SetPosition(*position)
        camera.SetViewAngle(angle);camera.SetParallelScale(parallel)
        camera.OrthogonalizeViewUp()
    return bool(changed)


def install_limits(interactor, renderer, render_window, *, is_alive=lambda:True):
    """Apply limits to trackball interaction and return an explicit hook."""
    style=interactor.GetInteractorStyle()
    def enforce(*_):
        if not is_alive():return False
        changed=clamp_camera(renderer.GetActiveCamera(),renderer.ComputeVisiblePropBounds())
        if changed:
            renderer.ResetCameraClippingRange();render_window.Render()
        return changed
    observers=(style.AddObserver('InteractionEvent',enforce),style.AddObserver('EndInteractionEvent',enforce))
    def detach():
        for observer in observers:style.RemoveObserver(observer)
    enforce.detach=detach
    return enforce
