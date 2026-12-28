"""Session state for navigation visibility, keyed only by scene entry ID.

The host updates Navigation rows and VTK actors from the returned states.
This module never touches curtains, changes coordinate frames or infers that
two channels of the same recording have interchangeable navigation.
"""
from dataclasses import dataclass, replace


def _identity(value, label):
    if (not isinstance(value,str) or not value.strip() or len(value)>1024
            or any(ord(c)<32 or ord(c)==127 for c in value)):
        raise ValueError(f'Invalid {label}.')
    return value


def _bool(value):
    if type(value) is not bool:raise ValueError('Visibility must be boolean.')
    return value


@dataclass(frozen=True,slots=True)
class NavigationState:
    entry_id: str
    recording_id: str | None
    requested: bool
    frame_allowed: bool

    @property
    def visible(self):return self.requested and self.frame_allowed


class TrackVisibility:
    """Keep user preference independently from host-provided frame gating.

    ``records`` must contain exactly one item for each existing Navigation
    row: entry_id, optional recording_id, requested, and frame_allowed.
    Keys are opaque and are never derived from a file name. Group operations
    apply atomically to the supplied IDs. The caller renders only ``visible``
    and must set frame_allowed from existing scene compatibility rules.
    """
    def __init__(self, records):
        records=tuple(records)
        if len(records)>1000:raise ValueError('Too many navigation tracks.')
        self._states={}
        for record in records:
            if not isinstance(record,dict):raise ValueError('Invalid navigation record.')
            key=_identity(record.get('entry_id'),'entry identity')
            if key in self._states:raise ValueError('Duplicate navigation identity.')
            recording=record.get('recording_id')
            if recording is not None:recording=_identity(recording,'recording identity')
            state=NavigationState(key,recording,_bool(record.get('requested')),
                                  _bool(record.get('frame_allowed')))
            self._states[key]=state

    def state(self, entry_id):return self._states[entry_id]

    @property
    def states(self):return tuple(self._states.values())

    def resolve_layer(self, metadata):
        """Resolve exact identity, rejecting explicit recording mismatches.

        Missing metadata or an unmatched entry returns None. A declared
        recording ID requires the Navigation binding to carry the same ID.
        Legacy entries without a recording ID may still match by exact entry
        ID alone; file names, modality and geographic proximity are not used.
        """
        if not isinstance(metadata,dict):return None
        key=metadata.get('entry_id')
        if not isinstance(key,str):return None
        state=self._states.get(key)
        if state is None:return None
        recording=metadata.get('recording_id')
        if recording is not None and (not isinstance(recording,str) or recording!=state.recording_id):return None
        return key

    def set_requested(self, entry_id, visible):
        return self.set_requested_many((entry_id,),visible)[0]

    def set_requested_many(self, entry_ids, visible):
        visible=_bool(visible);ids=tuple(entry_ids)
        if len(ids)!=len(set(ids)):raise ValueError('Duplicate navigation identity.')
        states=[self._states[key] for key in ids]  # validate all before mutation
        updated=[replace(state,requested=visible) for state in states]
        for state in updated:self._states[state.entry_id]=state
        return tuple(updated)

    def set_frame_allowed(self, entry_id, allowed):
        allowed=_bool(allowed);state=self._states[entry_id]
        new=replace(state,frame_allowed=allowed);self._states[entry_id]=new
        return new

    def set_frame_allowed_many(self, decisions):
        decisions=tuple(decisions);keys=[key for key,_ in decisions]
        if len(keys)!=len(set(keys)):raise ValueError('Duplicate navigation identity.')
        updated=[replace(self._states[key],frame_allowed=_bool(allowed)) for key,allowed in decisions]
        for state in updated:self._states[state.entry_id]=state
        return tuple(updated)
