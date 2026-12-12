"""Exploratory seismic diagnostics, independent of active amplitude layers."""
import numpy as np
from scipy.optimize import least_squares
from scipy.signal import convolve


def curve(x, apex, time, speed, offset, model):
    dx = np.asarray(x)-apex
    if model == 'zero':
        return np.hypot(time, 2*dx/speed)
    path = speed*time + (offset if model == 'relative' else 0.)
    if path <= offset:
        raise ValueError("Apex time is shorter than direct travel.")
    z = .5*np.sqrt((path-offset)*(path+offset))
    return ((np.hypot(z,dx-offset/2)+np.hypot(z,dx+offset/2))/speed
            - (offset/speed if model == 'relative' else 0.))


def fit_hyperbola(points, bounds, offset, model, dt, refine):
    """First point is the apex. Stations in metres, observed TWT in seconds."""
    p = np.asarray(points,dtype=float)
    if (p.ndim != 2 or p.shape[1] != 2 or not 5 <= len(p) <= 100
            or not np.isfinite(p).all() or np.any(p[:,1] <= 0)):
        raise ValueError("Pick an apex and four or more valid flanks.")
    x,t = p.T
    u,v = bounds
    if (not np.isfinite([u,v,offset,dt]).all() or not 500 <= u < v <= 6000
            or dt <= 0 or offset < 0 or model not in ('zero','relative','absolute')):
        raise ValueError("Check velocity bounds, offset and time reference.")
    x0,t0 = p[0]
    left,right = x[x<x0],x[x>x0]
    if (len(np.unique(x)) != len(x) or min(len(left),len(right)) < 2 or
            t.max()-t0 < 2*dt):
        raise ValueError("Use distinct stations, two points per flank and sufficient curvature.")
    dx = .95*min(x0-left.max(),right.min()-x0)
    delta = max(3*dt,.1*np.ptp(t))
    lo = np.array([u,x0-dx,max(dt,t0-delta)] if refine else [u])
    hi = np.array([v,x0+dx,t0+delta] if refine else [v])
    if np.any(hi <= lo):
        raise ValueError("Invalid apex range.")
    def residual(q):
        a,b = q[1:] if refine else (x0,t0)
        if model=='absolute' and q[0]*b <= offset:
            return np.full(len(x),1.+offset/q[0]-b)
        return curve(x,a,b,q[0],offset,model)-t
    starts = [[s,x0,max(t0,dt)] if refine else [s] for s in np.linspace(u,v,81)]
    def cost(q):
        return np.hypot(1,residual(q)/(2*dt)).sum()
    best = min((least_squares(residual,q,bounds=(lo,hi),x_scale=hi-lo,
                             loss="soft_l1",f_scale=2*dt,gtol=1e-14,ftol=1e-13,xtol=1e-13)
                for q in sorted(starts,key=cost)[:5]), key=lambda fit:fit.cost)
    speed = best.x[0]
    a,b = best.x[1:] if refine else (x0,t0)
    r = t-curve(x,a,b,speed,offset,model)
    relative = (best.x-lo)/(hi-lo)
    edge = bool(np.any((relative<.002)|(relative>.998)))
    return dict(velocity=speed,apex=a,time=b,rmse_ms=1000*np.sqrt(np.mean(r*r)),
                residual=r,edge=edge,condition=np.linalg.cond(best.jac*(hi-lo)))


def separate(data, dt, x, seg, *, radius, slope, count, window_ms, threshold,
             strength, columns=None, rows=None, progress=None):
    """Estimate local planar events. Residual is not classified as diffraction."""
    a = np.asarray(data,dtype=np.float32)
    ns,n = a.shape
    x,seg = np.asarray(x,float),np.asarray(seg)
    if (x.shape != (n,) or seg.shape != (n,) or not np.isfinite(
            [dt,radius,slope,window_ms,threshold,strength]).all() or dt<=0
            or not 0<radius<=1000 or not 0<=slope<=20 or not 3<=count<=41
            or count%2!=1 or not dt*1000<=window_ms<=min(500,(ns-1)*dt*1000)
            or not 0<=threshold<=1 or not 0<=strength<=1):
        raise ValueError("Invalid separation geometry or coherence parameters.")
    cols = np.arange(n) if columns is None else np.asarray(columns)
    rows = np.arange(ns) if rows is None else np.asarray(rows)
    for ix,size in ((cols,n),(rows,ns)):
        if (ix.ndim!=1 or ix.dtype.kind not in "iu" or not len(ix)
                or ix[0]<0 or ix[-1]>=size or np.any(np.diff(ix.astype(int))!=1)):
            raise ValueError("Use a contiguous interval.")
    background = a[:,cols].copy()
    score = np.full((len(rows),len(cols)),np.nan,dtype=np.float32)
    accepted = np.zeros(score.shape,bool)
    half = int(window_ms/(2000*dt)+.5)
    rr = np.arange(max(0,int(rows[0])-half),min(ns,int(rows[-1])+half+1))
    take = rows-rr[0]
    def total(v):
        return convolve(v,np.ones(2*half+1),mode="same",method="direct")
    required = np.ceil(.75*total(np.ones(len(rr))))
    slopes = sorted(np.unique(np.linspace(-slope,slope,int(count))),key=abs)
    for c,j in enumerate(cols):
        if progress:progress(c/len(cols))
        if seg[j]<=0 or not np.isfinite(x[j]):continue
        near = np.flatnonzero((seg==seg[j]) & (abs(x-x[j])<=radius) & (x!=x[j]))
        stations = {}
        for i in sorted(near,key=lambda i:abs(i-j)):
            stations.setdefault(x[i],i)
        if not stations or min(stations)>=x[j] or max(stations)<=x[j]:continue
        center = a[rr,j].astype(float)
        valid = np.isfinite(center)
        center[~valid] = 0
        best = np.full(len(rr),-np.inf)
        estimate = np.zeros(len(rr))
        for s in slopes:
            sums, squares, fold = center.copy(),center**2,valid.astype(float)
            left,right = np.zeros(len(rr),bool),np.zeros(len(rr),bool)
            for station,i in stations.items():
                q = rr+s*(station-x[j])/(dt*1000)
                q = np.where(abs(q-np.rint(q))<1e-9,np.rint(q),q)
                z = np.interp(q,np.arange(ns),a[:,i],left=np.nan,right=np.nan)
                ok = np.isfinite(z)
                z[~ok] = 0.
                sums += z
                squares += z*z
                fold += ok
                if station<x[j]:left |= ok
                else:right |= ok
            eligible = valid & left & right & (fold>=3)
            num,den = total(eligible*sums**2),total(eligible*fold*squares)
            ok = eligible & (total(eligible)>=required) & (den>0)
            quality = np.full(len(rr),-np.inf)
            quality[ok] = np.clip(num[ok]/den[ok],0,1)
            better = quality>best
            best[better] = quality[better]
            estimate[better] = sums[better]/fold[better]
        supported = np.isfinite(best[take])
        score[supported,c] = best[take[supported]]
        accepted[:,c] = best[take]>=threshold
        r = rows[supported]
        signal = np.where(accepted[:,c],estimate[take],0)
        background[r,c] = (1-strength)*a[r,j].astype(float)+strength*signal[supported]
    if progress:progress(1.)
    return background, a[:,cols]-background, score, accepted

