"""Experimental error-bounded radar texture mesh; not wired to production.

Errors are measured at original trace positions and sample centres. The
caller must provide a full, explicitly referenced navigation track. Missing
samples and navigation never acquire faces. This is a display approximation,
not a resampling of the acquisition or a vertical datum transformation.
"""
from dataclasses import dataclass

import numpy as np

from echodzpro.domain import AxisKind, Modality
from .curtains import build_curtain, Curtain
from .geometry import SceneError
from .radar_texture_prototype import _regular_time_axis, _texture_scale
from .texture_payload import MAX_TEXTURE_ENCODED, MAX_TEXTURE_PIXELS, decode_texture, prepare_texture


@dataclass(frozen=True, slots=True)
class AdaptiveRadarTexture:
    curtain: Curtain
    vertex_ids: np.ndarray
    texture: dict
    sample_rows: np.ndarray
    trace_positions: np.ndarray
    colors: np.ndarray
    levels: tuple[float, float]
    max_horizontal_error_m: float
    max_trace_vertical_error_m: float
    max_sample_vertical_error_m: float
    vertical_reference: str
    note: str


def _positive(value, label):
    if (isinstance(value,(bool,np.bool_)) or not isinstance(value,(int,float,np.integer,np.floating))
            or not np.isfinite(value) or value<=0):
        raise SceneError(label+' must be finite and positive.')
    return float(value)


def _select_curve(indices, xy, shift, xy_limit, z_limit, check, work):
    """Split at largest measured violation; preserve endpoints and order."""
    selected={0,len(indices)-1}; stack=[(0,len(indices)-1)]
    while stack:
        check();a,b=stack.pop()
        if b<=a+1:continue
        work[0]+=b-a-1
        if work[0]>work[1]:raise SceneError('Adaptive refinement exceeds its inspection budget.')
        fraction=(indices[a+1:b]-indices[a])/(indices[b]-indices[a])
        expected=xy[a]+fraction[:,None]*(xy[b]-xy[a])
        horizontal=np.linalg.norm(xy[a+1:b]-expected,axis=1)
        vertical=np.abs(shift[a+1:b]-(shift[a]+fraction*(shift[b]-shift[a])))
        ratio=np.maximum(horizontal/xy_limit,vertical/z_limit)
        where=int(np.argmax(ratio))
        if ratio[where]>1.:
            pivot=a+1+where;selected.add(pivot);stack.extend(((a,pivot),(pivot,b)))
    chosen=np.asarray(sorted(selected),dtype=np.int64)
    max_xy=max_z=0.
    for a,b in zip(chosen[:-1],chosen[1:]):
        check()
        if b<=a+1:continue
        work[0]+=b-a-1
        if work[0]>work[1]:raise SceneError('Adaptive refinement exceeds its inspection budget.')
        fraction=(indices[a+1:b]-indices[a])/(indices[b]-indices[a])
        max_xy=max(max_xy,float(np.max(np.linalg.norm(xy[a+1:b]-(xy[a]+fraction[:,None]*(xy[b]-xy[a])),axis=1))))
        max_z=max(max_z,float(np.max(np.abs(shift[a+1:b]-(shift[a]+fraction*(shift[b]-shift[a]))))))
    return chosen,max_xy,max_z


def _select_rows(z, valid, tolerance, check, work):
    indices=np.flatnonzero(valid)
    if len(indices)<2 or np.any(np.diff(indices)!=1):
        raise SceneError('At least two contiguous physically valid radar samples are required.')
    dummy=np.zeros((len(indices),2),dtype=float)
    selected,_,error=_select_curve(indices,dummy,z[indices],1.,tolerance,check,work)
    return indices[selected],error


