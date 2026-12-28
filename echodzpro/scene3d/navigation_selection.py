"""Resolve a picked rendered navigation segment to an actual source trace."""
import numpy as np
from pyproj import Transformer
from .geometry import _source_crs


def trace_for_hit(profile,reference,scene,entry_id,hit):
    """Return a trace index or None when the display cannot support a reliable match.

    Navigation hits identify a rendered cell and subcell. Curtain hits provide
    the two XY endpoints of the picked triangle; both must uniquely match
    captured navigation vertices inside one continuous run. Search is then
    restricted to that source interval, never across a missing-GPS gap or an
    ambiguous repeated position. Older scenes without positions cannot center.
    """
    if (not isinstance(hit,dict) or not isinstance(hit.get('xy'),list) or len(hit['xy'])!=2 or
        any(type(v) not in (int,float) or not np.isfinite(v) for v in hit['xy'])):return None
    track=next((t for t in scene.get('tracks',[]) if t.get('entry_id')==entry_id),None)
    if track is None or 'positions' not in track:return None
    segments=track['segments'];vertices=np.asarray(track['points'],dtype=float)
    if set(hit)=={'cell','sub','xy'}:
        if type(hit['cell']) is not int or type(hit['sub']) is not int:return None
        # vtkPolyData numbers vertex cells before line cells, regardless of insertion order.
        cells=[s for s in segments if s[1]-s[0]==1]+[s for s in segments if s[1]-s[0]>1]
        cell,sub=hit['cell'],hit['sub']
        if not 0<=cell<len(cells):return None
        a,b=cells[cell]
        if b-a==1:
            if sub!=0:return None
            i=j=a
        else:
            if not 0<=sub<b-a-1:return None
            i=a+sub;j=i+1
    elif (set(hit) in ({'kind','xy','ends'},{'kind','xy','ends','traces'}) and hit['kind'] in ('curtain','line')
          and (hit['kind']!='line' or 'traces' in hit)):
        ends=hit['ends']
        if (not isinstance(ends,list) or len(ends)!=2 or
                any(not isinstance(point,list) or len(point)!=2 or
                    any(type(v) not in (int,float) or not np.isfinite(v) for v in point) for point in ends)):
            return None
        matches=[]
        traces=hit.get('traces')
        if traces is not None and (not isinstance(traces,list) or len(traces)!=2 or
                any(type(t) is not int or t<0 or t>=profile.shape[1] for t in traces)):return None
        for k,point in enumerate(ends):
            if traces is None:
                indices=np.flatnonzero(np.linalg.norm(vertices[:,:2]-np.asarray(point),axis=1)<=1e-4)
            else:
                indices=np.flatnonzero(np.asarray(track['positions'])==traces[k])
                if len(indices)==1 and np.linalg.norm(vertices[indices[0],:2]-np.asarray(point))>1e-4:return None
            if len(indices)!=1:return None
            matches.append(int(indices[0]))
        i,j=sorted(matches)
        if i==j or not any(a<=i<j<b for a,b in segments):return None
    else:return None
    p=np.asarray(hit['xy'],dtype=float)
    first,last=vertices[i,:2],vertices[j,:2];delta=last-first;length=float(np.linalg.norm(delta))
    fraction=float(np.clip(np.dot(p-first,delta)/(length*length),0,1)) if length else 0.
    projected=first+fraction*delta
    # CellPicker accepts a small screen-space tolerance: its world-space pick
    # point need not lie exactly on the selected line. Bound that tolerance by
    # the rendered track's extent and resolve against the selected segment.
    extent=float(np.linalg.norm(np.ptp(vertices[:,:2],axis=0)))
    if np.linalg.norm(p-projected)>max(.1,min(25.,.02*extent)):return None
    p=projected
    start,end=track['positions'][i],track['positions'][j]
    if not (0<=start<=end<profile.shape[1]) or end-start>200000:return None
    c=profile.coordinates
    if c is None:return None
    ids=np.arange(start,end+1,dtype=np.int64)
    if not np.all(c.horizontal_valid[ids]):return None
    try:
        if scene.get('origin_lon') is None:
            origin=scene.get('local_origin_xy')
            if reference is not None or origin is None or c.x_unit!='m' or c.y_unit!='m':return None
            x=np.asarray(c.x[ids],dtype=float)-origin[0];y=np.asarray(c.y[ids],dtype=float)-origin[1]
        else:
            transformer=Transformer.from_crs(_source_crs(profile,reference),scene['local_crs'],always_xy=True,
                                              allow_ballpark=False,only_best=True)
            x,y=transformer.transform(c.x[ids],c.y[ids],errcheck=False)
        distances=np.hypot(np.asarray(x)-p[0],np.asarray(y)-p[1]);valid=np.isfinite(distances)
        if not valid.all():return None
        best=int(np.argmin(distances))
        if distances[best]>max(1.,.05*length):return None
        # Distinct traces at indistinguishable positions are ambiguous.
        near=np.abs(distances-distances[best])<=.01
        if np.any(ids[near]!=ids[best]):return None
        return int(ids[best])
    except (ValueError,TypeError,RuntimeError,OverflowError,KeyError):return None