def side_prediction(x, y, segments, sample, *, radius, step, minimum, kind,
                    draft, water, velocity, shift_ms, columns=None):
    """Point-scattering diagnostic. Positive offsets are left of the track."""
    x,y,seg = np.asarray(x,float),np.asarray(y,float),np.asarray(segments)
    if (x.ndim!=1 or x.shape!=y.shape or seg.shape!=x.shape or
            not np.isfinite([radius,step,minimum,draft,velocity,shift_ms]).all()
            or radius<=0 or step<=0 or not 0<=minimum<=radius or draft<0
            or not 500<=velocity<=6000 or kind not in ('depth','negative','elevation')
            or (kind=='elevation' and (water is None or not np.isfinite(water)))):
        raise ValueError("Check bathymetry convention, velocity and cross-track geometry.")
    k = int(np.ceil(radius/step))
    cols = np.arange(len(x)) if columns is None else np.asarray(columns)
    if (cols.ndim!=1 or cols.dtype.kind not in 'iu' or np.any(cols<0)
            or np.any(cols>=len(x)) or k>250 or (2*k+1)*len(cols)>2000000):
        raise ValueError("Invalid or oversized cross-track query.")
    nx,ny = np.full(len(x),np.nan),np.full(len(x),np.nan)
    edges = np.r_[0,np.flatnonzero(seg[1:]!=seg[:-1])+1,len(x)]
    for a,b in zip(edges,edges[1:]):
        if b-a<2 or seg[a]<=0:continue
        ix = np.arange(a,b)
        ix = ix[np.isfinite(x[ix]) & np.isfinite(y[ix])]
        if len(ix)<2:continue
        distinct = np.r_[True,np.hypot(np.diff(x[ix]),np.diff(y[ix]))>1e-5]
        unique = ix[distinct]
        if len(unique)<2:continue
        group = distinct.cumsum()-1
        before,after = unique[np.maximum(group-1,0)],unique[np.minimum(group+1,len(unique)-1)]
        dx,dy = x[after]-x[before],y[after]-y[before]
        length = np.hypot(dx,dy)
        length[length<1e-5] = np.nan
        nx[ix],ny[ix] = -dy/length,dx/length
    offsets = np.linspace(-radius,radius,2*k+1)
    offsets[k] = 0.
    east = x[cols,None]+nx[cols,None]*offsets
    north = y[cols,None]+ny[cols,None]*offsets
    east[:,k],north[:,k] = x[cols],y[cols]
    z = np.asarray(sample(east,north),float)
    if z.shape!=east.shape:raise ValueError("Bathymetry grid mismatch.")
    depth = (z if kind=='depth' else -z if kind=='negative' else water-z)-draft
    depth[~np.isfinite(depth) | (depth<=0) | ~np.isfinite(east) | ~np.isfinite(north)] = np.nan
    twt = 2000*np.hypot(depth,offsets)/velocity+shift_ms
    twt[twt<0] = np.nan
    result = dict(offsets=offsets,east=east,north=north,depth=depth,twt_ms=twt,nadir=twt[:,k])
    for name,sign in (('left',1),('right',-1)):
        times = twt[:,(sign*offsets>=minimum)&(sign*offsets>0)]
        valid = np.isfinite(times)
        result[name+'_support'] = valid.mean(axis=1)
        shortest = np.where(valid,times,np.inf).min(axis=1)
        shortest[~np.isfinite(shortest)] = np.nan
        result[name] = shortest
    return result
