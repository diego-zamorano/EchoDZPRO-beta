"""Explicit visibility decisions for 3D GPS-track display.

This module neither changes a Qt/VTK scene nor establishes scientific
co-registration. The caller supplies the *actually visible* group names and
the already documented datums for each visible, placed layer. A symbolic
horizontal overlay is explicitly non-pickable so it cannot create a 3D
measurement across unrelated vertical references.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True, slots=True)
class NavigationFrameDecision:
    allowed: bool
    pickable: bool
    frame: str | None
    notice: str


_RELATIVE = frozenset(('Navigation', 'Waypoints', 'Seismic curtains', 'Horizons', 'Basemap'))
_SYMBOLIC = frozenset(('Sonar acoustic range', 'SideVu plan', 'SideVu markers',
                       'Radar curtains', 'Radar instrument-relative',
                       'Airborne instrument-relative', 'Recorded bottom (relative)'))
_ABSOLUTE = frozenset(('Terrain', 'Water level', 'Airborne terrain-aligned', 'Placed RSD bottom'))
_KNOWN = _RELATIVE | _SYMBOLIC | _ABSOLUTE
_NEVER_ABSOLUTE = frozenset(('Sonar acoustic range', 'Radar instrument-relative',
                             'Airborne instrument-relative', 'Recorded bottom (relative)', 'Basemap'))
_UNKNOWN = frozenset(('', 'unknown', 'unassigned', 'relative', 'none', 'n/a', 'unspecified'))


def _datum(value):
    """Compare only explicit datum identifiers; do not guess aliases."""
    if not isinstance(value,str):return None
    cleaned=value.strip()
    key=cleaned.casefold()
    if key in _UNKNOWN or any(key.startswith(prefix+' ') for prefix in ('unknown','unassigned','unspecified','relative')):
        return None
    return key


def _placement(value):
    if not isinstance(value,dict):return None
    datum=_datum(value.get('datum'))
    provenance=value.get('provenance')
    height=value.get('height_m')
    if (datum is None or not isinstance(provenance,str) or not provenance.strip()
            or provenance.strip().casefold() in _UNKNOWN or isinstance(height,bool)
            or not isinstance(height,(int,float)) or not math.isfinite(height)):
        return None
    return datum


def navigation_frame_policy(*, entry_id, visible_groups, placement=None,
                            terrain_datum=None, water_datum=None, placed_layer_datums=None):
    """Decide whether one track can be displayed in the present 3D frame.

    ``entry_id`` must already be matched to a Navigation row by identity, not
    by filename. Unknown/legacy identity is denied. ``visible_groups`` must
    describe actual actor visibility, excluding the target navigation track;
    unrecognized groups are rejected rather than silently considered safe.
    A placement is a user-documented dict containing datum, finite height_m
    and provenance. ``placed_layer_datums`` maps each visible placed group to
    a nonempty list/tuple of explicitly documented datum identifiers. The host
    must supply the datum of *every* visible layer in that group and must apply
    the same placement transform to the Navigation actor. Plain text equality
    is not evidence of a datum transformation or coordinate accuracy.
    """
    if (not isinstance(entry_id,str) or not entry_id.strip() or len(entry_id)>1024
            or any(ord(c)<32 or ord(c)==127 for c in entry_id)):
        return NavigationFrameDecision(False,False,None,'Navigation identity is unavailable.')
    if isinstance(visible_groups,(str,bytes)):
        raise ValueError('Visible groups must be a collection of names.')
    try:groups=frozenset(visible_groups)
    except TypeError as exc:raise ValueError('Invalid visible groups.') from exc
    if any(not isinstance(group,str) for group in groups):raise ValueError('Invalid visible group name.')
    if groups-_KNOWN:
        return NavigationFrameDecision(False,False,None,'An unrecognized visible layer has no verified frame.')
    if placed_layer_datums is None:placed_layer_datums={}
    if not isinstance(placed_layer_datums,dict):raise ValueError('Invalid placed-layer datum map.')
    # Values are supplied only for layers actually placed. An unplaced SideVu
    # or radar layer remains symbolic and must never inherit a terrain datum.
    for group,values in placed_layer_datums.items():
        if (group not in _KNOWN or not isinstance(values,(list,tuple)) or not values
                or any(_datum(value) is None for value in values)):
            return NavigationFrameDecision(False,False,None,'A visible layer has no documented datum.')
    required=groups & _ABSOLUTE
    absolute_context=bool(required or (groups & placed_layer_datums.keys()) or placement is not None)
    if absolute_context:
        datum=_placement(placement)
        if datum is None:
            return NavigationFrameDecision(False,False,None,'Document a navigation height and datum before showing this track with placed layers.')
        if 'Terrain' in groups and _datum(terrain_datum)!=datum:
            return NavigationFrameDecision(False,False,None,'Navigation and terrain datums are missing or differ.')
        if 'Water level' in groups and _datum(water_datum)!=datum:
            return NavigationFrameDecision(False,False,None,'Navigation and water datums are missing or differ.')
        if groups & _NEVER_ABSOLUTE:
            return NavigationFrameDecision(False,False,None,'An instrument-relative or unplaced layer cannot inherit an absolute datum.')
        # These groups cannot be made absolute merely by setting a track's Z.
        unplaced=groups & (_SYMBOLIC | {'Basemap'})
        for group in unplaced:
            values=placed_layer_datums.get(group)
            if not values or any(_datum(value)!=datum for value in values):
                return NavigationFrameDecision(False,False,None,'A visible layer has an incompatible or unconfirmed vertical reference.')
        for group in required-{'Terrain','Water level'}:
            values=placed_layer_datums.get(group)
            if not values or any(_datum(value)!=datum for value in values):
                return NavigationFrameDecision(False,False,None,'A placed layer has a missing or different datum.')
        return NavigationFrameDecision(True,True,'documented-placement',
            'Navigation uses the user-documented display height and datum; individual platform heights are not inferred.')
    if groups & _SYMBOLIC:
        return NavigationFrameDecision(True,False,'horizontal-only',
            'GPS track is a symbolic horizontal overlay on an arbitrary plane; no common height or cross-layer 3D distance is established.')
    return NavigationFrameDecision(True,True,'relative-scene',
        'Navigation uses the relative zero plane, not an elevation or vertical datum.')
