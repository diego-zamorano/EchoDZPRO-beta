"""Project project waypoints onto the explicitly relative 3D navigation plane."""
from types import SimpleNamespace
import numpy as np
from pyproj import Transformer
from .geometry import SceneError,_source_crs


def prepare_waypoints(scene,items,*,check=None,max_points=2000,side_source_sha=None):
    """Keep trace identity and GPS gaps; never infer a reflector elevation.

    Ground targets use the existing flat-bed SideVu estimate. Waypoint Z is a
    relative display plane, not a measured elevation. Unknown or incompatible
    positions are omitted with a warning rather than snapped to another trace.
    """
    from echodzpro.ui.map_model import trace_at_cursor
    from echodzpro.ui.viewer import geometry
    from echodzpro.ui.paired import PairView
    from echodzpro.ui.sidevu import side_of
    from echodzpro.ui.qt_annotations import native_ground
    from echodzpro.waypoints import bottom_position
    check=check or (lambda:None);check()
    if type(max_points) is not int or not 1<=max_points<=10000:
        raise SceneError('Invalid waypoint display budget.')
    allowed={track.source.sha256 for track in scene.tracks}
    result=[];omitted=0;count=0
    for entry,paired,marks,partner,reference,partner_reference in items:
        check()
        if entry.profile.source.sha256 not in allowed:continue
        pair=None
        try:
            if paired:
                if partner is None:raise ValueError('Paired SideVu channel unavailable.')
                port,starboard=(entry.profile,partner.profile) if side_of(entry.profile)=='Port' else (partner.profile,entry.profile)
                pair=PairView.create(port,starboard)
                g=pair.geometry
            else:g=geometry(entry.profile)
        except (ValueError,TypeError):
            omitted+=sum(mark.kind!='brush' for mark in marks);continue
        for mark in marks:
            if mark.kind=='brush':continue
            count+=1
            if count>max_points:
                omitted+=1
                continue
            check()
            try:
                hit=trace_at_cursor(g,*mark.points[0],pair,entry.profile)
                if hit is None:raise ValueError('No native trace.')
                profile,j=hit;c=profile.coordinates
                if c is None or not c.horizontal_valid[j]:raise ValueError('Missing navigation.')
                crs=reference if profile is entry.profile else partner_reference
                if mark.kind=='ground':
                    sample=native_ground(SimpleNamespace(pair=pair,display_geometry=g),profile,j,mark.points[0])
                    lon,lat=bottom_position(profile,j,sample,crs)
                    if scene.origin_lon is None:raise ValueError('Ground estimate requires geographic reference.')
                    x,y=Transformer.from_crs('EPSG:4326',scene.local_crs,always_xy=True,
                                             allow_ballpark=False,only_best=True).transform(lon,lat,errcheck=True)
                    origin='Estimated flat-bed SideVu target; not surveyed'
                elif scene.origin_lon is None:
                    if (profile.source.sha256 not in allowed or c.x_unit!='m' or c.y_unit!='m'
                            or crs is not None or scene.local_origin_xy is None):
                        raise ValueError('Unmatched local navigation frame.')
                    x=float(c.x[j])-scene.local_origin_xy[0];y=float(c.y[j])-scene.local_origin_xy[1]
                    origin='GPS at acquisition trace in unassigned local XY'
                else:
                    source=_source_crs(profile,crs)
                    x,y=Transformer.from_crs(source,scene.local_crs,always_xy=True,
                                             allow_ballpark=False,only_best=True).transform(float(c.x[j]),float(c.y[j]),errcheck=True)
                    origin='GPS at acquisition trace; not a reflector position'
                if not np.isfinite([x,y]).all():raise ValueError('Untransformable navigation.')
                result.append({'name':mark.label or 'Waypoint','color':mark.color,'position':[float(x),float(y),0.],
                               'profile_name':entry.path.name,'entry_id':entry.id,'record_id':int(profile.record_ids[j]),
                               'source_stream':profile.source.stream,'kind':mark.kind,'horizontal_provenance':origin,
                               'frame':'sidevu' if side_source_sha is not None and profile.source.sha256==side_source_sha else 'navigation',
                               'vertical_reference':'Relative navigation plane; z=0, not an elevation or datum'})
            except (ValueError,TypeError,IndexError,RuntimeError,OverflowError):omitted+=1
    return result,omitted
