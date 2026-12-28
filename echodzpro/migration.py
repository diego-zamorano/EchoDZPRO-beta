"""2-D time migration. Distances in metres and two-way times in seconds."""
import numpy as np


def half_derivative(trace):
    """Nyquist-normalized sqrt(i omega), padded separately per valid run."""
    result = np.full(len(trace), np.nan, dtype=np.float32)
    breaks = np.flatnonzero(np.diff(np.r_[False, np.isfinite(trace), False]))
    for left, right in breaks.reshape(-1, 2):
        n = int(right-left)
        if n < 3:
            continue
        length = 1 << (2*n-1).bit_length()
        frequency = np.fft.rfftfreq(length)
        response = np.sqrt(2j*frequency)
        response[-1] = response[-1].real
        spectrum = np.fft.rfft(trace[left:right].astype(float), length)
        result[left:right] = np.fft.irfft(spectrum*response)[:n]
    return result


def _integral(x):
    a, b = x[:-1].astype(float), x[1:].astype(float)
    bad = ~np.isfinite(a) | ~np.isfinite(b)
    area = np.where(bad, 0., (a+b)/2)
    return np.r_[0., area.cumsum()], np.r_[0, bad.cumsum()]


def _primitive(x, integral, q):
    i = np.minimum(q.astype(int), len(x)-2)
    delta = q-i
    a = x[i].astype(float)
    return np.where(delta == 0, integral[i],
                    integral[i]+delta*(a+delta*(x[i+1]-a)/2))


def _sample(x, q, width=None, cache=None):
    near = np.rint(q)
    q = np.where(abs(q-near) <= 1e-8, near, q)
    y = np.interp(q, np.arange(len(x)), x, left=np.nan, right=np.nan)
    y = y.astype(np.float32).astype(float)
    if width is None:
        return y
    ix = np.flatnonzero((width > .5) & np.isfinite(y))
    if not len(ix):
        return y
    integral, bad = cache
    l, r = q[ix]-width[ix], q[ix]+width[ix]
    inside = (l >= 0) & (r <= len(x)-1)
    y[ix[~inside]] = np.nan
    ix, l, r = ix[inside], l[inside], r[inside]
    valid = bad[np.ceil(r).astype(int)] == bad[l.astype(int)]
    y[ix[~valid]] = np.nan
    ix, l, r = ix[valid], l[valid], r[valid]
    mean = (_primitive(x, integral, r)-_primitive(x, integral, l))/(r-l)
    blend = np.minimum(1., 2*width[ix]-1)
    y[ix] += blend*(mean-y[ix])
    return y

