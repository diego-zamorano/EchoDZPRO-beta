"""Convert a previously georeferenced SideVu plan to bounded 3D points."""
from dataclasses import dataclass
import numpy as np
from pyproj import CRS, Transformer
from .geometry import SceneError


@dataclass(frozen=True, slots=True)
class SideVuPoints:
    points: np.ndarray
    amplitudes: np.ndarray
    vertical_reference: str
    depth_method: str


def sidevu_plan_points(plan, scene, *, elevation_m, vertical_reference, max_points=250000, check=None):
    """Place occupied plan pixels on an explicit constant-height display plane.

    This renders independent points, never triangles, so missing pixels cannot
    be filled by interpolation. ``plan`` must come from project_sidevu and
    retain its documented bottom/depth method. Heights are a display placement,
    not measured bathymetry; source data and raster remain unchanged.
    """
    if scene.origin_lon is None or scene.origin_lat is None:
        raise SceneError('A geographic scene reference is required for a SideVu plan.')
    if not isinstance(vertical_reference,str) or not vertical_reference.strip():
        raise SceneError('A documented vertical reference is required.')
    if isinstance(elevation_m,bool) or not np.isfinite(elevation_m):
        raise SceneError('A finite explicit plan elevation is required.')
    if type(max_points) is not int or not 1<=max_points<=500000:
        raise SceneError('Invalid SideVu point budget.')
    info=plan.info
    if not isinstance(info,dict) or not info.get('depth_method'):
        raise SceneError('SideVu plan requires documented bottom depth provenance.')
    values=np.asarray(plan.data)
    if values.ndim!=2 or values.size>8_000_000:
        raise SceneError('Invalid or oversized SideVu plan.')
    check=check or (lambda: None);check()
    rows,cols=np.nonzero(np.isfinite(values))
    if not len(rows) or len(rows)>max_points:
        raise SceneError('No occupied SideVu pixels or point budget exceeded.')
    a=plan.transform
    x=a.c+(cols+.5)*a.a+(rows+.5)*a.b
    y=a.f+(cols+.5)*a.d+(rows+.5)*a.e
    transformer=Transformer.from_crs(CRS.from_user_input(plan.crs),CRS.from_user_input(scene.local_crs),
                                     always_xy=True,allow_ballpark=False,only_best=True)
    x,y=transformer.transform(x,y,errcheck=True)
    points=np.column_stack((x,y,np.full(len(rows),float(elevation_m))))
    amplitudes=np.asarray(values[rows,cols],dtype=np.float64).copy()
    if not np.isfinite(points).all():
        raise SceneError('SideVu plan contains untransformable positions.')
    points.setflags(write=False);amplitudes.setflags(write=False);check()
    return SideVuPoints(points,amplitudes,vertical_reference.strip(),str(info['depth_method']))


def sidevu_payload(channels, *, max_points=40000, max_bytes=8*1024**2, check=None):
    """Serialize named port/starboard point sets without reducing or filling gaps."""
    import json
    if type(max_points) is not int or not 1<=max_points<=250000 or type(max_bytes) is not int or not 1024<=max_bytes<=16*1024**2:
        raise SceneError('Invalid SideVu serialization budget.')
    check=check or (lambda:None)
    if not isinstance(channels,dict) or not channels or not set(channels).issubset({'Port','Starboard'}):
        raise SceneError('SideVu channels must be named Port or Starboard.')
    out=[];total=0
    for side, cloud in channels.items():
        check()
        if not isinstance(cloud,SideVuPoints) or not cloud.vertical_reference or not cloud.depth_method:
            raise SceneError('Explicit SideVu references are required.')
        xyz=np.asarray(cloud.points);amplitudes=np.asarray(cloud.amplitudes)
        if xyz.ndim!=2 or xyz.shape[1]!=3 or amplitudes.shape!=(len(xyz),) or not np.isfinite(xyz).all() or not np.isfinite(amplitudes).all():
            raise SceneError('Invalid SideVu points or intensity.')
        total+=len(xyz)
        if total>max_points:raise SceneError('Combined SideVu point budget exceeded.')
        out.append(dict(side=side,points=xyz.tolist(),amplitudes=amplitudes.tolist(),
                        vertical_reference=cloud.vertical_reference,depth_method=cloud.depth_method))
    if len(json.dumps(out,allow_nan=False,separators=(',',':')).encode())>max_bytes:
        raise SceneError('SideVu transfer budget exceeded.')
    check();return out
