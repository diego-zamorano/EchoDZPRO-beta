"""Explicit interpretation of RSD recorded-bottom metadata for 3D."""
from dataclasses import dataclass
import numpy as np

from echodzpro.domain.profile import Modality
from .geometry import SceneError


@dataclass(frozen=True,slots=True)
class RecordedBottomLine:
    vertices: np.ndarray
    segments: tuple
    positions: np.ndarray
    vertical_reference: str
    provenance: str


def recorded_bottom_line(profile,track,*,interpretation,check=None,max_work_bytes=128*1024**2):
    """Build an opt-in relative line while retaining source gaps.

    ``interpretation`` must be ``depth_below_transducer`` only after the
    operator confirms that convention for the recording. No sound-speed
    correction, draft, common water level, or vertical datum is inferred.
    Values outside valid ping/sample support and missing navigation are gaps.
    Display decimation cannot connect across an omitted invalid source ping.
    """
    if interpretation!='depth_below_transducer':
        raise SceneError('Confirm the recorded-depth convention before creating a relative bottom line.')
    if profile.modality not in (Modality.TRADITIONAL,Modality.CLEARVU) or profile.source!=track.source:
        raise SceneError('A matching Traditional or ClearVu profile is required.')
    if profile.ping_depth is None or profile.coordinates is None:
        raise SceneError('Recorded depth and navigation are required.')
    positions=np.asarray(track.positions);points=np.asarray(track.points,dtype=float)
    n=profile.shape[1]
    if (type(max_work_bytes) is not int or max_work_bytes<4096 or n*32+len(points)*80>max_work_bytes):
        raise SceneError('Recorded-bottom preview exceeds its memory budget.')
    if (positions.ndim!=1 or positions.dtype.kind not in 'iu' or len(positions)!=len(points)
            or points.shape!=(len(positions),3) or np.any(positions<0) or np.any(positions>=n)
            or np.any(positions[1:]<=positions[:-1])):
        raise SceneError('Invalid recorded-bottom navigation mapping.')
    check=check or (lambda:None);check()
    ping=profile.ping_depth;depth=np.asarray(ping.bottom,dtype=float)
    if depth.shape!=(n,):raise SceneError('Recorded-bottom metadata length differs from the profile.')
    valid=np.isfinite(depth)&(depth>0)&profile.coordinates.horizontal_valid
    mask=profile.valid_mask
    for j in np.flatnonzero(valid):
        if j%256==0:check()
        sample=ping.sample_position(int(j),float(depth[j]))
        if sample is None:valid[j]=False;continue
        nearest=round(sample)
        if abs(sample-nearest)<=1e-9:sample=float(nearest)
        lo,hi=int(np.floor(sample)),int(np.ceil(sample))
        if not (mask[lo,j] and mask[hi,j]):valid[j]=False
    selected=valid[positions]&np.isfinite(points[:,:2]).all(axis=1)
    vertices=np.column_stack((points[:,:2],-depth[positions]));vertices[~selected]=np.nan
    runs=[]
    previous_end=0
    for start,end in track.segments:
        if not previous_end<=start<end<=len(positions):raise SceneError('Invalid navigation segments.')
        previous_end=end
        active=None
        for j in range(start,end):
            if j%256==0:check()
            if not selected[j]:
                if active is not None:runs.append((active,j));active=None
                continue
            if active is None:active=j
            if j+1<end and selected[j+1] and not valid[positions[j]:positions[j+1]+1].all():
                runs.append((active,j+1));active=None
        if active is not None:runs.append((active,end))
    if not runs:raise SceneError('No supported recorded-bottom values with navigation are available.')
    out_positions=positions.copy()
    for value in (vertices,out_positions):value.setflags(write=False)
    check()
    return RecordedBottomLine(vertices,tuple(runs),out_positions,
        'User-confirmed depth below transducer; relative, not an elevation or vertical datum',
        'Instrument-recorded bottom; depth convention confirmed by user; no draft, water level or datum correction')


def place_recorded_bottom_line(line,*,transducer_elevation_m,transducer_datum,terrain_datum,provenance,check=None):
    """Return a separately placed line using a documented constant transducer height.

    The supplied elevation belongs to this line, not to other recordings. The
    operation performs no datum transformation and does not infer draft, water
    level, or per-ping motion. Unsupported vertices and segment gaps are kept.
    """
    from .vertical import place_navigation
    if not isinstance(line,RecordedBottomLine):
        raise SceneError('A recorded-bottom line is required.')
    vertices=np.asarray(line.vertices,dtype=float)
    if vertices.ndim!=2 or vertices.shape[1]!=3 or len(vertices)!=len(line.positions):
        raise SceneError('Invalid recorded-bottom line geometry.')
    if len(vertices)>50000:raise SceneError('Recorded-bottom placement exceeds its display budget.')
    check=check or (lambda:None);check()
    placement=place_navigation(np.zeros((1,3)),elevation_m=transducer_elevation_m,
        navigation_datum=transducer_datum,terrain_datum=terrain_datum,provenance=provenance)
    result=vertices.copy()
    finite=np.isfinite(vertices).all(axis=1)
    if not finite.any() or np.any(vertices[finite,2]>=0):
        raise SceneError('Recorded-bottom depths must be finite and below the transducer.')
    result[finite,2]+=float(placement.points[0,2])
    if not np.isfinite(result[finite]).all():raise SceneError('Invalid placed bottom geometry.')
    result.setflags(write=False)
    positions=np.array(line.positions,copy=True);positions.setflags(write=False)
    check()
    return RecordedBottomLine(result,line.segments,positions,
        f'User-declared {placement.reference} datum; constant transducer elevation {float(placement.points[0,2]):g} m',
        line.provenance+f'; user-declared constant transducer elevation; source: {placement.provenance}; no datum conversion')