def migrate(data, dt, stations, segments, *, velocity, aperture, method,
            model, offset, angle=None, antialias=False, targets=None,
            rows=None, progress=None, origin=0., radar=False, allow_negative_origin=False):
    """Return a compact rows x targets image without cropping input support.

    model: zero, absolute (source-receiver TWT), relative (direct arrival removed).
    velocity: scalar or local velocity for each output station. For radar,
    times are in ns and velocity is in m/ns; otherwise use s and m/s.
    Segment zero and isolated stations retain their original samples.
    """
    a = np.asarray(data)
    if a.ndim != 2 or a.shape[0] < 2 or a.dtype.kind not in 'fiu' or np.isinf(a).any():
        raise ValueError("Expected real samples x traces, with NaN for gaps.")
    ns, nt = a.shape
    x = np.asarray(stations, dtype=float)
    seg = np.asarray(segments)
    if (x.shape != (nt,) or seg.shape != (nt,) or seg.dtype.kind not in 'iu'
            or np.any(seg < 0) or not np.any(seg > 0)):
        raise ValueError("Provide metric stations and non-negative segment IDs.")
    speed = np.asarray(velocity, dtype=float)
    if speed.ndim == 0:
        speed = np.broadcast_to(speed, (nt,))
    valid_speed = (speed > 0) & (speed <= .299792458) if radar else (speed >= 500) & (speed <= 6000)
    if speed.shape != (nt,) or not valid_speed.all():
        raise ValueError("Radar velocity must be positive and no greater than 0.299792458 m/ns."
                         if radar else "Seismic velocity must be 500-6000 m/s.")
    if (not np.isfinite([dt, aperture, offset]).all() or dt <= 0 or aperture <= 0
            or offset < 0 or (angle is not None and not 1 <= angle <= 89)):
        raise ValueError("Check interval, half-aperture, offset and opening angle.")
    if model not in ('zero', 'absolute', 'relative') or method not in ('stack', 'kirchhoff', 'experimental'):
        raise ValueError("Unknown migration model or method.")
    if method == "experimental" and (model != "zero" or angle is not None or antialias
                                      or np.ptp(speed) != 0):
        raise ValueError("Experimental sum needs fixed aperture, zero offset and constant velocity.")
    if model == 'zero' and offset != 0:
        raise ValueError("Zero-offset model requires zero separation.")
    if not isinstance(antialias, (bool, np.bool_)):
        raise ValueError("Anti-alias must be boolean.")

    def indices(values, count):
        if values is None:
            return np.arange(count)
        v = np.asarray(values)
        if (v.ndim != 1 or not len(v) or v.dtype.kind not in 'iu'
                or np.any(v < 0) or np.any(v >= count) or len(np.unique(v)) != len(v)):
            raise ValueError("Invalid migration selection.")
        return v.astype(int)

    cols = indices(targets, nt)
    rows = indices(rows, ns)
    if not isinstance(allow_negative_origin,(bool,np.bool_)):
        raise ValueError("Invalid negative time policy.")
    if not np.isfinite(origin) or (origin < 0 and not radar and not allow_negative_origin):raise ValueError("Invalid time origin.")
    if allow_negative_origin and not radar and origin < 0:
        a=np.array(a,dtype=float,copy=True)
        a[origin+np.arange(ns)*dt<0,:]=np.nan
    time = origin + rows*dt
    result = np.full((len(rows), len(cols)), np.nan, dtype=np.float32)
    edges = np.r_[0, np.flatnonzero(seg[:-1] != seg[1:])+1, nt]
    done = 0
    for start, stop in zip(edges[:-1], edges[1:]):
        xx = x[start:stop]
        if seg[start] and (not np.isfinite(xx).all() or np.any(np.diff(xx) < 0)):
            raise ValueError("Stations must increase within each located segment.")
        selected = np.flatnonzero((cols >= start) & (cols < stop))
        if not len(selected):
            continue
        if not seg[start] or len(xx) < 3 or xx[-1]-xx[0] <= 1e-6:
            result[:, selected] = a[np.ix_(rows, cols[selected])]
            done += len(selected)
            continue
        ux, inv, counts = np.unique(xx, return_inverse=True, return_counts=True)
        dx = np.diff(ux)
        left, right = np.r_[dx[0], dx], np.r_[dx, dx[-1]]
        cells = ((left+right)/2/counts)[inv]
        spacing = np.maximum(left, right)[inv]
        cache = {}
        for col in selected[np.argsort(cols[selected])]:
            j = cols[col]
            v = speed[j]
            b = offset
            length = v*time + (b if model == 'relative' else 0.)
            z = .5*np.sqrt(np.maximum(0., (length-b)*(length+b)))
            z[length < b-1e-10*max(1., b)] = np.nan
            radius = aperture if angle is None else np.minimum(aperture, z*np.tan(np.deg2rad(angle)))
            total = np.zeros(len(time))
            weight = np.zeros(len(time))
            lo, hi = np.searchsorted(xx, x[j]-aperture), np.searchsorted(xx, x[j]+aperture, 'right')
            for old in list(cache):
                if old < lo:
                    del cache[old]
            for i in range(lo, hi):
                if progress and (i-lo) % 32 == 0:
                    progress((done+(i-lo)/(hi-lo))/len(cols))
                d = xx[i]-x[j]
                if i not in cache:
                    trace = a[:, start+i]
                    if method == 'kirchhoff':
                        trace = half_derivative(trace)
                    cache[i] = trace, _integral(trace) if antialias else None
                trace, integral = cache[i]
                r1, r2 = np.hypot(z, d-b/2), np.hypot(z, d+b/2)
                travel = (r1+r2)/v
                if model == 'relative':
                    travel -= b/v
                width = None
                eps = np.finfo(float).eps
                if antialias:
                    slope = ((d-b/2)/np.maximum(r1, eps)+(d+b/2)/np.maximum(r2, eps))/v
                    width = abs(slope)*spacing[i]/dt
                if method == "experimental":
                    # Legacy prototype interpolates in double until final output.
                    trial = np.hypot(time, 2*d/v)
                    values = np.interp(trial, origin+np.arange(ns)*dt, trace,
                                       left=np.nan, right=np.nan)
                else:
                    values = _sample(trace, (travel-origin)/dt, width, integral)
                if method == 'kirchhoff':
                    minimum = v*dt/2
                    ob = .5*(z/np.maximum(minimum, r1)+z/np.maximum(minimum, r2))
                    if d == 0:
                        ob[z == 0] = 1.
                    rel = abs(d)/np.maximum(radius, eps)
                    taper = .5*(1+np.cos(np.pi*np.clip((rel-.8)/.2, 0., 1.)))
                    w = cells[i]*taper*ob/np.sqrt(np.maximum(minimum, (r1+r2)/2))
                elif radar:
                    # Approximate spatial integration on irregular stations.
                    # Replicate traces at a fix share that station's weight.
                    w = np.full(len(time), cells[i])
                else:
                    w = np.ones(len(time))
                ok = np.isfinite(values) & (abs(d) <= radius) & (w > 0)
                total[ok] += w[ok]*values[ok]
                weight[ok] += w[ok]
            ok = (weight > 0) & np.isfinite(a[rows, j])
            result[ok, col] = total[ok]/weight[ok]
            done += 1
    if np.isinf(result).any():
        raise ValueError("Migration overflow.")
    if radar or allow_negative_origin:
        result[time < 0] = np.nan
    if progress:
        progress(1.)
    return result

