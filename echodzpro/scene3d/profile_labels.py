"""Session-only profile labels anchored to existing navigation samples.

This module does not infer an elevation, modify project data or write scene
archives. The host is responsible for choosing a compatible visible frame and
adding/removing the returned non-pickable actors from the renderer.
"""
from dataclasses import dataclass
import math


@dataclass(frozen=True, slots=True)
class ProfileLabelAnchor:
    entry_id: str
    original_name: str
    position: tuple[float, float, float]
    source_position: int


@dataclass(frozen=True, slots=True)
class ProfileLabelPreparation:
    anchors: tuple[ProfileLabelAnchor, ...]
    omitted: tuple[tuple[str, str], ...]


def _text(value, *, limit):
    if (not isinstance(value, str) or not value.strip() or len(value)>limit
            or any(ord(c)<32 or ord(c)==127 for c in value)):
        raise ValueError('A non-empty, single-line name within the length limit is required.')
    return value


def _finite(value):
    if isinstance(value, bool):raise ValueError('Expected a finite coordinate.')
    value=float(value)
    if not math.isfinite(value):raise ValueError('Expected a finite coordinate.')
    return value


def prepare_profile_labels(tracks, *, max_labels=200, max_navigation_points=500000):
    """Choose one existing, finite point inside a segment for each track.

    Tracks are in scene order; excess or unavailable tracks are reported rather
    than silently placed or interpolated. Unknown-CRS local navigation is not
    labelled as GPS. No input mapping or coordinate array is modified.
    """
    if type(max_labels) is not int or not 1<=max_labels<=1000:
        raise ValueError('Invalid profile label budget.')
    if type(max_navigation_points) is not int or not 1<=max_navigation_points<=1_000_000:
        raise ValueError('Invalid navigation work budget.')
    tracks=tuple(tracks)
    if len(tracks)>1000:raise ValueError('Too many profile tracks.')
    keys=set();count=0; anchors=[]; omitted=[]
    for track in tracks:
        if not isinstance(track,dict):raise ValueError('Invalid profile track.')
        key=_text(track.get('entry_id'),limit=1024)
        if key in keys:raise ValueError('Duplicate profile identity.')
        keys.add(key)
        name=_text(track.get('name'),limit=1024)
        points=track.get('points'); positions=track.get('positions'); segments=track.get('segments')
        if not isinstance(points,(list,tuple)) or not isinstance(positions,(list,tuple)) or not isinstance(segments,(list,tuple)):
            raise ValueError('Invalid navigation structure.')
        n=len(points);count+=n
        if count>max_navigation_points:raise ValueError('Navigation work budget exceeded.')
        if len(positions)!=n:raise ValueError('Navigation positions do not match points.')
        last=0; valid_segments=[]
        for segment in segments:
            if not isinstance(segment,(list,tuple)) or len(segment)!=2:
                raise ValueError('Invalid navigation segment.')
            start,end=segment
            if (type(start) is not int or type(end) is not int or not last<=start<end<=n):
                raise ValueError('Invalid or overlapping navigation segment.')
            last=end;valid_segments.append((start,end))
        if len(anchors)>=max_labels:
            omitted.append((key,'Profile label budget exceeded.'));continue
        selected=None
        # Prefer the middle of the longest continuous segment, then other
        # existing points in it. This never crosses or fills a GPS gap.
        for start,end in sorted(valid_segments,key=lambda s:-(s[1]-s[0])):
            mid=(start+end-1)//2
            for distance in range(end-start):
                for index in ((mid,) if distance==0 else (mid-distance,mid+distance)):
                    if not start<=index<end:continue
                    point=points[index];source_index=positions[index]
                    if not isinstance(point,(list,tuple)) or len(point)!=3 or type(source_index) is not int or source_index<0:continue
                    try:xyz=tuple(_finite(value) for value in point)
                    except (ValueError,TypeError,OverflowError):continue
                    selected=ProfileLabelAnchor(key,name,xyz,source_index);break
                if selected is not None:break
            if selected is not None:break
        if selected is None:omitted.append((key,'No finite navigation point in a valid segment.'))
        else:anchors.append(selected)
    return ProfileLabelPreparation(tuple(anchors),tuple(omitted))


def _vtk_actor():
    from vtkmodules.vtkRenderingCore import vtkBillboardTextActor3D
    actor=vtkBillboardTextActor3D()
    actor.SetDisplayOffset(8,8)
    actor.GetTextProperty().SetFontSize(14)
    actor.PickableOff()
    return actor


class ProfileLabelSet:
    """Own profile label state; actors and original anchors remain separate."""
    def __init__(self, preparation, *, actor_factory=None):
        if not isinstance(preparation,ProfileLabelPreparation):raise TypeError('Expected prepared labels.')
        factory=actor_factory or _vtk_actor
        self._records={};self._all_visible=True;self._scale=1.;self._origin=0.
        for anchor in preparation.anchors:
            if anchor.entry_id in self._records:raise ValueError('Duplicate profile identity.')
            actor=factory();actor.PickableOff();actor.SetInput(anchor.original_name[:256]);actor.SetPosition(*anchor.position)
            self._records[anchor.entry_id]={'anchor':anchor,'actor':actor,'name':anchor.original_name,
                                           'visible':True,'layer_visible':True,'z':anchor.position[2]}
        self._sync_all()

    @property
    def actors(self):
        return tuple((key,record['actor']) for key,record in self._records.items())

    def name(self, entry_id):return self._records[entry_id]['name']
    def anchor(self, entry_id):return self._records[entry_id]['anchor']

    def _sync(self,record):
        anchor=record['anchor'];actor=record['actor'];z=record['z']
        actor.SetPosition(anchor.position[0],anchor.position[1],self._origin+(z-self._origin)*self._scale)
        actor.SetVisibility(self._all_visible and record['visible'] and record['layer_visible'])

    def _sync_all(self):
        for record in self._records.values():self._sync(record)

    def set_name(self, entry_id, name):
        value=_text(name,limit=256);record=self._records[entry_id]
        record['name']=value;record['actor'].SetInput(value)

    def set_visible(self, entry_id, visible):
        if type(visible) is not bool:raise ValueError('Visibility must be boolean.')
        record=self._records[entry_id];record['visible']=visible;self._sync(record)

    def set_layer_visible(self, entry_id, visible):
        if type(visible) is not bool:raise ValueError('Visibility must be boolean.')
        record=self._records[entry_id];record['layer_visible']=visible;self._sync(record)

    def set_all_visible(self, visible):
        if type(visible) is not bool:raise ValueError('Visibility must be boolean.')
        self._all_visible=visible;self._sync_all()

    def set_display_height(self, entry_id, height):
        """Set a host-supplied display height; this is not a datum conversion."""
        value=_finite(height);record=self._records[entry_id]
        _finite(self._origin+(value-self._origin)*self._scale)
        record['z']=value;self._sync(record)

    def set_vertical_transform(self, scale, *, origin=0.):
        scale=_finite(scale);origin=_finite(origin)
        if scale<=0:raise ValueError('Vertical scale must be positive.')
        for record in self._records.values():_finite(origin+(record['z']-origin)*scale)
        self._scale=scale;self._origin=origin;self._sync_all()
