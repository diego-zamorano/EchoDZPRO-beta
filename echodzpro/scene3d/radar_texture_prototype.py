"""Experimental radar textures on an unchanged, explicitly referenced mesh.

This module is not connected to the 3D UI or its project/archive protocol.
It rejects nonlinear or irregular time axes rather than misplacing samples.
"""
from dataclasses import dataclass

import numpy as np

from echodzpro.domain import AxisKind, Modality
from .geometry import SceneError
from .radar_curtain import airborne_curtain, gpr_curtain
from .texture_payload import prepare_texture


@dataclass(frozen=True, slots=True)
class RadarTexturePrototype:
    curtain: object
    vertex_ids: np.ndarray
    texture: dict
    colors: np.ndarray
    levels: tuple[float, float]
    note: str


def _regular_time_axis(profile):
    axes = [axis for axis in profile.sample_axes if axis.kind == AxisKind.TWO_WAY_TIME]
    if len(axes) != 1:
        raise SceneError('One explicit radar time axis is required.')
    times = np.asarray(axes[0].values, dtype=np.float64)
    if times.shape != (profile.shape[0],) or len(times) < 2 or not np.isfinite(times).all():
        raise SceneError('Radar time axis must be finite and complete.')
    steps = np.diff(times)
    # UV interpolation is affine in sample index. A nonuniform axis would
    # therefore move events vertically within a coarse mesh cell.
    magnitude=max(abs(float(steps[0])),float(np.max(np.abs(times))))
    with np.errstate(over='ignore',invalid='ignore'):
        spacing=abs(float(np.spacing(magnitude)))
    if not np.isfinite(spacing):
        spacing=abs(magnitude-float(np.nextafter(magnitude,0.)))
    tolerance=max(abs(float(steps[0]))*1e-9,spacing*8)
    if steps[0] <= 0 or not np.all(np.abs(steps - steps[0]) <= tolerance):
        raise SceneError('A uniform increasing radar time axis is required for texture coordinates.')
    return float(steps[0]) * {'s':1e9, 'ms':1e6, 'us':1e3, 'ns':1.}[axes[0].unit]


def _require_affine_trace_shifts(curtain, shifts_ns, sample_interval_ns, check):
    """Reject a reduced cell whose interior trace shifts are not affine.

    UV interpolation inside a face only knows its endpoint geometry. If the
    real per-trace delay or surface deviates between those endpoints, painting
    an interior trace there would otherwise imply the wrong vertical position.
    """
    shifts=np.asarray(shifts_ns,dtype=np.float64)
    traces=np.asarray(curtain.trace_indices,dtype=np.int64)
    edges=np.sort(traces[curtain.faces],axis=1)[:,[0,-1]]
    for left,right in np.unique(edges,axis=0):
        check();left=int(left);right=int(right)
        if right<=left+1:continue
        values=shifts[left:right+1]
        if not np.isfinite(values).all():
            raise SceneError('Missing radar trace shifts cannot be spanned by a textured cell.')
        linear=np.linspace(values[0],values[-1],len(values))
        numeric=np.finfo(float).eps * max(1.,float(np.max(np.abs(values)))) * 8
        tolerance=max(abs(sample_interval_ns)*1e-7,numeric)
        if np.max(np.abs(values-linear))>tolerance:
            raise SceneError('Per-trace delay or surface is non-affine inside a reduced radar cell; texture not validated.')


def _texture_scale(profile):
    ns, nt = profile.shape
    rows = np.linspace(0, ns - 1, min(ns, 1000), dtype=np.int64)
    cols = np.linspace(0, nt - 1, min(nt, 1000), dtype=np.int64)
    values = np.asarray(profile.amplitudes[np.ix_(rows, cols)], dtype=np.float64)
    valid = np.asarray(profile.valid_mask[np.ix_(rows, cols)], dtype=bool)
    finite = np.abs(values[valid & np.isfinite(values)])
    if not finite.size:
        raise SceneError('No valid radar amplitudes are available.')
    scale = float(np.percentile(finite, 99.))
    if not np.isfinite(scale) or scale <= 0:
        nonzero = finite[finite > 0]
        scale = float(np.max(nonzero)) if nonzero.size else 1.
    return scale