KIRCHHOFF = "Kirchhoff migration"
STACK = "Diffraction sum"
FIELDS = ("Velocity (m/s)", "Half-aperture (m)", "Max station gap (m)",
          "Model", "Offset (m)", "Angle (degrees, 0 = fixed)",
          "Anti-alias", "Nominal spacing (m, 0 = measured)")
EXPERIMENTAL = "Experimental diffraction stack"
SIGNED_KIRCHHOFF = "SEG-Y signed-time Kirchhoff migration"
SIGNED_STACK = "SEG-Y signed-time diffraction sum"
SIGNED_OPERATIONS = (SIGNED_KIRCHHOFF,SIGNED_STACK)
GPR_STACK = "GPR diffraction migration"
GPR_KIRCHHOFF = "GPR Kirchhoff migration"
GPR_FIELDS = ("EM velocity (m/ns)", "System delay (ns)", "Antenna separation (m)",
              "Half-aperture (m)", "Max station gap (m)", "Nominal spacing (m, 0 = measured)",
              "Geographic EPSG (0 = native)")
GPR_KIRCHHOFF_FIELDS = GPR_FIELDS + ("Angle (degrees, 0 = fixed)", "Anti-alias")
GPR_OPERATIONS = (GPR_STACK, GPR_KIRCHHOFF)
PARAMS = {KIRCHHOFF: FIELDS, STACK: FIELDS, EXPERIMENTAL: FIELDS,
          SIGNED_KIRCHHOFF:FIELDS+("Coordinate reference (internal)",), SIGNED_STACK:FIELDS+("Coordinate reference (internal)",),
          GPR_STACK: GPR_FIELDS, GPR_KIRCHHOFF: GPR_KIRCHHOFF_FIELDS}
METHODS = {KIRCHHOFF: "kirchhoff", STACK: "stack", EXPERIMENTAL: "experimental", SIGNED_KIRCHHOFF:"kirchhoff", SIGNED_STACK:"stack"}
MODELS = ("zero", "absolute", "relative")


