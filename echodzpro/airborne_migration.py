"""Flat-interface, two-medium common-offset-zero airborne diffraction stack.

Surface times are explicit instrument-clock picks, one per original trace.
The flight height and both velocities are constant. No topographic relief,
antenna separation, amplitude calibration or vector-wave effects are modeled.
"""
import numpy as np

from .domain import AxisKind, Modality
from .distances import cumulative_distance

AIR_VELOCITY = 0.299792458  # m/ns, vacuum approximation


def _path_time(offset, depth, height, ice_velocity):
    """One-way Fermat travel time to a target in ice, flat horizontal interface."""
    d = float(abs(offset))
    z = np.asarray(depth, dtype=float)
    if not d:
        return height/AIR_VELOCITY + z/ice_velocity
    if not height:
        return np.hypot(d, z)/ice_velocity
    low = np.zeros_like(z)
    high = np.full_like(z, d)
    # Convex travel-time objective; bisection solves Snell's law without
    # assuming a ray angle or treating ice velocity as air velocity.
    for _ in range(32):
        q = (low+high)/2
        derivative = q/(AIR_VELOCITY*np.hypot(q, height)) - (d-q)/(ice_velocity*np.hypot(d-q, z))
        low = np.where(derivative < 0, q, low)
        high = np.where(derivative < 0, high, q)
    q = (low+high)/2
    return np.hypot(q, height)/AIR_VELOCITY + np.hypot(d-q, z)/ice_velocity


def geometry(profile, surface_ns, *, ice_velocity, height_m, aperture_m,
             max_gap_m, spacing_m=0., source_crs=None):
    """Validate immutable inputs and return station/time geometry and surface picks."""
    if profile.modality is not Modality.AIRBORNE:
        raise ValueError("Airborne migration requires an airborne radar profile.")
    params = np.asarray([ice_velocity, height_m, aperture_m, max_gap_m, spacing_m], dtype=float)
    if not np.isfinite(params).all() or not 0 < ice_velocity <= AIR_VELOCITY or height_m < 0 or aperture_m <= 0 or max_gap_m <= 0 or not 0 <= spacing_m <= max_gap_m:
        raise ValueError("Check ice velocity, flight height, aperture, station gap and spacing.")
    axis = next((a for a in profile.sample_axes if a.kind is AxisKind.TWO_WAY_TIME), None)
    if axis is None or axis.unit != "ns":
        raise ValueError("An instrument two-way-time axis in ns is required.")
    times = np.asarray(axis.values, dtype=float)
    dt = np.diff(times)
    if not len(dt) or not np.isfinite(times).all() or dt[0] <= 0 or not np.allclose(dt,dt[0],rtol=1e-8,atol=0):
        raise ValueError("A uniform increasing instrument time axis is required.")
    ns, nt = profile.shape
    surface = np.asarray(surface_ns, dtype=float)
    if surface.shape != (nt,) or np.isinf(surface).any():
        raise ValueError("Provide one surface time per trace in instrument ns; use NaN for gaps.")
    if profile.trace_headers is not None:
        headers = np.frombuffer(profile.trace_headers, dtype='u1')
        if len(headers) != 154*nt:
            raise ValueError("Unsupported airborne trace headers; delays cannot be verified.")
        from .readers.radar_reflex import trace_geometry
        delays = trace_geometry(headers.reshape(nt, 154))["delay_ns"]
        if not np.isfinite(delays).all() or np.any(delays != 0):
            raise ValueError("ReflexW per-trace delay is nonzero or unknown; its time reference must be verified before migration.")
    distance, note = cumulative_distance(profile, source_crs=source_crs)
    if spacing_m:
        x = np.arange(nt, dtype=float)*spacing_m
    elif distance is not None:
        x = distance
    else:
        raise ValueError(note + ". Supply verified nominal spacing or a complete metric track.")
    breaks = (np.diff(x) > max_gap_m) | (np.abs(np.diff(profile.record_ids)) != 1)
    if distance is not None:
        breaks |= np.diff(distance) > max_gap_m
    elif profile.coordinates is not None and profile.coordinates.horizontal_valid.any():
        good = profile.coordinates.horizontal_valid
        breaks |= ~good[:-1] | ~good[1:]
    breaks |= ~np.isfinite(surface[:-1]) | ~np.isfinite(surface[1:])
    segments = np.r_[1, 1 + np.cumsum(breaks)]
    edges = np.r_[0, np.flatnonzero(breaks)+1, nt]
    neighbours = 0
    for lo, hi in zip(edges[:-1], edges[1:]):
        if hi-lo >= 3 and x[hi-1] > x[lo]:
            xx=x[lo:hi]
            neighbours += int(np.sum(np.searchsorted(xx,xx+aperture_m,side='right') - np.searchsorted(xx,xx-aperture_m)))
    if not neighbours:
        raise ValueError("At least three located traces with known surface are required in one segment.")
    if ns*nt > 16_000_000 or neighbours*ns > 32_000_000:
        raise ValueError("Airborne migration exceeds the work budget; reduce the aperture or profile size.")
    return x, segments, times, surface