def _navigation_runs(profile,track,shifts):
    positions=np.asarray(track.positions)
    xyz=np.asarray(track.points,dtype=float)
    nt=profile.shape[1]
    if (getattr(track,'source',None)!=profile.source or profile.coordinates is None or positions.ndim!=1 or positions.dtype.kind not in 'iu'
            or xyz.shape!=(len(positions),3) or np.any(positions<0) or np.any(positions>=nt)
            or np.any(np.diff(positions)<=0)):
        raise SceneError('A valid explicit full-navigation track is required.')
    valid=profile.coordinates.horizontal_valid
    good=np.isfinite(xyz[:,:2]).all(axis=1) & valid[positions] & np.isfinite(shifts[positions])
    runs=[]; previous=0
    for pair in track.segments:
        if len(pair)!=2 or any(type(v) is not int for v in pair):raise SceneError('Invalid navigation segments.')
        start,end=pair
        if not previous<=start<end<=len(positions):raise SceneError('Invalid navigation segments.')
        previous=end
        # Reject an already-decimated run: intermediate local XY is unknown.
        if np.any(np.diff(positions[start:end])!=1):
            raise SceneError('Adaptive radar texture requires undecimated navigation within each connected segment.')
        flags=good[start:end]; transitions=np.diff(np.r_[False,flags,False].astype(int))
        for a,b in zip(np.flatnonzero(transitions==1),np.flatnonzero(transitions==-1)):
            if b-a>=2:runs.append(np.arange(start+a,start+b,dtype=np.int64))
    if not runs:raise SceneError('No connected valid radar navigation is available.')
    return positions,xyz,runs


def _mask_texture_holes(profile,texture,vertex_count,prefix,represented,valid_rows,first,last,check):
    """Conservatively mask texels whose support could cross missing data.

    The support extends one full raster interval in each direction, wider
    than nearest-neighbour support. It can remove additional display pixels
    near gaps rather than painting an unlocated or absent observation.
    """
    import base64
    import zlib
    pixels,_,scale=decode_texture(texture,vertex_count)
    pixels=pixels.copy();height,width=pixels.shape;ns,nt=profile.shape
    rows=np.linspace(0,ns-1,height,dtype=np.int64)
    cols=np.linspace(first,last,width,dtype=np.int64)
    row_radius=max(1,int(np.ceil((ns-1)/(height-1))))
    col_radius=max(1,int(np.ceil((last-first)/(width-1))))
    r0=np.maximum(rows-row_radius,0);r1=np.minimum(rows+row_radius+1,ns)
    c0=np.maximum(cols-col_radius,0);c1=np.minimum(cols+col_radius+1,nt)
    check()
    missing=(prefix[r1[:,None],c1].astype(np.int64)-prefix[r0[:,None],c1].astype(np.int64)
             -prefix[r1[:,None],c0].astype(np.int64)+prefix[r0[:,None],c0].astype(np.int64))
    nav=np.r_[0,np.cumsum(~represented,dtype=np.int64)]
    vertical=np.r_[0,np.cumsum(~valid_rows,dtype=np.int64)]
    bad=(missing>0) | ((nav[c1]-nav[c0])>0)[None,:] | ((vertical[r1]-vertical[r0])>0)[:,None]
    pixels[bad]=np.nan
    remaining=np.isfinite(pixels)
    if not remaining.any():raise SceneError('No texture pixels remain after conservative gap masking.')
    sample=np.asarray(profile.amplitudes[np.ix_(rows,cols)],dtype=float)
    with np.errstate(over='ignore',invalid='ignore'):
        saturated=int(np.count_nonzero(remaining & (np.abs(sample/scale)>65504.)))
    encoded=base64.b64encode(zlib.compress(pixels.astype('<f2',copy=False).tobytes(),3)).decode('ascii')
    if len(encoded)>MAX_TEXTURE_ENCODED:raise SceneError('Masked radar texture exceeds its encoded budget.')
    check()
    return dict(texture,data=encoded,saturated=saturated),int(np.count_nonzero(bad))


