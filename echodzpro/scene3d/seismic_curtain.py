"""Prepare an explicitly referenced seismic curtain with one or two velocities."""
import numpy as np
from echodzpro.domain.coordinates import AxisKind
from echodzpro.domain.profile import Modality
from .geometry import SceneError
from .curtains import build_curtain


def _seismic_curtain_once(profile, track, *, velocity_m_s, reference_z_m,
                    vertical_reference, max_vertices=500_000,
                    max_inspected_samples=100_000_000, check=None, allow_signed_time=False,
                    bottom_ms=None,sediment_velocity_m_s=None, columns_override=None):
    """Convert TWT to relative Z using a one- or trace-local two-layer model.

    The supplied reference is the position of zero TWT, not an inferred water
    level or datum. A second velocity requires a bottom time at each trace;
    no additional velocity variation or migration is inferred.
    The bounded preview samples rows and displayed trace positions. Each
    resulting cell is retained only if every original sample and navigation
    position in its full source rectangle is valid. This is display-only
    nearest-sample reduction, not filtering or scientific resampling.
    """
    if profile.modality != Modality.SEISMICS or profile.source != track.source:
        raise SceneError('The track must belong to the seismic profile.')
    if (not np.isfinite(velocity_m_s) or velocity_m_s <= 0
            or not np.isfinite(reference_z_m)):
        raise SceneError('A finite positive velocity and finite zero-time height are required.')
    axes=[a for a in profile.sample_axes if a.kind == AxisKind.TWO_WAY_TIME]
    if len(axes)!=1:
        raise SceneError('An explicit two-way travel-time axis is required.')
    axis=axes[0]
    positions=np.asarray(track.positions)
    if (positions.ndim!=1 or positions.dtype.kind not in 'iu' or len(positions)!=len(track.points)
            or np.any(positions<0) or np.any(positions>=profile.shape[1])
            or np.any(np.diff(positions)<=0)):
        raise SceneError('Invalid original trace positions.')
    if type(max_vertices) is not int or max_vertices < 4:
        raise SceneError('Invalid curtain display budget.')
    if type(max_inspected_samples) is not int or max_inspected_samples < 4:
        raise SceneError('Invalid curtain work budget.')
    from .seismic_depth import validate_bottom,depth_ms
    bottom=validate_bottom(bottom_ms,sediment_velocity_m_s,profile.shape[1])
    check=check or (lambda: None)
    check()
    ns,nt=profile.shape[0],len(positions)
    if nt < 2 or ns < 2:
        raise SceneError('At least two samples and two navigation positions are required.')
    nr=min(ns,max(2,int(np.sqrt(max_vertices*ns/nt))))
    nc=min(nt,max(2,max_vertices//nr))
    if nr*nc>max_vertices:
        nr=max_vertices//nc
    rows=np.linspace(0,ns-1,nr,dtype=np.int64)
    columns=np.linspace(0,nt-1,nc,dtype=np.int64) if columns_override is None else np.asarray(columns_override,dtype=np.int64)
    if (columns.ndim!=1 or len(columns)<2 or len(columns)>nc or columns[0]<0
            or columns[-1]>=nt or np.any(np.diff(columns)<=0)):
        raise SceneError('Invalid curtain column selection.')
    nc=len(columns)
    traces=positions[columns]
    # Count the full overlapping source rectangles before allocating axis
    # temporaries or scanning data.
    work=(ns+nr)*(int(traces[-1])-int(traces[0])+nc)
    if work > max_inspected_samples:
        raise SceneError('Curtain source inspection exceeds its work budget.')
    times=np.asarray(axis.values,dtype=float)*{'s':1.,'ms':1e-3,'us':1e-6,'ns':1e-9}[axis.unit]
    finite_times=times[np.isfinite(times)]
    if len(finite_times)>1 and np.any(np.diff(finite_times)<=0):
        raise SceneError('Two-way time must increase with sample index.')
    if bottom is None and allow_signed_time:
        z=np.broadcast_to((reference_z_m-times[rows]*velocity_m_s/2)[:,None],(nr,nc))
    else:
        depth=depth_ms(times[rows,None]*1000,velocity_m_s,
            bottom_ms=None if bottom is None else bottom[traces][None,:],sediment_velocity_m_s=sediment_velocity_m_s)
        z=np.broadcast_to(reference_z_m-depth,(nr,nc))
    values=np.asarray(profile.amplitudes[np.ix_(rows,traces)],dtype=float).copy()
    values[~profile.valid_mask[np.ix_(rows,traces)]]=np.nan
    # Only connect preview positions from the same original navigation run.
    run=np.full(nt,-1,dtype=int)
    previous=0
    for start,end in track.segments:
        if not previous<=start<end<=nt:
            raise SceneError('Invalid navigation segment bounds.')
        run[start:end]=start
        previous=end
    segments=[]
    edges=np.r_[0,np.flatnonzero((run[columns][1:] != run[columns][:-1]) | (run[columns][1:] < 0))+1,nc]
    for a,b in zip(edges[:-1],edges[1:]):
        if run[columns[a]] >= 0:
            segments.append((int(a),int(b)))
    check()
    curtain=build_curtain(track.points[columns,:2],z,values,segments,
                          vertical_reference=vertical_reference,max_vertices=max_vertices,check=check,trace_indices=traces)
    # Inspect entire source rectangles, not just the four sampled corners.
    valid=profile.valid_mask
    gps=profile.coordinates.horizontal_valid if profile.coordinates is not None else None
    keep=np.zeros((nr-1,nc-1),dtype=bool)
    for i in range(nr-1):
        check()
        for j in range(nc-1):
            check()
            if run[columns[j]] < 0 or run[columns[j]] != run[columns[j+1]]:
                continue
            left,right=int(traces[j]),int(traces[j+1])
            if bottom is not None and not (np.isfinite(bottom[left:right+1]) & (bottom[left:right+1]>=0)).all():
                continue
            if right-left>1 and gps is None:
                continue
            good=True
            for c in range(left,right+1,8192):
                check()
                if gps is not None and not gps[c:min(c+8192,right+1)].all():
                    good=False
                    break
            for r in range(int(rows[i]),int(rows[i+1])+1,256):
                check()
                stop=min(r+256,int(rows[i+1])+1)
                if not np.isfinite(times[r:stop]).all() or (not allow_signed_time and np.any(times[r:stop] < 0)):
                    good=False
                    break
                for c in range(left,right+1,8192):
                    check()
                    if not valid[r:stop,c:min(c+8192,right+1)].all():
                        good=False
                        break
                if not good:
                    break
            keep[i,j]=good
    if not len(curtain.faces):
        return curtain
    # Each pair of triangles begins with the top-left and top-right index.
    first=curtain.faces[::2,0]
    selected=keep[first//nc,first%nc]
    faces=curtain.faces[np.repeat(selected,2)].copy()
    faces.setflags(write=False)
    from .curtains import Curtain
    return Curtain(curtain.vertices,faces,curtain.amplitudes,curtain.vertical_reference,curtain.trace_indices)


def _curtain_keep(curtain, nrows, ncols):
    """Recover retained rectangular cells from the actual rendered faces."""
    keep=np.zeros((nrows-1,ncols-1),dtype=bool)
    first=curtain.faces[::2,0]
    if len(first):keep[first//ncols,first%ncols]=True
    return keep


def _uniform_navigation_error(positions, xy, columns, check):
    """Measure index-linear XY error on all supplied navigation points."""
    maximum=0.
    for left,right in zip(columns[:-1],columns[1:]):
        for start in range(int(left)+1,int(right),8192):
            check();end=min(start+8192,int(right))
            fraction=(positions[start:end]-positions[left])/(positions[right]-positions[left])
            residual=xy[start:end]-(xy[left]+fraction[:,None]*(xy[right]-xy[left]))
            maximum=max(maximum,float(np.max(np.hypot(residual[:,0],residual[:,1]))))
    return maximum


def seismic_curtain(profile, track, *, velocity_m_s, reference_z_m,
                    vertical_reference, max_vertices=500_000,
                    max_inspected_samples=100_000_000, check=None, allow_signed_time=False,
                    bottom_ms=None,sediment_velocity_m_s=None, adaptive_navigation=False,
                    _capture_uniform=None):
    """Build a conservative curtain, optionally improving its horizontal mesh.

    Adaptive navigation is limited to a single, fully sampled connected GPS
    segment and a single propagation velocity. It compares the actual face
    masks and the maximum index-linear XY error before retaining a candidate.
    Insufficient comparison/work budgets fall back to the original preview.
    The measured error concerns only supplied GPS trace positions, not GPS
    uncertainty, texture quantization, vertical datum or screen pixels.
    """
    check=check or (lambda:None)
    options=dict(velocity_m_s=velocity_m_s,reference_z_m=reference_z_m,
                 vertical_reference=vertical_reference,max_vertices=max_vertices,
                 max_inspected_samples=max_inspected_samples,check=check,
                 allow_signed_time=allow_signed_time,bottom_ms=bottom_ms,
                 sediment_velocity_m_s=sediment_velocity_m_s)
    baseline=_seismic_curtain_once(profile,track,**options)
    if _capture_uniform is not None:_capture_uniform(baseline)
    positions=np.asarray(track.positions)
    nt=len(positions);ns=profile.shape[0]
    if (not adaptive_navigation or bottom_ms is not None or nt<3
            or tuple(track.segments)!=((0,nt),) or np.any(np.diff(positions)!=1)
            or profile.coordinates is None or not profile.coordinates.horizontal_valid[positions].all()):
        return baseline
    points=np.asarray(track.points,dtype=float)
    if points.shape!=(nt,3) or not np.isfinite(points[:,:2]).all():return baseline
    nr=min(ns,max(2,int(np.sqrt(max_vertices*ns/nt))))
    nc=min(nt,max(2,max_vertices//nr))
    if nr*nc>max_vertices:nr=max_vertices//nc
    uniform=np.linspace(0,nt-1,nc,dtype=np.int64)
    # A second full conservative mask scan is allowed only inside the same
    # total source-inspection budget as the original preview.
    work=(ns+nr)*(int(positions[-1])-int(positions[0])+nc)
    # Both meshes coexist until the comparison is complete. Reserve the
    # builder's conservative estimate for each inside its 256 MiB budget.
    if 2*work>max_inspected_samples or 2*nr*nc*200>256*1024**2:return baseline
    from .adaptive_navigation_prototype import select_navigation
    callback_failed=[False]
    def checked():
        try:check()
        except BaseException:
            callback_failed[0]=True
            raise
    try:
        candidate=select_navigation(positions,points[:,:2],track.segments,
                                    max_columns=nc,tolerance_m=0.,check=checked)
    except SceneError:
        if callback_failed[0]:raise
        return baseline
    chosen=candidate.indices
    if np.array_equal(chosen,uniform):return baseline
    uniform_error=_uniform_navigation_error(positions,points[:,:2],uniform,checked)
    if candidate.max_error_m>uniform_error:return baseline
    alternative=_seismic_curtain_once(profile,track,columns_override=chosen,**options)
    from .adaptive_navigation_safe import preserves_visible_support
    try:
        preserved=preserves_visible_support(positions[uniform],_curtain_keep(baseline,nr,nc),
            positions[chosen],_curtain_keep(alternative,nr,len(chosen)),check=checked)
    except SceneError:
        if callback_failed[0]:raise
        return baseline
    return alternative if preserved else baseline