def airborne_migration(profile, data, surface_ns, *, ice_velocity, height_m, aperture_m,
                       max_gap_m, spacing_m=0., source_crs=None, check=None, progress=None):
    """Return focused data on the unchanged instrument grid; above-surface data remain unchanged.

    Uses spatial-cell-weighted normalized diffraction stacking. Not calibrated
    reflectivity; masked inputs and undefined surface picks are never fabricated.
    """
    x, segments, times, surface = geometry(profile, surface_ns, ice_velocity=ice_velocity,
        height_m=height_m, aperture_m=aperture_m, max_gap_m=max_gap_m,
        spacing_m=spacing_m, source_crs=source_crs)
    a = np.asarray(data)
    if a.shape != profile.shape or a.dtype.kind not in 'fiu' or np.isinf(a).any():
        raise ValueError("Expected real profile samples with NaN for missing data.")
    a = np.where(profile.valid_mask, a, np.nan)
    ns, nt = a.shape
    out = np.full((ns,nt),np.nan,dtype=np.float32)
    edges = np.r_[0,np.flatnonzero(np.diff(segments))+1,nt]
    for start, stop in zip(edges[:-1],edges[1:]):
        xx=x[start:stop]
        for j in range(start,stop):
            if check: check()
            if not np.isfinite(surface[j]):
                continue
            if stop-start < 3 or xx[-1] <= xx[0]:
                out[:,j]=a[:,j]
                continue
            out[times <= surface[j],j] = a[times <= surface[j],j]
            below=(times > surface[j]) & np.isfinite(a[:,j])
            rows=np.flatnonzero(below)
            if not len(rows): continue
            z=(times[rows]-surface[j])*ice_velocity/2
            total=np.zeros(len(rows)); weights=np.zeros(len(rows))
            lo=np.searchsorted(xx,x[j]-aperture_m); hi=np.searchsorted(xx,x[j]+aperture_m,side='right')
            stations, inv, counts=np.unique(xx,return_inverse=True,return_counts=True)
            dx=np.diff(stations)
            cells=((np.r_[dx[0],dx]+np.r_[dx,dx[-1]])/2/counts)[inv]
            for i in range(lo,hi):
                if check and i%16==0: check()
                time=surface[start+i] + 2*(_path_time(xx[i]-x[j],z,height_m,ice_velocity)-height_m/AIR_VELOCITY)
                values=np.interp(time,times,a[:,start+i],left=np.nan,right=np.nan)
                ok=np.isfinite(values)
                total[ok]+=values[ok]*cells[i]; weights[ok]+=cells[i]
            good=weights>0
            out[rows[good],j]=total[good]/weights[good]
            if progress: progress((j+1)/nt)
    if check: check()
    if progress: progress(1.)
    return out