def prepare_adaptive_radar_texture(profile, track, *, velocity_m_s, colors, levels, mode,
        zero_ns=None, offset_m=0., delay_mode=None, delay_provenance=None,
        surface_ns=None, surface_provenance=None, max_horizontal_error_m=.25,
        max_vertical_error_m=.05, max_vertices=50000, max_pixels=120000,
        max_work_bytes=256*1024**2, max_source_samples=100_000_000,
        max_refinement_work=10_000_000, check=None):
    """Bound approximation error on every native sample/trace used by a cell."""
    check=check or (lambda:None)
    velocity=_positive(velocity_m_s,'Radar velocity')
    xy_limit=_positive(max_horizontal_error_m,'Horizontal error bound')
    z_limit=_positive(max_vertical_error_m,'Vertical error bound')
    if (type(max_vertices) is not int or not 4<=max_vertices<=500000 or
            type(max_pixels) is not int or not 4<=max_pixels<=MAX_TEXTURE_PIXELS or
            type(max_work_bytes) is not int or max_work_bytes<4096 or
            type(max_source_samples) is not int or max_source_samples<4 or
            type(max_refinement_work) is not int or max_refinement_work<4):
        raise SceneError('Invalid adaptive mesh budget.')
    if (isinstance(offset_m,(bool,np.bool_)) or not isinstance(offset_m,(int,float,np.integer,np.floating))
            or not np.isfinite(offset_m) or offset_m<0):
        raise SceneError('A finite nonnegative antenna separation is required.')
    lut=np.asarray(colors);bounds=np.asarray(levels,dtype=float)
    if (lut.dtype!=np.uint8 or lut.ndim!=2 or lut.shape[1]!=3 or not 2<=len(lut)<=4096
            or bounds.shape!=(2,) or not np.isfinite(bounds).all() or bounds[0]>=bounds[1]):
        raise SceneError('An explicit uint8 RGB palette and increasing levels are required.')
    _regular_time_axis(profile)
    axis=next(a for a in profile.sample_axes if a.kind==AxisKind.TWO_WAY_TIME)
    times=np.asarray(axis.values,dtype=float)*{'s':1e9,'ms':1e6,'us':1e3,'ns':1.}[axis.unit]
    if not np.isfinite(times).all():raise SceneError('Radar time conversion is not finite.')
    ns,nt=profile.shape
    if ns*nt>max_source_samples or ns*nt*12+max_vertices*200+max_pixels*64>max_work_bytes:
        raise SceneError('Adaptive radar texture exceeds its working-memory or inspection budget.')
    factor=velocity*1e-9/2.;shifts=np.zeros(nt,dtype=float)
    if profile.modality is Modality.GPR:
        if delay_mode is not None or surface_ns is not None or surface_provenance is not None:
            raise SceneError('Airborne options do not apply to ground radar.')
        if mode=='instrument_relative':
            if zero_ns is not None or offset_m!=0:raise SceneError('Instrument-relative GPR requires unknown zero and zero offset.')
            zero=0.; reference='Instrument-relative equivalent distance; not physical depth or vertical datum'
        elif mode=='physical':
            if zero_ns is None or isinstance(zero_ns,(bool,np.bool_)) or not np.isfinite(zero_ns):
                raise SceneError('Physical GPR requires an explicit finite time zero.')
            zero=float(zero_ns);reference='Relative GPR depth from explicit time zero; not an absolute vertical datum'
        else:raise SceneError('Choose a documented GPR reference mode.')
        path=(times-zero)*velocity*1e-9
        valid_row=np.isfinite(path)&(path>=offset_m)&(times>=zero)
        base=np.full(ns,np.nan,dtype=float)
        # Numerically stable equivalent of 0.5*sqrt(path**2-offset**2).
        base[valid_row]=-.5*np.sqrt(path[valid_row]-offset_m)*np.sqrt(path[valid_row]+offset_m)
    elif profile.modality is Modality.AIRBORNE:
        if mode!='airborne' or zero_ns is not None or offset_m!=0:
            raise SceneError('Airborne data require their own reference mode.')
        if delay_mode not in ('stored_axis','add_header_delay') or not isinstance(delay_provenance,str) or not delay_provenance.strip():
            raise SceneError('An explicit delay interpretation and provenance are required.')
        if delay_mode=='add_header_delay':
            if not profile.trace_headers or len(profile.trace_headers)!=nt*154:
                raise SceneError('Per-trace ReflexW delay headers are unavailable.')
            from echodzpro.readers.radar_reflex import trace_geometry
            delays=trace_geometry(np.frombuffer(profile.trace_headers,dtype=np.uint8).reshape(-1,154))['delay_ns']
            if not np.isfinite(delays).all():raise SceneError('Nonfinite per-trace delay is unsupported.')
            shifts=-np.asarray(delays,dtype=float)*factor
        if surface_ns is not None:
            if not isinstance(surface_provenance,str) or not surface_provenance.strip():
                raise SceneError('An explicit surface reference provenance is required.')
            surface=np.asarray(surface_ns,dtype=float)
            if surface.shape!=(nt,) or np.isinf(surface).any():raise SceneError('Invalid surface reference.')
            shifts=surface*factor  # Header delay cancels from the stored-axis difference.
            reference='Airborne surface-relative equivalent distance; not elevation or topographic correction'
        else:
            if surface_provenance is not None:raise SceneError('Surface provenance requires a surface reference.')
            reference='Airborne signed instrumental equivalent distance; not physical depth, topography or vertical datum'
        base=-times*factor;valid_row=np.isfinite(base)
    else:raise SceneError('Only GPR and airborne radar are supported.')
    check()
    work=[0,max_refinement_work]
    rows,row_error=_select_rows(base,valid_row,z_limit,check,work)
    positions,xyz,runs=_navigation_runs(profile,track,shifts)
    selected=[];segments=[];max_xy=max_shift=0.;represented=np.zeros(nt,dtype=bool)
    for run in runs:
        represented[positions[run]]=True
        local,xy_error,shift_error=_select_curve(positions[run],xyz[run,:2],shifts[positions[run]],xy_limit,z_limit,check,work)
        begin=len(selected);selected.extend(run[local].tolist());segments.append((begin,len(selected)))
        max_xy=max(max_xy,xy_error);max_shift=max(max_shift,shift_error)
    selected=np.asarray(selected,dtype=np.int64);traces=positions[selected]
    if row_error+max_shift>z_limit*(1.+1e-12):
        raise SceneError('Combined radar vertical approximation exceeds the requested error bound.')
    if len(rows)*len(traces)>max_vertices:
        raise SceneError(f'Adaptive radar mesh requires {len(rows)*len(traces)} vertices; budget is {max_vertices}.')
    z=base[rows,None]+shifts[traces][None,:]
    values=np.asarray(profile.amplitudes[np.ix_(rows,traces)],dtype=float).copy()
    values[~profile.valid_mask[np.ix_(rows,traces)]]=np.nan
    curtain=build_curtain(xyz[selected,:2],z,values,segments,vertical_reference=reference,
                          max_vertices=max_vertices,trace_indices=traces,check=check)
    # Conservative integral mask removes every cell containing any missing
    # original amplitude, including samples skipped by the display mesh.
    if ns*nt>=np.iinfo(np.uint32).max:raise SceneError('Radar mask inspection exceeds integer budget.')
    prefix=np.zeros((ns+1,nt+1),dtype=np.uint32)
    prefix[1:,1:]=(~profile.valid_mask)|(~np.isfinite(profile.amplitudes))
    check()
    np.cumsum(prefix,axis=0,dtype=np.uint32,out=prefix)
    check()
    np.cumsum(prefix,axis=1,dtype=np.uint32,out=prefix)
    check()
    first=curtain.faces[::2,0];ri=first//len(traces);ci=first%len(traces)
    r0=rows[ri];r1=rows[ri+1]+1;c0=traces[ci];c1=traces[ci+1]+1
    counts=(prefix[r1,c1].astype(np.int64)-prefix[r0,c1].astype(np.int64)
            -prefix[r1,c0].astype(np.int64)+prefix[r0,c0].astype(np.int64))
    faces=curtain.faces[np.repeat(counts==0,2)].copy();faces.setflags(write=False)
    curtain=Curtain(curtain.vertices,faces,curtain.amplitudes,curtain.vertical_reference,curtain.trace_indices)
    if not len(faces):raise SceneError('No valid connected radar cells remain.')
    ids=np.unique(faces.ravel())
    texture=prepare_texture(profile,curtain,ids,track=track,scale=_texture_scale(profile),max_pixels=max_pixels,check=check)
    texture,masked_texels=_mask_texture_holes(profile,texture,len(ids),prefix,represented,valid_row,
                                              int(traces[0]),int(traces[-1]),check)
    # The generic raster uses a uniform grid, but adaptive mesh rows are not
    # uniformly selected. Preserve their actual source indices in the UVs.
    texture['uv']=np.round(np.column_stack(((traces[ids%len(traces)]-traces[0])/(traces[-1]-traces[0]),
                                          rows[ids//len(traces)]/(ns-1))),6).tolist()
    for value in (ids,rows,traces):value.setflags(write=False)
    copied=lut.copy();copied.setflags(write=False)
    note=('Mesh geometry error measured at native sample centres and trace positions; '
          'texture is nearest-sampled and quantized, with its own resolution limit. '
          'Source unchanged; no inferred elevation, datum or topographic correction.')
    if profile.modality is Modality.AIRBORNE:
        note+=' Delay interpretation: '+delay_provenance.strip()+'.'
        if surface_ns is not None:note+=' Surface reference: '+surface_provenance.strip()+'.'
    if texture['saturated']:note+=' Extreme texture values saturated for display.'
    if masked_texels:note+=f' {masked_texels} texels conservatively masked around missing data or navigation.'
    return AdaptiveRadarTexture(curtain,ids,texture,rows,traces,copied,tuple(map(float,bounds)),
                                max_xy,max_shift,row_error,reference,note)