def gpr_geometry(profile, params):
    from .distances import cumulative_distance
    from .domain import AxisKind, Modality
    if profile.modality is not Modality.GPR:
        raise ValueError("GPR diffraction migration requires ground radar.")
    if len(params) not in (7, 9):
        raise ValueError("Invalid GPR migration parameters.")
    v, delay, offset, aperture, gap, spacing, epsg = params[:7]
    if len(params) == 9:
        angle, antialias = params[7:]
        if (angle and not 1 <= angle <= 89) or antialias not in (0, 1):
            raise ValueError("Angle must be 0 or 1–89 degrees; anti-alias must be 0 or 1.")
    if (not np.isfinite(params).all() or not 0 < v <= .299792458 or offset < 0
            or aperture <= 0 or gap <= 0 or not 0 <= spacing <= gap):
        raise ValueError("Check the EM velocity, antenna spacing, aperture and GPS gap limit.")
    axis = next((a for a in profile.sample_axes if a.kind is AxisKind.TWO_WAY_TIME), None)
    if axis is None or axis.unit != "ns":
        raise ValueError("GPR migration requires a native two-way time axis in ns.")
    dt = np.diff(axis.values.astype(float))
    if not len(dt) or not np.isfinite(dt).all() or dt[0] <= 0 or not np.allclose(dt, dt[0], atol=0.):
        raise ValueError("GPR migration requires a uniform increasing sample interval.")
    if axis.values[-1] - delay <= offset / v:
        raise ValueError("System delay and antenna separation leave no usable two-way travel time.")
    ns, nt = profile.shape
    if ns * nt > 16_000_000:
        raise ValueError("The GPR migration grid exceeds the 16-million-sample budget.")
    source_crs = None
    if epsg:
        from pyproj import CRS
        if not 1 <= epsg <= 999999 or epsg != int(epsg):
            raise ValueError("Provide a positive integer geographic EPSG code, or 0 for native.")
        try:
            source_crs = CRS.from_epsg(int(epsg))
        except (ValueError, RuntimeError) as exc:
            raise ValueError("Unknown geographic EPSG code.") from exc
        c = profile.coordinates
        if not source_crs.is_geographic or c is None or (c.x_unit, c.y_unit) != ("deg", "deg"):
            raise ValueError("A geographic EPSG override requires longitude and latitude in degrees.")
    distance, note = cumulative_distance(profile, source_crs=source_crs)
    if spacing:
        x = np.arange(nt) * spacing
    elif distance is not None:
        x = distance
    else:
        raise ValueError(note + ". Supply a verified nominal spacing or a calibrated track.")
    if not np.isfinite(x).all():
        raise ValueError("GPR station positions must be finite.")
    breaks = (np.diff(x) > gap) | (np.abs(np.diff(profile.record_ids)) != 1)
    if distance is not None:
        breaks |= np.diff(distance) > gap
    elif profile.coordinates is not None and profile.coordinates.horizontal_valid.any():
        # Nominal geometry never joins across a marked navigation gap.
        good = profile.coordinates.horizontal_valid
        breaks |= ~good[:-1] | ~good[1:]
    segments = np.r_[1, 1 + np.cumsum(breaks)]
    edges = np.r_[0, np.flatnonzero(breaks) + 1, nt]
    usable = [(a, b) for a, b in zip(edges, edges[1:])
              if b-a >= 3 and x[b-1]-x[a] > 1e-6]
    if not usable:
        raise ValueError("GPR migration needs three located records with nonzero extent in a segment.")
    neighbours = 0
    for a, b in usable:
        stations = x[a:b]
        neighbours += int(np.sum(np.searchsorted(stations, stations + aperture, side="right")
                                 - np.searchsorted(stations, stations - aperture)))
    if neighbours * ns > 128_000_000:
        raise ValueError("The GPR migration aperture exceeds the work budget. Reduce the half-aperture.")
    return x, segments, float(dt[0]), float(axis.values[0]) - delay


def gpr_migration(data, profile, params, *, method="stack", check=None, progress=None):
    """Migrate GPR using a constant-speed common-offset flat-datum model.

    Kirchhoff applies a Nyquist-normalized sqrt(i omega) half-derivative and
    a normalized station-cell * taper * obliquity / sqrt(mean range) weight.
    It is an imaging approximation, not absolute-amplitude calibration or a
    full electromagnetic vector-wave solution.
    """
    if method not in ("stack", "kirchhoff") or len(params) != (9 if method == "kirchhoff" else 7):
        raise ValueError("Invalid GPR migration method or parameters.")
    x, segments, dt, origin = gpr_geometry(profile, params)
    v, _, offset, aperture, *_ = params
    angle, antialias = (params[7], bool(params[8])) if method == "kirchhoff" else (0, False)
    def report(fraction):
        if check:
            check()
        if progress:
            progress(fraction)
    return migrate(data, dt, x, segments, velocity=v, aperture=aperture, method=method,
                   model="absolute" if offset else "zero", offset=offset, origin=origin,
                   angle=angle or None, antialias=antialias, radar=True, progress=report)


