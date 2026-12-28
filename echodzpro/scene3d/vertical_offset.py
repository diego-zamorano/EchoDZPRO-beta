"""Explicit, reversible per-layer vertical *display* offsets.

This module does not position actors or change coordinates, datums or source
arrays. A caller must keep the native placement separately and apply the
returned display translation exactly once when constructing its actor matrix.
"""
from dataclasses import dataclass
import json
import math
import numpy as np

from .geometry import SceneError


_LIMIT_M = 1e9


def _finite(value, name, *, limit=_LIMIT_M):
    if isinstance(value,(bool,np.bool_)):
        raise SceneError(f'Invalid {name}.')
    try:
        result=float(value)
    except (ValueError,TypeError,OverflowError) as exc:
        raise SceneError(f'Invalid {name}.') from exc
    if not math.isfinite(result) or abs(result)>limit:
        raise SceneError(f'Invalid {name}.')
    return result


def _scale(value):
    result=_finite(value,'vertical exaggeration',limit=100.)
    if not .01<=result<=100.:
        raise SceneError('Invalid vertical exaggeration.')
    return result


@dataclass(frozen=True,slots=True)
class VerticalDisplayOffset:
    """A user-declared displacement, in metres before exaggeration.

    ``layer_key`` identifies one logical layer in the current scene, not a
    filename or inferred common datum. Two independently displaced layers must
    use distinct keys. A zero offset restores the original measurement frame.
    """
    layer_key: str
    offset_m: float

    def __post_init__(self):
        if (not isinstance(self.layer_key,str) or not self.layer_key.strip()
                or len(self.layer_key)>256 or any(ord(ch)<32 for ch in self.layer_key)):
            raise SceneError('A stable 3D layer identity is required.')
        object.__setattr__(self,'offset_m',_finite(self.offset_m,'vertical display offset'))

    def position_z(self, *, base_z_m, vertical_exaggeration):
        """Actor translation Z for native points scaled by the same VE."""
        base=_finite(base_z_m,'base vertical position')
        return (base+self.offset_m)*_scale(vertical_exaggeration)

    def native_z(self, displayed_z, *, base_z_m, vertical_exaggeration):
        """Invert the display Z of a native point, including its placement."""
        display=_finite(displayed_z,'displayed vertical position',limit=2e11)
        base=_finite(base_z_m,'base vertical position')
        return display/_scale(vertical_exaggeration)-base-self.offset_m

    def measurement_frame(self, frame):
        """Isolate shifted measurements from all other actor frames.

        A measured distance between points on this same uniformly shifted
        layer is invariant. Pick coordinates remain in the *display-relative*
        frame after VE is undone, so the reference and provenance explicitly
        identify the display offset. The caller must clear existing measures
        whenever the layer is moved or the offset is reset.
        """
        if not isinstance(frame,dict):raise SceneError('A native measurement frame is required.')
        result=dict(frame)
        identity=frame.get('frame_id');reference=frame.get('vertical_reference');provenance=frame.get('provenance')
        if (not isinstance(identity,str) or not identity.strip() or len(identity)>1024
                or not isinstance(reference,str) or not reference.strip()
                or reference.strip().casefold() in ('unknown','unassigned','none')
                or not isinstance(provenance,str) or not provenance.strip()
                or provenance.strip().casefold() in ('unknown','unassigned','none')):
            raise SceneError('Document the native measurement frame and provenance.')
        _scale(frame.get('vertical_exaggeration'))
        origin=_finite(frame.get('vertical_origin_m'),'vertical display origin')
        if origin!=0.:
            raise SceneError('A nonzero display origin needs a separately validated transform.')
        if self.offset_m==0.:
            return result
        # JSON encodes the tuple unambiguously, avoiding collisions between
        # arbitrary layer keys, native frame IDs and decimal representations.
        result['frame_id']='visual-offset:'+json.dumps(
            [identity,self.layer_key,self.offset_m.hex()],ensure_ascii=True,separators=(',',':'))
        result['vertical_reference']=('Display-shifted '+reference.strip()+
            '; displacement is visual only, not an established datum or elevation')
        result['provenance']=(provenance.strip()+f'; user display offset {self.offset_m:g} m before vertical exaggeration')
        return result
