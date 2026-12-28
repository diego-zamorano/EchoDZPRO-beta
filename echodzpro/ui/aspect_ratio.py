"""Physical display exaggeration. This does not change display coordinates."""
import numpy as np

from echodzpro.distances import METRES, _coordinates_distance
from echodzpro.domain import Modality, NativeCoordinates
from .seismic_display import time_factor
from .viewer import DistanceAxis


def profile_ratio(modality, geometry, viewport, pixels, distance, *, seismic=None,
                  radar=None, bottom=None):
    """Return vertical pixels/metre divided by horizontal pixels/metre.

    Use the mean distance scale in the visible trace interval. For a
    nonlinear depth model, use the mean scale of the visible valid interval.
    """
    if geometry is None or distance is None or len(distance) < 2:
        return None
    distance = np.asarray(distance, dtype=float)
    if distance.ndim != 1:
        return None
    finite=np.isfinite(distance)
    if finite.sum()<2 or np.any(np.diff(distance[finite]) < 0):return None
    width_px, height_px = pixels
    x, y = viewport
    if not (width_px > 0 and height_px > 0 and x[1] > x[0] and y[1] > y[0]):
        return None
    axis = geometry.y if geometry.side else geometry.x
    positions = axis.position(y if geometry.side else x)
    first, last = np.clip(positions, 0, len(distance) - 1)
    if first >= last:
        return None

    def distance_at(position):
        index = min(int(position), len(distance) - 2)
        return distance[index] + (position - index) * (distance[index + 1] - distance[index])

    if finite.all():
        along_per_unit = (1. if isinstance(axis, DistanceAxis) else
                           (distance_at(last) - distance_at(first)) / (last - first) / axis.step)
    else:
        # Estimate the visible metres/trace only from adjacent measured fixes.
        # Never infer the path or assign coordinates across a GPS gap.
        indices=np.arange(len(distance)-1,dtype=float)
        weights=np.clip(np.minimum(last,indices+1)-np.maximum(first,indices),0.,1.)
        steps=np.diff(distance)
        usable=finite[:-1]&finite[1:]&(weights>0)&np.isfinite(steps)&(steps>=0)
        if not usable.any():return None
        mean_step=float(np.sum(steps[usable]*weights[usable])/np.sum(weights[usable]))
        if mean_step<=0:return None
        along_per_unit=1. if isinstance(axis,DistanceAxis) else mean_step/axis.step
    if geometry.side:
        # SideVu is displayed cross-track horizontally and along-track vertically.
        # Slant range is metric but is not equivalent to ground-range distance.
        if geometry.x.label not in ("Slant range (m)", "Signed slant range (m)") or along_per_unit <= 0:
            return None
        result = height_px * (x[1] - x[0]) / (width_px * (y[1] - y[0]) * along_per_unit)
        return float(result) if np.isfinite(result) and result > 0 else None
    across_per_unit = along_per_unit
    if modality is Modality.SEISMICS:
        factor = time_factor(geometry)
        if factor is None or seismic is None:
            return None
        low, high = max(0., y[0] * factor), y[1] * factor
        center = int(np.clip(round(float(np.mean(positions))), 0, len(distance) - 1))
        depth = seismic.depth((low, high), None if bottom is None else bottom[center])
        down_per_unit = (depth[1] - depth[0]) / (high - low) * factor if high > low else 0.
    elif modality in (Modality.GPR, Modality.AIRBORNE):
        if radar is None or radar.velocity is None or geometry.y.label not in ("TWT (ns)", "Surface-relative TWT (ns)"):
            return None
        if modality is Modality.GPR and radar.zero_ns is not None:
            low = max(y[0], radar.zero_ns + radar.offset_m / radar.velocity)
            high = y[1]
            if high <= low:
                return None
            depth = radar.depth((low, high))
            down_per_unit = (depth[1] - depth[0]) / (high - low)
        else:
            down_per_unit = radar.velocity / 2
    else:
        metric = {f"Depth ({unit})": scale for unit, scale in METRES.items()}
        metric["Acoustic range (m)"] = 1.
        down_per_unit = metric.get(geometry.y.label, 0.)
    if not (across_per_unit > 0 and down_per_unit > 0):
        return None
    ratio = height_px * (x[1] - x[0]) * across_per_unit / (width_px * (y[1] - y[0]) * down_per_unit)
    return float(ratio) if np.isfinite(ratio) and ratio > 0 else None


def paired_distance(pair, source_crs=None):
    """Measured distance in paired acquisition-row order; never bridge GPS gaps."""
    coords = [p.coordinates for p in pair.profiles]
    present = [c for c in coords if c is not None]
    if not present:
        return None
    base = present[0]
    if any((c.x_unit, c.y_unit) != (base.x_unit, base.y_unit) for c in present):
        return None
    references = {c.crs for c in present if c.crs}
    if len(references) > 1:
        return None
    x = np.full(len(pair.rows), np.nan)
    y = np.full(len(pair.rows), np.nan)
    for side, c in enumerate(coords):
        if c is None:
            continue
        indices = pair.rows[:, side]
        selected = np.flatnonzero((indices >= 0) & ~np.isfinite(x))
        native = indices[selected]
        valid = c.horizontal_valid[native]
        selected, native = selected[valid], native[valid]
        x[selected], y[selected] = c.x[native], c.y[native]
    if not (np.isfinite(x).all() and np.isfinite(y).all()):
        return None
    merged = NativeCoordinates(x, y, x_unit=base.x_unit, y_unit=base.y_unit,
                               crs=next(iter(references), None))
    distance, _ = _coordinates_distance(merged, np.arange(len(x)), source_crs)
    return distance
