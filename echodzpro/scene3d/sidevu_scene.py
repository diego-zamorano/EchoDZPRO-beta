"""Build bounded recorded-bottom SideVu previews for referenced scenes."""
from collections import defaultdict
from dataclasses import dataclass

from echodzpro.exports import project_sidevu
from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.ui.sidevu import RAW3, side_of
from .geometry import SceneError
from .sidevu_plan import sidevu_plan_points, sidevu_payload


@dataclass(frozen=True, slots=True)
class SideVuScene:
    groups: tuple
    warnings: tuple


def prepare_sidevu_scene(scene, entries, refs, *, token=None, max_points=40000,
                         max_bytes=8*1024**2, resolutions=(2.,5.,10.,20.,50.,100.),bottom_selection=None):
    """Project both recorded-bottom channels into an approximate relative plane.

    Entries must include the individual SideVu channels, even if the scene's
    navigation was deduplicated by acquisition. The display plane is not a
    bathymetric surface. Each projected occupied pixel remains a point; no
    interpolation or filling is performed. Sources and profiles are unchanged.
    """
    if scene.origin_lon is None or scene.origin_lat is None:
        return SideVuScene((),('SideVu omitted: scene has no geographic CRS.',))
    if type(max_points) is not int or not 64<=max_points<=250000:
        raise SceneError('Invalid SideVu scene point budget.')
    if type(max_bytes) is not int or not 1024<=max_bytes<=16*1024**2:
        raise SceneError('Invalid SideVu scene byte budget.')
    if not isinstance(resolutions,tuple) or not 1<=len(resolutions)<=6 or any(not isinstance(r,(int,float)) or not .01<=r<=100 for r in resolutions):
        raise SceneError('Invalid SideVu preview resolutions.')
    token=token or CancellationToken()
    entries=tuple(entries); groups=defaultdict(dict);warnings=[]
    included={track.source.sha256 for track in scene.tracks}
    for entry in entries:
        side=side_of(entry.profile)
        if side and entry.profile.source.sha256 in included and side not in groups[entry.profile.source.sha256]:
            groups[entry.profile.source.sha256][side]=entry
    # The viewer accepts at most 100 SideVu bands. Omit complete recordings,
    # never arbitrarily one side of a pair, and tell the user why.
    admitted={}; admitted_count=0
    for digest,group in groups.items():
        if admitted_count+len(group)>100:
            warnings.append(f'{next(iter(group.values())).path.name}: SideVu omitted; 100-band display limit.')
            continue
        admitted[digest]=group;admitted_count+=len(group)
    groups=admitted
    count=sum(len(group) for group in groups.values())
    if not count:return SideVuScene((),())
    each=max_points//count
    if each<1:raise SceneError('Too many SideVu channels for the scene budget.')
    outputs=[]; used=0
    import json
    for _,group in groups.items():
        encoded=[]
        for side,entry in group.items():
            token.check();profile=entry.profile
            source_crs=refs.get(profile.source)
            if not source_crs:
                warnings.append(f'{entry.path.name} {side}: missing horizontal CRS.')
                continue
            last=None
            processing=entry.processing if any(layer.visible for layer in entry.processing.layers) else None
            for resolution in resolutions:
                try:
                    # A manually selected horizon belongs only to its own
                    # recording. Other recordings retain their own recorded
                    # bottom; never transfer picks across acquisitions.
                    chosen=(bottom_selection if bottom_selection is not None and
                            bottom_selection[0].profile.source.sha256==profile.source.sha256 else None)
                    catalog,horizon_id,tolerance=(chosen if chosen is not None else (None,1,0.))
                    plan=project_sidevu(profile,target_crs=scene.local_crs,source_crs=source_crs,
                                        resolution=resolution,token=token,max_pixels=2_000_000,processing=processing,
                                        catalog=catalog,horizon_id=horizon_id,picking_tolerance_ms=tolerance)
                    cloud=sidevu_plan_points(plan,scene,elevation_m=0.,
                        vertical_reference='Relative zero plane; not water level or a vertical datum',
                        max_points=each,check=token.check)
                    item=sidevu_payload({side:cloud},max_points=each,max_bytes=max_bytes,check=token.check)[0]
                    item.update(name=entry.path.name,recording_id=profile.source.sha256,resolution_m=float(resolution),
                                data_layer='PROCESSED' if processing else 'ORIGINAL',
                                processing=processing.dump() if processing else None,
                                interpretation=('legacy 16-bit view; 3-byte layout unvalidated'
                                                if profile.amplitude_unit==RAW3 else 'native intensity'))
                    if catalog is not None:
                        item.update(depth_source=plan.info['depth_source'],depth_horizon_id=horizon_id,
                                    depth_horizon_name=plan.info['depth_horizon_name'],picking_time_tolerance_ms=float(tolerance))
                    size=len(json.dumps(item,allow_nan=False,separators=(',',':')).encode())
                    if used+size>max_bytes:raise SceneError('Combined SideVu transfer budget exceeded.')
                    used+=size;encoded.append(item)
                    break
                except Cancelled:
                    raise
                except (SceneError,ValueError) as exc:
                    last=str(exc)
                    if 'sample budget' in last.lower():
                        break
                    if not any(s in last.lower() for s in ('budget','pixels','point budget')):
                        break
            else:
                pass
            if not encoded or encoded[-1]['side']!=side:
                warnings.append(f'{entry.path.name} {side}: {last or "projection unavailable"}')
        if encoded:outputs.append(tuple(encoded))
    return SideVuScene(tuple(outputs),tuple(warnings))