def geometry(profile, params, *, signed=False):
    from .distances import cumulative_distance
    from .filters1d import sample_rate
    from .domain import AxisKind
    fs = sample_rate(profile)
    axis = next(a for a in profile.sample_axes if a.kind == AxisKind.TWO_WAY_TIME)
    t0 = axis.values[0]*{"s":1, "ms":1e-3, "us":1e-6, "ns":1e-9}[axis.unit]
    if signed:
        if getattr(profile,'segy_delays_ms',None) is None or len(params)!=9:
            raise ValueError('Signed-time migration requires SEG-Y trace timing.')
        epsg=params[8]
        if isinstance(epsg,bool) or int(epsg)!=epsg or epsg<0 or (epsg==0 and not params[7]):
            raise ValueError('Specify a coordinate reference or nominal spacing.')
        if epsg==0 and profile.coordinates is not None and profile.coordinates.horizontal_valid.any():
            raise ValueError('A coordinate reference is required when navigation exists, even with nominal spacing.')
        params=params[:8]
    v, aperture, gap, model, offset, angle, aa, spacing = params
    if (not np.isfinite(params).all() or not 500 <= v <= 6000 or aperture <= 0
            or gap <= 0 or model not in (0, 1, 2) or offset < 0 or (model == 0 and offset)
            or (angle and not 1 <= angle <= 89) or aa not in (0, 1)
            or spacing < 0 or spacing > gap or (t0 < 0 and not signed)):
        raise ValueError("Check velocity, geometry, nonnegative TWT and migration options.")
    if signed and epsg:
        from .gains import profile_distance
        distance=profile_distance(profile,f'EPSG:{int(epsg)}');note='Referenced distance'
    else:
        distance, note = cumulative_distance(profile)
    n = profile.shape[1]
    if spacing:
        x = np.arange(n)*spacing
    elif distance is not None:
        x = distance
    else:
        raise ValueError(note + ". Supply verified nominal spacing or a metric track.")
    breaks = (np.diff(x) > gap) | (np.abs(np.diff(np.asarray(profile.record_ids, dtype=np.int64))) != 1)
    if distance is not None:
        breaks |= np.diff(distance) > gap
    elif profile.coordinates is not None and profile.coordinates.horizontal_valid.any():
        # Even with nominal station spacing, do not integrate across known
        # navigation gaps: their actual path and length remain unknown.
        good = profile.coordinates.horizontal_valid
        breaks |= ~good[:-1] | ~good[1:]
    seg = np.r_[1, 1+np.cumsum(breaks)]
    edges = np.r_[0, np.flatnonzero(breaks)+1, n]
    if not any(j-i >= 3 and x[j-1]-x[i] > 1e-6 for i, j in zip(edges, edges[1:])):
        raise ValueError("No usable segment with at least three records and nonzero extent.")
    return x, seg, 1/fs, t0


def _block_bounds(x, aperture, start, end):
    lo = np.maximum(0, np.searchsorted(x, x[start] - aperture) - 2)
    hi = np.minimum(len(x), np.searchsorted(x, x[end] + aperture, side="right") + 2)
    lo = np.searchsorted(x, x[lo])
    hi = np.searchsorted(x, x[hi - 1], side="right")
    lo = np.where(lo > 0, np.searchsorted(x, x[np.maximum(lo - 1, 0)]), lo)
    hi = np.where(hi < len(x), np.searchsorted(x, x[np.minimum(hi, len(x) - 1)], side="right"), hi)
    return lo, hi


