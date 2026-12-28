"""Bounded, explicitly referenced ORIGINAL radar curtain snapshots."""
import json
import numpy as np

from .geometry import SceneError
from .radar_curtain import airborne_curtain, gpr_curtain


def prepare_gpr_curtain(profile, track, *, velocity_m_s, zero_ns, offset_m,
                        mode, max_vertices=10000, max_bytes=4*1024*1024, check=None):
    """Prepare physical-depth or instrumental-equivalent display geometry.

    Instrument-relative mode requires unknown zero and zero offset: its zero
    is the instrument axis origin, not a water surface or measured depth.
    """
    if mode=='instrument_relative':
        if zero_ns is not None or offset_m != 0:
            raise SceneError('Instrument-relative display requires unknown time zero and zero offset.')
        zero=0.
        reference='Instrument-relative equivalent distance; not physical depth or vertical datum'
    elif mode=='physical':
        if zero_ns is None:
            raise SceneError('Physical radar depth requires an explicit time zero.')
        zero=zero_ns
        reference='Relative GPR depth from explicit time zero; not an absolute vertical datum'
    else:
        raise SceneError('Choose a supported radar vertical mode.')
    if type(max_bytes) is not int or not 1024 <= max_bytes <= 16*1024*1024:
        raise SceneError('Invalid curtain transfer budget.')
    check=check or (lambda:None)
    curtain=gpr_curtain(profile,track,velocity_m_s=velocity_m_s,reference_z_m=0.,
                        vertical_reference=reference,zero_ns=zero,offset_m=offset_m,
                        max_vertices=max_vertices,check=check)
    if not len(curtain.faces):
        raise SceneError('No valid connected radar curtain cells are available.')
    ids,inverse=np.unique(curtain.faces.ravel(),return_inverse=True)
    vertices=curtain.vertices[ids]; amplitudes=curtain.amplitudes[ids]
    if not np.isfinite(vertices).all() or not np.isfinite(amplitudes).all():
        raise SceneError('Radar curtain faces reference invalid data.')
    item={'name':str(track.name),'modality':'GPR','data_layer':'ORIGINAL',
          'vertical_reference':reference,'radar_mode':mode,'zero_ns':zero_ns,
          'offset_m':float(offset_m),'velocity_m_s':float(velocity_m_s),
          'reference_z_m':0.,'vertices':vertices.tolist(),
          'faces':inverse.reshape(-1,3).tolist(),'amplitudes':amplitudes.tolist(),
          'trace_indices':curtain.trace_indices[ids].tolist()}
    check()
    if len(json.dumps(item,allow_nan=False,separators=(',',':')).encode('utf-8'))>max_bytes:
        raise SceneError('Radar curtain exceeds the transfer budget.')
    check()
    return item


def prepare_airborne_curtain(profile, track, *, velocity_m_s,
                             delay_mode='stored_axis', delay_provenance=None,
                             max_vertices=10000, max_bytes=4*1024*1024, check=None,
                             surface_ns=None,surface_provenance=None):
    """Serialize signed airborne time as display-only equivalent distance.

    The default is the stored instrument axis. Adding a ReflexW header delay
    is a hypothesis and requires its source to be supplied; neither mode is
    a physical depth, topographic correction, water level or vertical datum.
    """
    if delay_mode=='stored_axis' and delay_provenance is None:
        delay_provenance='Provisional stored instrument time; no topographic interpretation'
    if delay_mode not in ('stored_axis','add_header_delay'):
        raise SceneError('Choose a supported airborne delay interpretation.')
    if not isinstance(delay_provenance,str) or not delay_provenance.strip():
        raise SceneError('Document the airborne delay interpretation.')
    if type(max_bytes) is not int or not 1024 <= max_bytes <= 16*1024*1024:
        raise SceneError('Invalid curtain transfer budget.')
    check=check or (lambda:None)
    if surface_ns is not None and (not isinstance(surface_provenance,str) or not surface_provenance.strip()):
        raise SceneError('Document the surface reference source.')
    reference=('Airborne surface-relative equivalent distance; not elevation or topographic correction' if surface_ns is not None else
               'Airborne signed instrumental equivalent distance; not physical depth, topography or vertical datum')
    curtain=airborne_curtain(profile,track,velocity_m_s=velocity_m_s,reference_z_m=0.,
        vertical_reference=reference,delay_mode=delay_mode,delay_provenance=delay_provenance,
        max_vertices=max_vertices,check=check,surface_ns=surface_ns)
    if not len(curtain.faces):
        raise SceneError('No valid connected airborne curtain cells are available.')
    ids,inverse=np.unique(curtain.faces.ravel(),return_inverse=True)
    vertices=curtain.vertices[ids];amplitudes=curtain.amplitudes[ids]
    if not np.isfinite(vertices).all() or not np.isfinite(amplitudes).all():
        raise SceneError('Airborne curtain faces reference invalid data.')
    item={'name':str(track.name),'modality':'Airborne radar','data_layer':'ORIGINAL',
          'vertical_reference':reference,'delay_mode':delay_mode,'delay_provenance':delay_provenance.strip(),
          'velocity_m_s':float(velocity_m_s),'reference_z_m':0.,'vertices':vertices.tolist(),
          'faces':inverse.reshape(-1,3).tolist(),'amplitudes':amplitudes.tolist(),
          'trace_indices':curtain.trace_indices[ids].tolist()}
    if surface_ns is not None:
        item.update(airborne_reference='surface_relative',surface_provenance=surface_provenance.strip())
    check()
    if len(json.dumps(item,allow_nan=False,separators=(',',':')).encode('utf-8'))>max_bytes:
        raise SceneError('Airborne curtain exceeds the transfer budget.')
    check()
    return item
