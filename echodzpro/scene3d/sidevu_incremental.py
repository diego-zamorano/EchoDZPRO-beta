"""Validate whether projected SideVu layers belong to an existing scene.

Both scene payloads must first pass the main payload validator.  This module
only checks the additional invariants needed to append the new layers; it does
not alter a scene, create actors, or infer any vertical reference.
"""
from .camera_snapshot import same_frame


def select_incremental_sidevu(current, incoming, expected_entry_id, *, existing_keys=(), existing_points=0,
                              max_points=30000):
    """Return validated, not-yet-present layers; reject ambiguous additions.

    A key is ``(entry_id, side)``. Existing sides are never silently replaced:
    callers wishing to support replacement must perform a separate atomic
    operation and preserve the old layer until its replacement succeeds.
    """
    if not same_frame(current, incoming):
        raise ValueError('The 3D coordinate frame changed.')
    if not isinstance(expected_entry_id, str) or not expected_entry_id:
        raise ValueError('Invalid SideVu source identity.')
    if type(existing_points) is not int or existing_points < 0 or type(max_points) is not int or max_points < 1:
        raise ValueError('Invalid SideVu point budget.')
    tracks=[]
    for payload in (current, incoming):
        found=[track for track in payload.get('tracks', [])
               if track.get('entry_id') == expected_entry_id]
        if len(found) != 1 or found[0].get('modality') != 'SideVu':
            raise ValueError('The SideVu track is missing or ambiguous.')
        tracks.append(found[0])
    if any(tracks[0].get(key) != tracks[1].get(key) for key in ('points', 'positions', 'segments')):
        raise ValueError('The SideVu navigation changed.')
    layers=incoming.get('sidevu', [])
    if not isinstance(layers, list) or not layers:
        raise ValueError('No SideVu layers were prepared.')
    occupied=set(existing_keys); seen=set(); count=existing_points
    for layer in layers:
        if not isinstance(layer,dict) or layer.get('entry_id') != expected_entry_id or layer.get('side') not in ('Port','Starboard'):
            raise ValueError('The SideVu layers do not match the selected source.')
        key=(expected_entry_id, layer['side'])
        if key in seen:
            raise ValueError('Duplicate SideVu side in the update.')
        if key in occupied:
            raise ValueError('A SideVu side is already present; remove it before adding another projection.')
        points=layer.get('points')
        if not isinstance(points,list) or not points:
            raise ValueError('A SideVu layer has no points.')
        seen.add(key); count+=len(points)
    if count > max_points:
        raise ValueError('Combined SideVu point budget exceeded.')
    return tuple(layers)
