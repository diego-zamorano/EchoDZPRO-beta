"""Transactional transforms for session-only, per-profile vertical offsets.

The host supplies stable profile identities and explicit native base heights.
This controller never infers a datum, updates project data, or owns actors.
"""
from dataclasses import dataclass
import math

from .geometry import SceneError
from .vertical_offset import VerticalDisplayOffset


@dataclass(frozen=True, slots=True)
class PositionedActor:
    entry_id: str
    actor: object
    base_z_m: float


def _close(a, b):
    return math.isclose(float(a), float(b), rel_tol=1e-10, abs_tol=1e-7)


class VerticalOffsetController:
    """Compose offsets and VE once; reject unrecognized external transforms."""
    def __init__(self, *, exaggeration=1.):
        self._scale=VerticalDisplayOffset('validation',0.).position_z(
            base_z_m=1.,vertical_exaggeration=exaggeration)
        self._offsets={}
        self._actors={}

    def offset(self, entry_id):
        return self._offsets.get(entry_id,0.)

    def _expected_z(self, record, scale=None, offsets=None):
        offsets=self._offsets if offsets is None else offsets
        scale=self._scale if scale is None else scale
        return VerticalDisplayOffset(record.entry_id,offsets.get(record.entry_id,0.)).position_z(
            base_z_m=record.base_z_m,vertical_exaggeration=scale)

    def _validate(self, record, *, check_position=True):
        actor=record.actor
        try:
            origin=tuple(actor.GetOrigin());orientation=tuple(actor.GetOrientation())
            scale=tuple(actor.GetScale());position=tuple(actor.GetPosition())
            user=actor.GetUserMatrix();transform=actor.GetUserTransform()
            if (len(origin)!=3 or len(orientation)!=3 or len(scale)!=3 or len(position)!=3
                    or not all(math.isfinite(float(x)) for x in (*origin,*orientation,*scale,*position))
                    or any(not _close(x,0.) for x in (*origin,*orientation,*position[:2]))
                    or not _close(scale[0],1.) or not _close(scale[1],1.) or not _close(scale[2],self._scale)
                    or user is not None or transform is not None):
                raise SceneError('Layer has an unsupported or externally changed transform.')
            if check_position and not _close(position[2],self._expected_z(record)):
                raise SceneError('Layer position changed outside the offset controller.')
        except (AttributeError,TypeError,ValueError,OverflowError) as exc:
            if isinstance(exc,SceneError):raise
            raise SceneError('Layer transform cannot be verified.') from exc

    def register(self, entry_id, actor, *, base_z_m):
        """Register an unshifted actor with verified placement and identity."""
        model=VerticalDisplayOffset(entry_id,0.)
        base_z=model.position_z(base_z_m=base_z_m,vertical_exaggeration=self._scale)
        base=base_z/self._scale
        if id(actor) in self._actors:raise SceneError('Actor is already registered.')
        record=PositionedActor(entry_id,actor,base)
        self._validate(record,check_position=False)
        original=tuple(actor.GetPosition())
        if not _close(original[2],base_z):
            raise SceneError('New actor does not match its declared native placement.')
        try:actor.SetPosition(0.,0.,self._expected_z(record))
        except Exception:
            actor.SetPosition(*original)
            raise
        self._actors[id(actor)]=record

    def unregister(self, actor):
        if id(actor) not in self._actors:raise SceneError('Actor is not registered.')
        del self._actors[id(actor)]

    def _commit(self, records, *, offsets, scale, replacements=None):
        records=tuple(records)
        for record in records:self._validate(record)
        replacements={} if replacements is None else replacements
        changes=[(r,tuple(r.actor.GetPosition()),tuple(r.actor.GetScale()),
                  self._expected_z(replacements.get(id(r.actor),r),scale,offsets)) for r in records]
        try:
            for record,_,_,z in changes:
                record.actor.SetScale(1.,1.,scale)
                record.actor.SetPosition(0.,0.,z)
        except Exception:
            for record,position,old_scale,_ in changes:
                record.actor.SetScale(*old_scale);record.actor.SetPosition(*position)
            raise
        self._offsets=dict(offsets);self._scale=scale
        self._actors.update(replacements)

    def set_offset(self, entry_id, offset_m):
        value=VerticalDisplayOffset(entry_id,offset_m).offset_m
        records=[record for record in self._actors.values() if record.entry_id==entry_id]
        if not records:raise SceneError('No registered actors for this profile.')
        offsets=dict(self._offsets)
        if value:offsets[entry_id]=value
        else:offsets.pop(entry_id,None)
        self._commit(records,offsets=offsets,scale=self._scale)

    def set_exaggeration(self, scale):
        value=VerticalDisplayOffset('validation',0.).position_z(base_z_m=1.,vertical_exaggeration=scale)
        self._commit(self._actors.values(),offsets=self._offsets,scale=value)

    def rebase(self, entry_id, actors_and_base_heights):
        """Replace explicitly declared bases for every actor of one profile.

        A base is a host-supplied display placement, not an inferred datum.
        The operation either updates every registered variant or none of them.
        """
        records=[r for r in self._actors.values() if r.entry_id==entry_id]
        if not records:raise SceneError('No registered actors for this profile.')
        requested={}
        for actor,base in actors_and_base_heights:
            if id(actor) in requested:raise SceneError('Duplicate actor base.')
            z=VerticalDisplayOffset(entry_id,0.).position_z(base_z_m=base,vertical_exaggeration=self._scale)
            requested[id(actor)]=PositionedActor(entry_id,actor,z/self._scale)
        if set(requested)!={id(record.actor) for record in records}:
            raise SceneError('Base placement must include every profile actor.')
        self._commit(records,offsets=self._offsets,scale=self._scale,replacements=requested)
