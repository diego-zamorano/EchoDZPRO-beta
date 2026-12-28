"""Bounded spatial resampling, with explicit navigation gaps and provenance.

Distances bridging missing GPS are straight-line lower bounds, not recovered
paths. Samples, coordinates and trace metadata are never interpolated across
those gaps or across a step exceeding the chosen GPS-gap threshold.
"""
from dataclasses import dataclass
import hashlib
import json
import math
import numpy as np
from pyproj import CRS

from .distances import _coordinates_distance, geodesic_inverse
from .domain import Axis, AxisKind, Modality, NativeCoordinates, Profile, SourceIdentity
from .domain.arrays import decode_grid, grid_snapshots
from .readers.io import CancellationToken


@dataclass(frozen=True)
class EquidistantResult:
    profile: Profile
    left: np.ndarray
    right: np.ndarray
    weights: np.ndarray
    nominal_distance: np.ndarray
    source_sha256: str
    source_stream: str
    source_records: np.ndarray
    source_trace_headers: bytes | None
    source_header_sha256: str | None
    source_header_sources: tuple | None
    source_navigation_sha256: str | None
    method: str
    spacing_m: float
    max_gap_m: float
    note: str


def make_equidistant(profile, spacing_m, method, *, source_crs=None, max_gap_m=50.,
                     budget=1024**3, cache_directory=None, token=None, progress=None, data=None):
    """Create a new profile; native originals and their sample IDs are unchanged.

    ``nearest`` selects a native trace. ``linear`` blends corresponding valid
    samples only. Unknown-position intervals become fully invalid traces.
    Leading and trailing GPS gaps each retain an unlocated blank trace.
    """
    token=token or CancellationToken()
    if profile.modality not in (Modality.SEISMICS,Modality.GPR,Modality.AIRBORNE):
        raise ValueError('Equidistant traces require seismic or radar data.')
    if method not in ('nearest','linear'):raise ValueError('Choose nearest or linear interpolation.')
    if isinstance(spacing_m,bool) or isinstance(max_gap_m,bool):raise ValueError('Distances must be positive.')
    spacing_m,max_gap_m=float(spacing_m),float(max_gap_m)
    if not math.isfinite(spacing_m) or not math.isfinite(max_gap_m) or min(spacing_m,max_gap_m)<=0:
        raise ValueError('Trace spacing and maximum GPS gap must be positive.')
    if type(budget) is not int or budget<=0:raise ValueError('A positive memory budget is required.')
    if profile.segy_delays_ms is not None:
        raise ValueError('Variable-delay SEG-Y requires verified time alignment before resampling.')
    if profile.trace_headers is not None:
        from .readers.radar_reflex import trace_geometry
        h=np.frombuffer(profile.trace_headers,dtype=np.uint8).reshape(-1,154)
        delay=trace_geometry(h)['delay_ns']
        if not np.isfinite(delay).all() or np.any(np.abs(delay)>1e-9):
            raise ValueError('ReflexW per-trace delays require verified time alignment before resampling.')
    source_data=profile.amplitudes if data is None else np.asarray(data)
    if source_data.shape!=profile.shape or source_data.dtype.kind not in 'iuf':
        raise ValueError('Processed samples must match the source grid.')
    dtype=source_data.dtype if method=='nearest' else np.dtype(np.float64)
    ns=profile.shape[0]
    def needed(count):
        scratch=ns*min(64,count)*64+count*512+8*1024**2
        return scratch+(0 if cache_directory is not None else 2*ns*count*(dtype.itemsize+1))
    c=profile.coordinates
    if c is None:raise ValueError('Measured GPS or metric coordinates are required.')
    try:
        native_crs=CRS.from_user_input(c.crs) if c.crs else None
        requested_crs=CRS.from_user_input(source_crs) if source_crs else None
    except (ValueError,RuntimeError) as exc:
        raise ValueError('Invalid coordinate reference.') from exc
    if native_crs and requested_crs and not native_crs.equals(requested_crs):
        raise ValueError('Requested coordinate reference conflicts with source coordinates.')
    reference=native_crs or requested_crs
    if c.x_unit==c.y_unit=='deg':
        if reference is None or not reference.is_geographic:
            raise ValueError('Geographic coordinates require an explicitly resolved geographic CRS.')
    elif c.x_unit==c.y_unit and c.x_unit in ('m','km','ft') and reference is not None:
        expected={'m':1.,'km':1000.,'ft':.3048}[c.x_unit]
        if not reference.is_projected or any(abs(a.unit_conversion_factor-expected)>1e-9 for a in reference.axis_info[:2]):
            raise ValueError('Coordinate units do not match the projected reference.')
    observed=np.flatnonzero(c.horizontal_valid)
    if len(observed)<2:raise ValueError('At least two measured navigation fixes are required.')
    distances,note=_coordinates_distance(c,observed,source_crs)
    if distances is None:raise ValueError('A valid coordinate reference and metric navigation are required: '+note)
    total=float(distances[-1])
    if not math.isfinite(total) or total<=0:raise ValueError('Navigation must cover a nonzero distance.')
    steps=np.diff(distances)
    gaps=(np.diff(observed)>1)|(steps>max_gap_m)
    count=int(math.floor(total/spacing_m+1e-10))+1
    if count<1 or count>2_000_000 or needed(count)>budget:
        raise ValueError('Requested spacing exceeds the output trace or memory budget.')
    grid=np.arange(count,dtype=float)*spacing_m
    # At least one explicit NoData trace must survive every missing-GPS interval,
    # even when the nominal grid skips across that interval.
    inserted=[]
    for i in np.flatnonzero(gaps):
        a,b=distances[i],distances[i+1]
        at=int(np.searchsorted(grid,a+1e-9,side='right'))
        if at>=len(grid) or grid[at]>=b-1e-9:
            inserted.append((a+b)/2.)
    forced=np.zeros(len(grid),dtype=bool)
    if inserted:
        joined=np.r_[grid,inserted]
        flags=np.r_[forced,np.ones(len(inserted),dtype=bool)]
        order=np.argsort(joined,kind='stable')
        grid,forced=joined[order],flags[order]
    if observed[0]>0:grid=np.r_[np.nan,grid];forced=np.r_[True,forced]
    if observed[-1]<profile.shape[1]-1:grid=np.r_[grid,np.nan];forced=np.r_[forced,True]
    n=len(grid)
    if n>2_000_000 or needed(n)>budget:
        raise ValueError('Requested spacing exceeds the output trace or memory budget.')
    left=np.full(n,-1,dtype=np.int64);right=left.copy();weight=np.zeros(n,dtype=float)
    for k,value in enumerate(grid):
        if k%4096==0:token.check()
        if forced[k] or not np.isfinite(value):continue
        i=int(np.searchsorted(distances,value,side='left'))
        if i<len(distances) and math.isclose(float(distances[i]),float(value),rel_tol=0,abs_tol=1e-9):
            left[k]=right[k]=observed[i];continue
        if i==0 or i>=len(distances) or gaps[i-1]:continue
        a,b=float(distances[i-1]),float(distances[i])
        if b<=a:continue
        w=(value-a)/(b-a)
        if method=='nearest':
            j=observed[i-1] if w<=.5 else observed[i]
            left[k]=right[k]=j
        else:
            left[k],right[k],weight[k]=observed[i-1],observed[i],w
    token.check()
    raw=decode_grid((ns,n),dtype,cache_directory)
    valid=decode_grid((ns,n),bool,cache_directory);raw[:]=0.;valid[:]=False
    size=max(1,min(64,1_000_000//ns))
    for start in range(0,n,size):
        token.check();stop=min(n,start+size)
        good=np.flatnonzero(left[start:stop]>=0)
        if len(good):
            l=left[start:stop][good];r=right[start:stop][good];w=weight[start:stop][good]
            native_a=source_data[:,l];ok=profile.valid_mask[:,l]&np.isfinite(native_a)
            if method=='nearest':
                out=native_a
            else:
                native_b=source_data[:,r];between=l!=r
                if source_data.dtype.kind in 'iu' and (np.any(np.abs(native_a.astype(float))>2**53) or
                                                        np.any(np.abs(native_b.astype(float))>2**53)):
                    raise ValueError('Integer samples exceed exact Float64 interpolation precision.')
                a=np.asarray(native_a,dtype=np.float64);b=np.asarray(native_b,dtype=np.float64)
                if between.any():ok[:,between]&=profile.valid_mask[:,r[between]]&np.isfinite(b[:,between])
                with np.errstate(over='ignore',invalid='ignore'):
                    out=a*(1-w[None,:])+b*w[None,:]
                if np.any(ok&~np.isfinite(out)):raise ValueError('Interpolated amplitudes exceed Float64 range.')
            raw[:,start+good]=np.where(ok,out,np.zeros((),dtype=out.dtype));valid[:,start+good]=ok
        if progress:progress('Resampling equidistant traces',stop,n)
    token.check()
    located=left>=0;x=np.full(n,np.nan);y=x.copy();z=x.copy() if c.z is not None else None
    ids=np.flatnonzero(located);l=left[ids];r=right[ids];w=weight[ids]
    if c.x_unit==c.y_unit=='deg':
        crs=CRS.from_user_input(source_crs or c.crs)
        geod=crs.get_geod()
        az,_,span=geodesic_inverse(geod,c.x[l],c.y[l],c.x[r],c.y[r])
        if len(ids)==1:
            xx,yy,_=geod.fwd(float(c.x[l[0]]),float(c.y[l[0]]),float(az[0]),float(span[0]*w[0]))
            xx,yy=np.asarray([xx]),np.asarray([yy])
        else:
            xx,yy,_=geod.fwd(c.x[l],c.y[l],az,span*w)
        # Exact native coordinates for selected traces, including ties.
        exact=l==r;xx=np.asarray(xx);yy=np.asarray(yy)
        xx[exact]=c.x[l[exact]];yy[exact]=c.y[l[exact]]
        x[ids],y[ids]=xx,yy
    else:
        x[ids]=c.x[l]*(1-w)+c.x[r]*w;y[ids]=c.y[l]*(1-w)+c.y[r]*w
    if z is not None:
        ok=np.isfinite(c.z[l])&np.isfinite(c.z[r])
        z[ids[ok]]=c.z[l[ok]]*(1-w[ok])+c.z[r[ok]]*w[ok]
    coords=NativeCoordinates(x,y,x_unit=c.x_unit,y_unit=c.y_unit,crs=c.crs or source_crs,
                             z=z,z_unit=c.z_unit,vertical_reference=c.vertical_reference)
    actual=np.full(n,np.nan)
    if method=='nearest':
        source_dist=np.full(profile.shape[1],np.nan);source_dist[observed]=distances
        actual[ids]=source_dist[left[ids]]
    else:actual[ids]=grid[ids]
    axes=[Axis(AxisKind.DISTANCE,actual,'m','Along observed fixes; straight-line lower bound across GPS gaps')]
    for axis in profile.trace_axes:
        if axis.kind==AxisKind.DISTANCE:continue
        values=np.full(n,np.nan);a=axis.values[l];b=axis.values[r]
        ok=np.isfinite(a)&np.isfinite(b)
        if axis.kind==AxisKind.ACQUISITION_TIME:
            # Wrapped clocks (e.g. midnight) cannot be linearly blended
            # without an explicit date/unwrapping reference.
            ok &= (l==r)|(b>=a)
        values[ids[ok]]=a[ok]*(1-w[ok])+b[ok]*w[ok]
        reference=(axis.reference or '') + ('; interpolated from adjacent traces' if method=='linear' else '; selected source traces')
        axes.append(Axis(axis.kind,values,axis.unit,reference.strip('; ')))
    digest=hashlib.sha256(json.dumps({'source':profile.source.sha256,'stream':profile.source.stream,
        'method':method,'spacing_m':spacing_m,'max_gap_m':max_gap_m,'crs':c.crs or source_crs,
        'navigation_sha256':profile.navigation_sha256,'header_sha256':profile.companion_sha256,
        'header_sources':profile.trace_header_sources,'unit':profile.amplitude_unit,
        'axes':[(str(a.kind),a.unit,a.reference) for a in (*profile.sample_axes,*axes)]},sort_keys=True).encode())
    # Identity includes geometry, mapping, and calibrated axes as well as data;
    # a different navigation attachment must not alias an earlier product.
    for values in (profile.record_ids,left,right,weight,grid,x,y,z,
                   *(axis.values for axis in (*profile.sample_axes,*axes))):
        if values is None:continue
        array=np.asarray(values)
        dtype='<i8' if array.dtype.kind in 'iu' else '<f8'
        digest.update(np.asarray(array,dtype=dtype).tobytes())
    for start in range(0,n,size):
        token.check();stop=min(n,start+size)
        digest.update(np.ascontiguousarray(raw[:,start:stop]).tobytes())
        digest.update(np.ascontiguousarray(valid[:,start:stop]).tobytes())
    snapshots=grid_snapshots(raw,valid,cache_directory,8*1024**2,token.check)
    product=Profile(source=SourceIdentity(digest.hexdigest(),'equidistant:'+str(profile.modality).lower().replace(' ','-')),
                    modality=profile.modality,amplitudes=snapshots[0],valid_mask=snapshots[1],
                    record_ids=np.arange(1,n+1),amplitude_unit=profile.amplitude_unit,
                    sample_axes=profile.sample_axes,trace_axes=axes,coordinates=coords)
    for a in (left,right,weight,grid):a.flags.writeable=False
    note=('GPS gaps and unverified jumps remain NoData; straight-line distance across gaps is only a lower bound. '
          + ('Nearest traces retain measured sample values and coordinates; spacing is approximate.' if method=='nearest' else
             'Linear traces and coordinates are estimates between adjacent measured fixes.'))
    if profile.trace_headers is not None:note+=' Original radar trace headers are provenance only and are not attached to derived traces.'
    return EquidistantResult(product,left,right,weight,grid,profile.source.sha256,profile.source.stream,
        profile.record_ids,profile.trace_headers,profile.companion_sha256,profile.trace_header_sources,
        profile.navigation_sha256,method,spacing_m,max_gap_m,note)
