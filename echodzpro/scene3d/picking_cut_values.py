"""Experimental, full-trace picking conversion for a future 3D display cut.

Not connected to the viewer. A consumer must store ``view_token`` with the
curtain snapshot and supply that same token here; recomputing it after a view
change cannot verify the identity of an older curtain.
"""
from dataclasses import dataclass
import hashlib
import json
import numpy as np

from echodzpro.domain import Modality
from echodzpro.domain.arrays import FrozenArray
from .geometry import SceneError


def view_token(profile, *, check=None):
    """Fingerprint the immutable source/view and geometry with bounded chunks."""
    check=check or (lambda: None)
    h=hashlib.sha256()
    def scalar(value):
        data=json.dumps(value,ensure_ascii=True,separators=(',',':'),default=str).encode()
        h.update(len(data).to_bytes(8,'big'));h.update(data)
    def array(value):
        a=np.asarray(value);scalar([a.dtype.str,a.shape])
        if not a.size:return
        with np.nditer(a,flags=['external_loop','buffered'],order='C',buffersize=65536) as chunks:
            for chunk in chunks:
                for start in range(0,chunk.size,65536):
                    check();h.update(chunk[start:start+65536].tobytes())
    scalar(['cut-view-v1',profile.source.sha256,profile.source.stream,str(profile.modality),profile.amplitude_unit])
    for value in (profile.amplitudes,profile.valid_mask,profile.record_ids):array(value)
    for axes in (profile.sample_axes,profile.trace_axes):
        scalar(len(axes))
        for axis in axes:
            scalar([str(axis.kind),axis.unit,axis.reference]);array(axis.values)
    c=profile.coordinates;scalar(c is not None)
    if c is not None:
        scalar([c.x_unit,c.y_unit,c.crs,c.z_unit,c.vertical_reference]);array(c.x);array(c.y)
        scalar(c.z is not None)
        if c.z is not None:array(c.z)
    p=profile.ping_depth;scalar(p is not None)
    if p is not None:
        for value in (p.start,p.end,p.counts,p.bottom):array(value)
    scalar([profile.companion_sha256,profile.navigation_sha256,profile.trace_header_sources,
            profile.segy_delays_ms,profile.segy_native_samples])
    headers=profile.trace_headers;scalar(headers is not None)
    if headers is not None:
        for start in range(0,len(headers),1024*1024):check();h.update(headers[start:start+1024*1024])
    check();return h.hexdigest()


@dataclass(frozen=True,slots=True)
class CutPicking:
    entry_id: str
    horizon_id: int
    view_token: str
    source_sha256: str
    source_stream: str
    reference: str
    catalog_revision: int
    horizon_revision: int
    conversion: tuple
    _z: FrozenArray
    _record_ids: FrozenArray

    @property
    def z(self):return self._z.values

    @property
    def record_ids(self):return self._record_ids.values


