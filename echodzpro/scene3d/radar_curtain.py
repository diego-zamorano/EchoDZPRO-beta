"""Prepare a ground-radar curtain with an explicitly chosen wave velocity."""
from types import SimpleNamespace
import numpy as np

from echodzpro.domain.profile import Modality
from .geometry import SceneError
from .seismic_curtain import seismic_curtain
from .curtains import Curtain


def gpr_curtain(profile, track, *, velocity_m_s, reference_z_m,
                vertical_reference, zero_ns, offset_m, **limits):
    """Display-only constant-velocity GPR conversion; no datum is inferred.

    Uses the existing gap-preserving TWT geometry. Airborne traces are not
    accepted: their per-trace delays and surface references require a distinct
    validated model and must never silently be treated as a common TWT axis.
    """
    if profile.modality is not Modality.GPR:
        raise SceneError('Only ground radar with a common TWT axis is supported.')
    if (zero_ns is None or offset_m is None or isinstance(zero_ns,bool) or isinstance(offset_m,bool)
            or not np.isfinite([zero_ns,offset_m]).all() or offset_m<0):
        raise SceneError('An explicit finite time zero and nonnegative antenna separation are required.')
    from echodzpro.domain import Axis, AxisKind
    axes=[a for a in profile.sample_axes if a.kind == AxisKind.TWO_WAY_TIME]
    if len(axes)!=1:
        raise SceneError('An explicit two-way travel-time axis is required.')
    axis=axes[0]
    factor={'s':1e9,'ms':1e6,'us':1e3,'ns':1.}[axis.unit]
    corrected=Axis('two_way_time',np.asarray(axis.values)*factor-zero_ns,'ns')
    proxy=SimpleNamespace(modality=Modality.SEISMICS, source=profile.source,
        sample_axes=[corrected], shape=profile.shape,
        amplitudes=profile.amplitudes, valid_mask=profile.valid_mask,
        coordinates=profile.coordinates)
    curtain=seismic_curtain(proxy,track,velocity_m_s=velocity_m_s,
                           reference_z_m=reference_z_m,
                           vertical_reference=vertical_reference,**limits)
    if not offset_m:
        return curtain
    vertices=curtain.vertices.copy()
    path=2*(reference_z_m-vertices[:,2])
    valid=np.isfinite(path)&(path>=offset_m)
    depth=np.full(len(path),np.nan)
    depth[valid]=.5*np.sqrt(path[valid]-offset_m)*np.sqrt(path[valid]+offset_m)
    vertices[:,2]=reference_z_m-depth
    faces=curtain.faces[np.all(valid[curtain.faces],axis=1)].copy()
    vertices.setflags(write=False); faces.setflags(write=False)
    return Curtain(vertices,faces,curtain.amplitudes,curtain.vertical_reference,curtain.trace_indices)


def airborne_curtain(profile, track, *, velocity_m_s, reference_z_m,
                     vertical_reference, delay_mode, delay_provenance,surface_ns=None, **limits):
    """Build an airborne preview using an explicit interpretation of delay.

    ``delay_mode`` is ``stored_axis`` or ``add_header_delay``. The latter
    assumes the ReflexW per-trace delay is added to stored sample TWT; this is
    a user-specified interpretation, not inferred topographic correction.
    A documented provenance is mandatory. No source data are modified.
    """
    if profile.modality is not Modality.AIRBORNE:
        raise SceneError('An airborne radar profile is required.')
    if delay_mode not in ('stored_axis','add_header_delay') or not isinstance(delay_provenance,str) or not delay_provenance.strip():
        raise SceneError('Explicit delay interpretation and provenance are required.')
    proxy=SimpleNamespace(modality=Modality.SEISMICS,source=profile.source,
        sample_axes=profile.sample_axes,shape=profile.shape,amplitudes=profile.amplitudes,
        valid_mask=profile.valid_mask,coordinates=profile.coordinates)
    curtain=seismic_curtain(proxy,track,velocity_m_s=velocity_m_s,reference_z_m=reference_z_m,
                           vertical_reference=vertical_reference,allow_signed_time=True,**limits)
    if surface_ns is None and delay_mode=='stored_axis':
        return Curtain(curtain.vertices,curtain.faces,curtain.amplitudes,
                       curtain.vertical_reference+'; stored TWT axis; '+delay_provenance.strip(),curtain.trace_indices)
    delays=None
    if delay_mode=='add_header_delay':
        if not profile.trace_headers or len(profile.trace_headers)!=profile.shape[1]*154:
            raise SceneError('Per-trace ReflexW delay headers are unavailable.')
        from echodzpro.readers.radar_reflex import trace_geometry
        headers=np.frombuffer(profile.trace_headers,dtype=np.uint8).reshape(-1,154)
        delays=trace_geometry(headers)['delay_ns']
        if not np.isfinite(delays).all():
            raise SceneError('Nonfinite per-trace radar delays are unsupported.')
    axis=next(a for a in profile.sample_axes if str(a.kind)=='two_way_time')
    times=np.asarray(axis.values,dtype=float)*{'s':1e9,'ms':1e6,'us':1e3,'ns':1}[axis.unit]
    if not np.isfinite(times).all():
        raise SceneError('Missing sample times require an explicit mask.')
    budget=limits.get('max_vertices',500_000)
    ns,nt=profile.shape[0],len(track.positions)
    nr=min(ns,max(2,int(np.sqrt(budget*ns/nt))))
    nc=min(nt,max(2,budget//nr))
    if nr*nc>budget: nr=budget//nc
    columns=np.linspace(0,nt-1,nc,dtype=np.int64)
    selected=np.asarray(track.positions)[columns]
    vertices=curtain.vertices.copy()
    faces=curtain.faces
    if surface_ns is None:
        vertices[:,2]-=np.tile(delays[selected],nr)*1e-9*velocity_m_s/2
    else:
        surface=np.asarray(surface_ns,dtype=float)
        if surface.shape!=(profile.shape[1],) or np.isinf(surface).any():
            raise SceneError('Surface times must contain one finite or missing value per trace.')
        # Both stored samples and their stored-axis picks receive the same
        # header delay, so it cancels in the relative difference.
        vertices[:,2]+=np.tile(surface[selected],nr)*1e-9*velocity_m_s/2
        check=limits.get('check') or (lambda:None);check()
        invalid=~np.isfinite(surface);prefix=np.r_[0,np.cumsum(invalid,dtype=np.int64)];check()
        connected=(prefix[selected[1:]+1]-prefix[selected[:-1]])==0
        cols=faces%nc;left=cols.min(axis=1);right=cols.max(axis=1)
        allowed=(right==left+1)&connected[np.minimum(left,len(connected)-1)]
        faces=faces[allowed & np.isfinite(vertices[faces]).all(axis=(1,2))].copy()
        faces.setflags(write=False)
    vertices.setflags(write=False)
    detail=('surface-relative stored-axis time; no elevation or topographic correction' if surface_ns is not None else
            'explicit per-trace ReflexW delay')
    return Curtain(vertices,faces,curtain.amplitudes,curtain.vertical_reference+'; '+detail+'; '+delay_provenance.strip(),curtain.trace_indices)