def prepare_radar_texture(profile, track, *, velocity_m_s, colors, levels,
                          mode, zero_ns=None, offset_m=0., delay_mode=None,
                          delay_provenance=None, surface_ns=None, surface_provenance=None,
                          max_vertices=10000, max_pixels=120000, check=None):
    """Prepare display-only texture using the existing radar geometry.

    ``mode`` is ``instrument_relative`` or ``physical`` for GPR, and
    ``airborne`` for airborne data. An airborne delay must be an explicit
    operator interpretation. No elevation, datum or correction is inferred.
    User-supplied colors and levels are passed through rather than replaced.
    """
    check = check or (lambda: None)
    if isinstance(velocity_m_s,(bool,np.bool_)) or not np.isfinite(velocity_m_s) or velocity_m_s<=0:
        raise SceneError('A finite positive radar velocity is required.')
    if isinstance(offset_m,(bool,np.bool_)) or not np.isfinite(offset_m) or offset_m<0:
        raise SceneError('A finite nonnegative antenna separation is required.')
    sample_interval_ns=_regular_time_axis(profile)
    lut = np.asarray(colors)
    bounds = np.asarray(levels, dtype=float)
    if (lut.dtype != np.uint8 or lut.ndim != 2 or lut.shape[1] != 3 or
            not 2 <= len(lut) <= 4096 or bounds.shape != (2,) or
            not np.isfinite(bounds).all() or bounds[0] >= bounds[1]):
        raise SceneError('An explicit uint8 RGB palette and increasing display levels are required.')
    if profile.modality is Modality.GPR:
        if mode == 'instrument_relative':
            if zero_ns is not None or offset_m != 0:
                raise SceneError('Instrument-relative GPR requires unknown time zero and zero offset.')
            zero = 0.
            reference = 'Instrument-relative equivalent distance; not physical depth or vertical datum'
        elif mode == 'physical':
            if zero_ns is None:
                raise SceneError('Physical GPR requires an explicit time zero.')
            zero = zero_ns
            reference = 'Relative GPR depth from explicit time zero; not an absolute vertical datum'
        else:
            raise SceneError('Choose a documented GPR reference mode.')
        if offset_m != 0:
            raise SceneError('Nonzero antenna separation requires nonlinear texture coordinates; not validated.')
        if delay_mode is not None or surface_ns is not None or surface_provenance is not None:
            raise SceneError('Airborne delay and surface options do not apply to GPR.')
        curtain = gpr_curtain(profile, track, velocity_m_s=velocity_m_s, reference_z_m=0.,
            vertical_reference=reference, zero_ns=zero, offset_m=0., max_vertices=max_vertices, check=check)
    elif profile.modality is Modality.AIRBORNE:
        if mode != 'airborne' or zero_ns is not None or offset_m != 0:
            raise SceneError('Airborne texture requires its own explicit reference mode.')
        if delay_mode not in ('stored_axis', 'add_header_delay') or not isinstance(delay_provenance,str) or not delay_provenance.strip():
            raise SceneError('An explicit airborne delay interpretation and provenance are required.')
        if surface_ns is not None and (not isinstance(surface_provenance,str) or not surface_provenance.strip()):
            raise SceneError('An explicit surface reference provenance is required.')
        if surface_ns is None and surface_provenance is not None:
            raise SceneError('Surface provenance requires a surface reference.')
        reference = ('Airborne surface-relative equivalent distance; not elevation or topographic correction'
                     if surface_ns is not None else
                     'Airborne signed instrumental equivalent distance; not physical depth, topography or vertical datum')
        curtain = airborne_curtain(profile, track, velocity_m_s=velocity_m_s, reference_z_m=0.,
            vertical_reference=reference, delay_mode=delay_mode, delay_provenance=delay_provenance,
            surface_ns=surface_ns, max_vertices=max_vertices, check=check)
        if surface_ns is not None:
            shifts=surface_ns  # Header delay cancels in the stored-axis difference.
        elif delay_mode=='add_header_delay':
            from echodzpro.readers.radar_reflex import trace_geometry
            headers=np.frombuffer(profile.trace_headers,dtype=np.uint8).reshape(-1,154)
            shifts=trace_geometry(headers)['delay_ns']
        else:
            shifts=None
        if shifts is not None and len(curtain.faces):
            _require_affine_trace_shifts(curtain,shifts,sample_interval_ns,check)
    else:
        raise SceneError('Only GPR and airborne radar are supported by this prototype.')
    check()
    if not len(curtain.faces):
        raise SceneError('No valid connected radar cells are available.')
    ids = np.unique(curtain.faces.ravel())
    texture = prepare_texture(profile, curtain, ids, track=track, scale=_texture_scale(profile),
                              max_pixels=max_pixels, check=check)
    ids.setflags(write=False)
    copied = lut.copy(); copied.setflags(write=False)
    note = ('Display-only texture; original amplitudes and reference unchanged. '
            'Nearest sampling, no inferred topography or elevation.')
    if surface_ns is not None:
        note += ' Surface reference: ' + surface_provenance.strip()
    if texture['saturated']:
        note += ' Extreme samples saturated in the display texture only.'
    return RadarTexturePrototype(curtain, ids, texture, copied, tuple(map(float, bounds)), note)