def validate_block_budget(profile, params):
    x, _, _, _ = geometry(profile, params,signed=len(params)==9)
    limit = max(1, 2000000 // profile.shape[0])
    starts = np.arange(len(x))
    ends = np.minimum(len(x) - 1, starts + min(96, limit) - 1)
    lo, hi = _block_bounds(x, params[1], starts, ends)
    if np.any(hi - lo > 4 * limit):
        raise ValueError("Aperture exceeds the migration block memory budget.")


def migrated_grid(stack, index, profile, si, ti, progress=None, *, return_mask=False, check=None):
    """Evaluate upstream layers on full input aperture, even for sparse views."""
    if check:
        check()
    from .processing import Stack
    from .spatial import grid
    layer = stack.layers[index]
    prefix = Stack(stack.layers[:index], stack.next_id)
    signed=layer.operation in SIGNED_OPERATIONS
    v, aperture, gap, model, offset, angle, aa, spacing = layer.value[:8]
    x, seg, dt, t0 = geometry(profile, layer.value,signed=signed)
    ns, nt = profile.shape
    ti = np.asarray(ti, dtype=int)
    out = np.empty((len(si),len(ti)))
    from .spatial import LOW_MASK
    mute = next((l for l in prefix.layers if l.visible and l.operation==LOW_MASK),None)
    protected = None
    if mute:
        from .dropout import detect,noise_floor
        protected = np.zeros(out.shape,dtype=bool)
        floor = noise_floor(profile.amplitudes,profile.valid_mask)
    order = np.argsort(ti)
    limit = max(1, 2000000//ns)
    first = 0
    while first < len(ti):
        if check:
            check()
        start = ti[order[first]]
        last = first+1
        while last < len(ti) and ti[order[last]]-start < min(96,limit):
            last += 1
        pos = order[first:last]
        targets = ti[pos]
        # Keep context for isolated segments and complete duplicate groups.
        lo, hi = _block_bounds(x, aperture, start, targets[-1])
        if hi-lo > 4*limit:
            raise ValueError("Aperture exceeds the migration block memory budget.")
        data = grid(prefix, profile, np.arange(ns), np.arange(lo,hi), check=check)
        def report(frac):
            if check:
                check()
            if progress:
                progress((first+frac*len(pos))/len(ti))
        out[:,pos] = migrate(data,dt,x[lo:hi],seg[lo:hi],velocity=v,
            aperture=aperture, method=METHODS[layer.operation],
            model=MODELS[int(model)], offset=offset, angle=angle or None,
            antialias=bool(aa), rows=si, targets=targets-lo, origin=t0,allow_negative_origin=signed,
            progress=report if progress or check else None)
        if mute:
            radius=int(mute.value[1])
            sl=slice(max(0,start-radius),min(nt,targets[-1]+radius+1))
            raw=np.where(profile.valid_mask[:,sl],profile.amplitudes[:,sl],np.nan).astype(float)
            bad=detect(raw,1/dt,mute.value,profile.record_ids[sl],floor)[1]
            protected[:,pos]=bad[np.ix_(si,targets-sl.start)]
        first = last
    if protected is not None:out[protected & np.isfinite(out)]=0.
    if layer.trace_range is not None:
        # Migrate the full physical aperture, then retain only requested output
        # traces. Outside that interval the preceding recipe is unchanged.
        layer.trace_range.validate_source(profile)
        chosen=layer.trace_range.mask(profile.record_ids[ti],len(ti))
        if not chosen.all():
            out[:,~chosen]=grid(prefix,profile,si,ti[~chosen],check=check)
    return (out,protected) if return_mask else out

def scan_metrics(images):
    """Compare equal support. Coherence describes adjacent columns only."""
    if not images:
        raise ValueError("Supply migration candidates.")
    common = np.logical_and.reduce([np.isfinite(a) for a in images])
    n = int(common.sum())
    if n < 3:
        raise ValueError("Insufficient common support.")
    metrics = []
    for image in images:
        a = np.asarray(image, dtype=float)
        z = a[common]
        scale = np.max(abs(z))
        if not scale:
            metrics.append((np.nan,np.nan,np.nan,0.))
            continue
        e = (z/scale)**2
        p = e[e>0]/e.sum()
        focus = n*np.sum(p*p)
        entropy = np.clip(-np.dot(p,np.log(p))/np.log(n),0.,1.)
        rms = scale*np.sqrt(e.mean())
        correlations = []
        for j in range(a.shape[1]-1):
            valid = common[:,j] & common[:,j+1]
            if valid.sum() < 3:
                continue
            x,y = a[valid,j],a[valid,j+1]
            denominator = np.linalg.norm(x)*np.linalg.norm(y)
            if denominator:
                correlations.append(np.clip(x@y/denominator,-1.,1.))
        metrics.append((focus,np.median(correlations) if correlations else np.nan,entropy,rms))
    return metrics
