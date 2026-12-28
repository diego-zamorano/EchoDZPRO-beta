"""Resolve session waypoints against their own native profile, not the active view."""
from .map_model import trace_at_cursor
from .viewer import geometry, native_value


def waypoints(owner, scope='project'):
    project=owner.session.project
    active=owner.session.active
    if project is None or active is None:
        return ()
    tool=owner.plot.annotation_tool
    if scope == 'last':
        entries={e.id:e for e in owner.session.entries}
        for source,key,mark in reversed(tool.waypoint_order):
            if source is project and key[0] in entries:
                actual=next((m for m in project.marks(*key)
                             if (m.kind,m.points,m.label)==(mark.kind,mark.points,mark.label)),None)
                if actual is not None:return ((entries[key[0]],key[1],actual),)
        return ()
    if scope not in ('file','project'):
        raise ValueError('Unknown waypoint scope')
    result=[]
    for entry in owner.session.entries:
        if scope == 'file' and entry.profile.source.sha256 != active.profile.source.sha256:
            continue
        for paired in (False,True):
            result.extend((entry,paired,mark) for mark in project.marks(entry.id,paired)
                          if mark.kind != 'brush')
    return tuple(result)


def locate(owner, entry, paired, mark):
    profile=entry.profile
    pair=None
    if paired:
        entries=owner._pair_entries(entry,include_hidden=True)
        if entries is None or entries[0].id != entry.id:
            raise ValueError('The SideVu pair for this waypoint is unavailable.')
        pair=owner._get_pair(entries)
    g=pair.geometry if pair is not None else geometry(profile)
    point=mark.points[0]
    ref=trace_at_cursor(g,*point,pair,profile)
    if ref is None:
        raise ValueError('Waypoint has no matched trace.')
    profile,trace=ref
    sample=None
    if mark.kind == 'ground':
        hit=pair.point(*point) if pair is not None else native_value(profile,g,*point)
        if hit is None:
            raise ValueError('Waypoint has no valid native bottom sample.')
        native=hit[1:] if pair is not None else hit
        if native[0] != trace:
            raise ValueError('Waypoint sample does not match its trace.')
        sample=native[1]
    return profile,trace,sample