def prepare_cut_picking(entry,horizon_id,*,expected_entry_id,expected_view_token,
                        velocity_m_s=None,bottom_horizon_id=None,sediment_velocity_m_s=None,
                        radar_mode=None,zero_ns=None,offset_m=0.,delay_mode=None,
                        delay_provenance=None,surface_reference=None,surface_provenance=None,
                        max_work_bytes=128*1024*1024,check=None):
    """Return one native-relative Z per source-view trace, with NaN for gaps.

    It produces no clipped mesh and never interprets physical datum. GPR and
    sonar modes follow the same physical equations and range checks as their
    respective 3D horizons; airborne delay and surface modes follow its curtain.
    """
    from echodzpro.projects.model import Entry
    if not isinstance(entry,Entry) or entry.id!=expected_entry_id:
        raise SceneError('Entry identity does not match the curtain.')
    profile=entry.profile;catalog=entry.catalog;n=profile.shape[1]
    if catalog is None or catalog.profile is not profile:
        raise SceneError('A picking catalog for this exact profile view is required.')
    if type(max_work_bytes) is not int or max_work_bytes<4096 or n*128>max_work_bytes:
        raise SceneError('Picking conversion exceeds its working-memory budget.')
    if not isinstance(expected_view_token,str) or len(expected_view_token)!=64:
        raise SceneError('A curtain view token is required.')
    check=check or (lambda: None);check()
    token=view_token(profile,check=check)
    if token!=expected_view_token:
        raise SceneError('Picking view no longer matches the curtain snapshot.')
    try:
        horizon=catalog.get(horizon_id)
        values=np.asarray(catalog.project(horizon_id,profile)[0],dtype=np.float64)
    except (ValueError,TypeError,KeyError) as exc:raise SceneError('Picking is not compatible with the profile.') from exc
    if values.shape!=(n,) or np.isinf(values).any():raise SceneError('Invalid picking values.')
    if profile.coordinates is None:raise SceneError('The curtain has no navigation.')
    valid=np.isfinite(values)&np.asarray(profile.coordinates.horizontal_valid,dtype=bool)
    modality=profile.modality
    if modality is not Modality.SEISMICS and (bottom_horizon_id is not None or sediment_velocity_m_s is not None):
        raise SceneError('Two-velocity parameters require a seismic curtain.')
    if modality is not Modality.GPR and (radar_mode is not None or zero_ns is not None or offset_m!=0.):
        raise SceneError('GPR parameters do not apply to this curtain.')
    if modality is not Modality.AIRBORNE and any(x is not None for x in (delay_mode,delay_provenance,surface_reference,surface_provenance)):
        raise SceneError('Airborne timing parameters do not apply to this curtain.')
    if surface_reference is None and surface_provenance is not None:
        raise SceneError('Surface provenance requires a surface reference.')
    if modality is Modality.SEISMICS:
        if isinstance(velocity_m_s,bool) or not isinstance(velocity_m_s,(int,float)) or not np.isfinite(velocity_m_s) or velocity_m_s<=0:
            raise SceneError('A positive seismic velocity is required.')
        from .seismic_depth import validate_bottom,depth_ms
        bottom=None;bottom_revision=None
        if bottom_horizon_id is not None:
            try:
                bottom_revision=int(catalog.get(bottom_horizon_id).data_revision)
                bottom=catalog.project(bottom_horizon_id,profile)[0]
            except (ValueError,TypeError,KeyError) as exc:raise SceneError('Bottom horizon is incompatible.') from exc
        bottom=validate_bottom(bottom,sediment_velocity_m_s,n)
        depth=depth_ms(values,float(velocity_m_s),bottom_ms=bottom,sediment_velocity_m_s=sediment_velocity_m_s)
        reference='Seismic relative depth; not water level or vertical datum'
        conversion=(('velocity_m_s',float(velocity_m_s)),('bottom_horizon_id',bottom_horizon_id),
                    ('bottom_revision',bottom_revision),('sediment_velocity_m_s',sediment_velocity_m_s))
    elif modality in (Modality.TRADITIONAL,Modality.CLEARVU):
        g=profile.ping_depth
        if g is None:raise SceneError('Sonar per-ping range is required.')
        valid &= np.isfinite(g.start)&np.isfinite(g.end)&(g.counts>0)&(values>=g.start)&(values<=g.end)
        depth=values.copy();reference='Sonar acoustic range; not verified physical depth or vertical datum'
        conversion=()
    elif modality is Modality.GPR:
        if isinstance(velocity_m_s,bool) or not isinstance(velocity_m_s,(int,float)) or not np.isfinite(velocity_m_s) or not 0<velocity_m_s<=3e8:
            raise SceneError('A finite positive radar velocity is required.')
        if radar_mode=='instrument_relative':
            if zero_ns is not None or offset_m!=0:raise SceneError('Instrument-relative mode requires unknown zero and zero antenna offset.')
            depth=np.where(values>=0,values*float(velocity_m_s)*.5e-9,np.nan)
            reference='GPR instrumental equivalent distance; not physical depth or vertical datum'
        elif radar_mode=='physical':
            if zero_ns is None:raise SceneError('GPR physical mode requires an explicit time zero.')
            from echodzpro.ui.radar_display import RadarDisplay
            try:depth=RadarDisplay(zero_ns=zero_ns,velocity=velocity_m_s*1e-9,offset_m=offset_m).depth(values)
            except (ValueError,TypeError) as exc:raise SceneError('Invalid GPR conversion parameters.') from exc
            reference='GPR estimated depth relative to time zero; not an absolute vertical datum'
        else:raise SceneError('Choose a validated GPR mode.')
        conversion=(('radar_mode',radar_mode),('velocity_m_s',float(velocity_m_s)),
                    ('zero_ns',zero_ns),('offset_m',offset_m))
    elif modality is Modality.AIRBORNE:
        if isinstance(velocity_m_s,bool) or not isinstance(velocity_m_s,(int,float)) or not np.isfinite(velocity_m_s) or not 0<velocity_m_s<=3e8:
            raise SceneError('A finite positive airborne velocity is required.')
        if delay_mode not in ('stored_axis','add_header_delay') or not isinstance(delay_provenance,str) or not delay_provenance.strip():
            raise SceneError('Explicit delay interpretation and provenance are required.')
        shifted=values.copy()
        if delay_mode=='add_header_delay':
            if not profile.trace_headers or len(profile.trace_headers)!=n*154:raise SceneError('Per-trace delay headers are unavailable.')
            from echodzpro.readers.radar_reflex import trace_geometry
            headers=np.frombuffer(profile.trace_headers,dtype=np.uint8).reshape(-1,154)
            delays=np.asarray(trace_geometry(headers)['delay_ns'],dtype=float)
            if not np.isfinite(delays).all():raise SceneError('Nonfinite per-trace delays are unsupported.')
        else:delays=None
        if surface_reference is not None:
            if surface_reference is not entry.surface_reference or not isinstance(surface_provenance,str) or not surface_provenance.strip():
                raise SceneError('The exact entry surface reference and provenance are required.')
            from .airborne_surface import aligned_surface_times
            surface=aligned_surface_times(profile,surface_reference,check=check,max_bytes=max_work_bytes)
            valid &= np.isfinite(surface);shifted-=surface
            surface_hash=hashlib.sha256(np.asarray(surface,dtype='<f8').tobytes()).hexdigest()
            reference='Airborne surface-relative equivalent distance; not elevation or topographic correction'
        else:
            if delays is not None:shifted+=delays
            surface_hash=None
            reference='Airborne signed instrumental equivalent distance; not physical depth or vertical datum'
        depth=shifted*float(velocity_m_s)*.5e-9
        conversion=(('velocity_m_s',float(velocity_m_s)),('delay_mode',delay_mode),
                    ('delay_provenance',delay_provenance.strip()),('surface_sha256',surface_hash),
                    ('surface_provenance',surface_provenance))
    else:raise SceneError('This modality has no validated 3D picking conversion.')
    check();depth=np.asarray(depth,dtype=float)
    if depth.shape!=(n,) or np.isinf(depth).any():raise SceneError('Picking conversion is invalid or overflowed.')
    z=np.where(valid & np.isfinite(depth),-depth,np.nan)
    if not np.isfinite(z).any():raise SceneError('Picking has no usable values in this view.')
    # FrozenArray snapshots prevent consumers from mutating catalog/profile data.
    return CutPicking(entry.id,int(horizon_id),token,profile.source.sha256,profile.source.stream,reference,
                      int(catalog.revision),int(horizon.data_revision),conversion,
                      FrozenArray(z,ndim=1,kinds='f'),FrozenArray(profile.record_ids,ndim=1,kinds='iu'))
