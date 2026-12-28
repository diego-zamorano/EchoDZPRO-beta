"""Build an additional SideVu navigation track in an existing metric frame.

This is a standalone numerical prototype. It neither changes the source scene
nor installs actors, registers cursor identities, or sends IPC messages.
"""
from dataclasses import dataclass

import numpy as np
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError

from echodzpro.domain.profile import Modality
from .geometry import SceneError, _allocate, _runs, _source_crs


@dataclass(frozen=True, slots=True)
class IncrementalSideVuTrack:
    entry_id: str
    source: object
    name: str
    points: np.ndarray
    positions: np.ndarray
    segments: tuple
    original_points: int
    warnings: tuple


def prepare_sidevu_track(entry, reference, scene, *, max_new_points=5000,
                         max_scene_points=50000, max_work_bytes=256*1024**2, check=None):
    """Project one SideVu entry into the exact geographic frame of ``scene``.

    The existing payload must already have passed the 3D payload validator.
    This function checks its frame, track identity and remaining point budget
    again; it does not imply permission to combine independent vertical
    references. Gaps and both endpoints of each valid run are retained.
    """
    if (type(max_new_points) is not int or not 2<=max_new_points<=50000 or
            type(max_scene_points) is not int or not 2<=max_scene_points<=50000 or
            type(max_work_bytes) is not int or max_work_bytes<4096):
        raise SceneError('Invalid incremental navigation budget.')
    check=check or (lambda:None);check()
    if (not isinstance(scene,dict) or not isinstance(scene.get('tracks'),list)
            or len(scene['tracks'])>=1000):
        raise SceneError('Invalid existing 3D tracks.')
    if (not isinstance(entry.id,str) or not entry.id or len(entry.id)>1024 or
            entry.profile.modality is not Modality.SIDEVU):
        raise SceneError('A specific SideVu entry is required.')
    ids=[track.get('entry_id') for track in scene['tracks']]
    if entry.id in ids:
        raise SceneError('This SideVu track is already in the scene.')
    try:
        existing=sum(len(track['points']) for track in scene['tracks'])
    except (TypeError,KeyError) as exc:
        raise SceneError('Invalid existing 3D point count.') from exc
    remaining=min(max_new_points,max_scene_points-existing)
    if remaining<2:
        raise SceneError('No remaining 3D navigation point budget.')
    p=entry.profile;c=p.coordinates;n=p.shape[1]
    if n*128+remaining*40>max_work_bytes:
        raise SceneError('Incremental navigation exceeds the working-memory budget.')
    lon0,lat0=scene.get('origin_lon'),scene.get('origin_lat')
    if (type(lon0) not in (int,float) or type(lat0) not in (int,float)
            or not np.isfinite([lon0,lat0]).all() or abs(lon0)>180 or abs(lat0)>90
            or scene.get('local_origin_xy') is not None):
        raise SceneError('A geographic 3D frame is required for SideVu projection.')
    try:
        target=CRS.from_user_input(scene.get('local_crs'))
        if not target.is_projected or any(a.unit_name.lower() not in ('metre','meter') for a in target.axis_info):
            raise ValueError('Target is not a projected metre CRS')
        to_scene=Transformer.from_crs('EPSG:4326',target,always_xy=True,allow_ballpark=False,only_best=True)
        ox,oy=to_scene.transform(lon0,lat0,errcheck=True)
        if not np.isfinite([ox,oy]).all() or abs(ox)>1 or abs(oy)>1:
            raise ValueError('Target CRS does not match the original scene origin')
        source=_source_crs(p,reference)
        valid=c.horizontal_valid.copy()
        if source.is_geographic:
            valid &= (np.abs(c.x)<=180)&(np.abs(c.y)<=90)
        to_geo=Transformer.from_crs(source,'EPSG:4326',always_xy=True,allow_ballpark=False,only_best=True)
        lon,lat=np.full(n,np.nan),np.full(n,np.nan)
        lon[valid],lat[valid]=to_geo.transform(c.x[valid],c.y[valid],errcheck=False)
        valid &= np.isfinite(lon)&np.isfinite(lat)&(np.abs(lon)<=180)&(np.abs(lat)<=90)
        check()
        x,y=np.full(n,np.nan),np.full(n,np.nan)
        x[valid],y[valid]=to_scene.transform(lon[valid],lat[valid],errcheck=False)
        valid &= np.isfinite(x)&np.isfinite(y)
    except (ValueError,TypeError,ProjError,OverflowError) as exc:
        raise SceneError('Cannot project SideVu into the existing scene: '+str(exc)) from exc
    check();runs=_runs(valid)
    if not runs:raise SceneError('No transformable SideVu navigation coordinates.')
    lengths=[b-a for a,b in runs]
    sizes=_allocate(lengths,remaining)
    indices=[np.linspace(a,b-1,int(size),dtype=np.int64) for (a,b),size in zip(runs,sizes)]
    positions=np.concatenate(indices)
    points=np.column_stack((x[positions],y[positions],np.zeros(len(positions))))
    offsets=np.r_[0,np.cumsum([len(idx) for idx in indices])]
    segments=tuple((int(a),int(b)) for a,b in zip(offsets[:-1],offsets[1:]))
    warnings=[]
    original=int(np.count_nonzero(valid))
    if original<len(c.x):warnings.append('Missing or invalid navigation remains separated by gaps.')
    if len(positions)<original:warnings.append('SideVu navigation is reduced for display; source data unchanged.')
    points.setflags(write=False);positions.setflags(write=False);check()
    return IncrementalSideVuTrack(entry.id,p.source,entry.path.name,points,positions,segments,original,tuple(warnings))
