"""Experimental projection of airborne picks; not connected to the viewer."""
import json
import numpy as np

from echodzpro.domain import AxisKind, Modality
from .geometry import SceneError


def prepare_airborne_horizon(catalog, horizon_id, track, *, velocity_m_s,
                             delay_mode, delay_provenance,
                             surface_reference=None, surface_provenance=None,
                             max_vertices=50000, max_bytes=4*1024*1024,
                             max_work_bytes=128*1024*1024, check=None):
    """Project canonical stored-axis picks into a curtain's native relative Z.

    The three cases are stored instrument time, explicitly interpreted header
    delay, and a trace-keyed surface-relative reference. Surface-relative time
    cancels a delay applied equally to samples and picks; the selected delay
    mode is still validated as it is for the curtain. No absolute elevation,
    topographic correction or new interpolation between missing picks is inferred.
    """
    profile = catalog.profile
    if profile.modality is not Modality.AIRBORNE or profile.source != track.source:
        raise SceneError('A matching airborne source and track are required.')
    if (isinstance(velocity_m_s, bool) or not isinstance(velocity_m_s, (int, float))
            or not np.isfinite(velocity_m_s) or not 0 < velocity_m_s <= 3e8):
        raise SceneError('A finite positive radar velocity is required.')
    if delay_mode not in ('stored_axis', 'add_header_delay') or not isinstance(delay_provenance, str) or not delay_provenance.strip():
        raise SceneError('Explicit delay interpretation and provenance are required.')
    if surface_reference is not None and (not isinstance(surface_provenance, str) or not surface_provenance.strip()):
        raise SceneError('Surface reference provenance is required.')
    if (type(max_vertices) is not int or not 1 <= max_vertices <= 50000
            or type(max_bytes) is not int or not 1024 <= max_bytes <= 16*1024*1024
            or type(max_work_bytes) is not int or max_work_bytes < 4096):
        raise SceneError('Invalid airborne horizon resource budget.')
    n = profile.shape[1]
    if n*128 > max_work_bytes:
        raise SceneError('Airborne horizon exceeds its working-memory budget.')
    axes = [a for a in profile.sample_axes if a.kind is AxisKind.TWO_WAY_TIME]
    if len(axes) != 1 or axes[0].unit not in ('s', 'ms', 'us', 'ns'):
        raise SceneError('One explicit airborne time axis is required.')
    times = np.asarray(axes[0].values, dtype=float) * {'s':1e9, 'ms':1e6, 'us':1e3, 'ns':1.}[axes[0].unit]
    if not np.isfinite(times).all() or len(times) < 2 or not np.all(np.diff(times)>0):
        raise SceneError('A finite increasing airborne time axis is required.')
    positions = np.asarray(track.positions)
    points = np.asarray(track.points, dtype=float)
    if (positions.ndim != 1 or positions.dtype.kind not in 'iu' or len(positions) != len(points)
            or points.shape != (len(positions), 3) or len(positions) > max_vertices
            or np.any(positions < 0) or np.any(positions >= n) or np.any(np.diff(positions) <= 0)):
        raise SceneError('Invalid or oversized navigation track positions.')
    end = 0
    for start, stop in track.segments:
        if type(start) not in (int, np.int64) or type(stop) not in (int, np.int64) or start != end or not start < stop <= len(positions):
            raise SceneError('Invalid navigation segments.')
        end = stop
    if end != len(positions):
        raise SceneError('Navigation segments do not cover the track.')
    check = check or (lambda: None)
    check()
    try:
        values = np.asarray(catalog.project(horizon_id)[0], dtype=float)
        horizon = catalog.get(horizon_id)
    except (ValueError, KeyError, TypeError) as exc:
        raise SceneError('Picking and profile are incompatible.') from exc
    if values.shape != (n,) or np.isinf(values).any():
        raise SceneError('Invalid picking values.')
    if np.any(np.isfinite(values) & ((values < times[0]) | (values > times[-1]))):
        raise SceneError('A pick falls outside the stored sample axis.')
    if profile.coordinates is None:
        raise SceneError('Airborne navigation is required.')
    valid = np.isfinite(values) & np.asarray(profile.coordinates.horizontal_valid, dtype=bool)
    delays = None
    if delay_mode == 'add_header_delay':
        if not profile.trace_headers or len(profile.trace_headers) != n*154:
            raise SceneError('Per-trace ReflexW delay headers are unavailable.')
        from echodzpro.readers.radar_reflex import trace_geometry
        headers = np.frombuffer(profile.trace_headers, dtype=np.uint8).reshape(-1, 154)
        delays = np.asarray(trace_geometry(headers)['delay_ns'], dtype=float)
        if delays.shape != (n,) or not np.isfinite(delays).all():
            raise SceneError('Nonfinite per-trace radar delays are unsupported.')
    converted = values.copy()
    if surface_reference is not None:
        from .airborne_surface import aligned_surface_times
        surface = aligned_surface_times(profile, surface_reference, check=check, max_bytes=max_work_bytes)
        valid &= np.isfinite(surface)
        converted -= surface
        reference = 'Airborne surface-relative equivalent distance; not elevation or topographic correction'
    else:
        if delays is not None:
            converted += delays
        reference = 'Airborne signed instrumental equivalent distance; not physical depth, topography or vertical datum'
    check()
    chosen = valid[positions] & np.isfinite(points[:, :2]).all(axis=1)
    vertices = np.column_stack((points[:, :2], -converted[positions]*float(velocity_m_s)*.5e-9))
    if not np.isfinite(vertices[chosen]).all():
        raise SceneError('Airborne horizon conversion overflow.')
    chunks = []
    trace_chunks = []
    segments = []
    count = 0
    for start, stop in track.segments:
        active = None
        for j in range(start, stop):
            if j % 4096 == 0: check()
            if not chosen[j]:
                if active is not None:
                    chunks.append(vertices[active:j]); trace_chunks.append(positions[active:j]); segments.append([count,count+j-active]); count += j-active; active = None
                continue
            if active is None: active = j
            if j+1 < stop and chosen[j+1] and not valid[positions[j]:positions[j+1]+1].all():
                chunks.append(vertices[active:j+1]); trace_chunks.append(positions[active:j+1]); segments.append([count,count+j+1-active]); count += j+1-active; active = None
        if active is not None:
            chunks.append(vertices[active:stop]); trace_chunks.append(positions[active:stop]); segments.append([count,count+stop-active]); count += stop-active
    if not count:
        raise SceneError('No valid airborne picking points.')
    result = dict(name=horizon.name, color=horizon.color, horizon_id=int(horizon_id),
                  modality='Airborne radar', vertices=np.concatenate(chunks).tolist(),
                  trace_indices=np.concatenate(trace_chunks).tolist(), segments=segments,
                  vertical_reference=reference, vertical_quantity='Airborne equivalent distance, not physical depth',
                  reference_z_m=0., velocity_m_s=float(velocity_m_s), delay_mode=delay_mode,
                  delay_provenance=delay_provenance.strip())
    if surface_reference is not None:
        result.update(airborne_reference='surface_relative', surface_provenance=surface_provenance.strip())
    check()
    if len(json.dumps(result, allow_nan=False, separators=(',', ':')).encode()) > max_bytes:
        raise SceneError('Airborne horizon exceeds the transfer budget.')
    return result
