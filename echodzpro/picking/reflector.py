"""Example-guided seismic tracking following SonarDZPRO smartTrack288."""
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.signal import detrend, savgol_filter


def rounded(x):
    return int(np.sign(x)*np.floor(abs(x)+.5))


def moving_mean(x,width):
    i=np.arange(len(x))
    lo=np.maximum(0,i-width//2)
    hi=np.minimum(len(x),i+(width+1)//2)
    total=np.r_[0.,np.cumsum(x)]
    return (total[hi]-total[lo])/(hi-lo)


def smooth(values,ids,times,limit,window):
    n=len(values)
    width=min(window,2*((n-1)//2)+1)
    if width<5:return values.copy()
    median=np.array([np.median(values[max(0,i-2):i+3]) for i in range(n)])
    result=np.clip(savgol_filter(median,width,2),values-2,values+2)
    for k,j in enumerate(ids):
        lo=max(0,j-10,ids[k-1]+1 if k else 0)
        hi=min(n,j+11,ids[k+1] if k+1<len(ids) else n)
        near=np.arange(lo,hi)
        result[near]+=(times[k]-result[j])*.5*(1+np.cos(np.pi*(near-j)/11))
    result[ids]=times
    return np.clip(result,0,limit)


def track(samples,dt,ids,times,window=21,threshold=.30,*,check=None):
    ns,nt=samples.shape
    stride=max(1,int(np.ceil(.5/dt)),int(np.ceil(ns*nt/12e6)))
    rows=np.arange(0,ns,stride)
    step=stride*dt
    if len(rows)<2 or ns<4:raise ValueError("Insufficient vertical extent.")
    fs=1000/dt
    minimum=min(60,.08*fs)
    size=2**int(np.ceil(np.log2(np.clip(np.ceil(128/dt),64,8192))))
    freq=np.fft.rfftfreq(size,1/fs)
    power=np.zeros_like(freq)
    for col,t in zip(ids,times):
        if check is not None:check()
        center=rounded(t/dt)
        signal=np.nan_to_num(samples[max(0,center-rounded(2/dt)):center+rounded(12/dt),col].astype(float))
        if len(signal)<4 or not signal.any():continue
        spec=abs(np.fft.rfft(detrend(signal)*np.hanning(len(signal)),size))**2
        if spec.max()>0:power+=spec/spec.max()
    power*=(freq/200)**1.5
    power[(freq<minimum)|(freq>.4*fs)]=0
    if not power.any():raise ValueError("Choose anchors on a measurable reflection.")
    f0=np.clip(freq[power.argmax()],minimum,.35*fs)
    low=max(min(30,.04*fs),.35*f0)
    high=min(.45*fs,2.8*f0)
    f=abs(np.fft.rfftfreq(ns,1/fs))
    weights=1/((1+(low/np.maximum(f,1e-6))**6)*(1+(f/high)**6))

    def filtered(cols):
        x=np.nan_to_num(samples[:,cols].astype(float))
        return np.fft.irfft(np.fft.rfft(x,axis=0)*weights[:,None],n=ns,axis=0)

    def probes(count):
        return np.floor(np.linspace(0,nt-1,min(nt,count))+.5).astype(int)

    probe=filtered(probes(129))
    common=np.median(probe,axis=1)
    width=max(3,rounded(2000/f0/dt))
    coherence=moving_mean(common**2,width)/(moving_mean(np.median(probe**2,axis=1),width)+1e-12)
    cap=np.clip(.8*min(times),10,40)
    taper=np.clip((coherence-.25)/.45,0,1)*np.clip((cap+5-np.arange(ns)*dt)/5,0,1)
    common*=taper
    noise=(filtered(probes(32))-common[:,None])[::int(np.ceil(ns/2048))]
    floor=max(np.finfo(np.float32).tiny,.01*np.median(noise**2))
    pre=max(2,rounded(np.clip(1800/f0,2,12)/dt))
    post=max(2,rounded(np.clip(3500/f0,4,18)/dt))
    half=max(1,rounded(750/f0/dt))
    prior=.025*min(1,100/max(1,np.median(times)))*rows*dt
    score=np.empty((len(rows),nt),np.float32)
    strength=np.empty_like(score)
    rms=np.empty(nt)
    chunk=max(1,min(64,1500000//ns))
    for first in range(0,nt,chunk):
        if check is not None:check()
        cols=slice(first,first+chunk)
        y=filtered(cols)
        rms[cols]=np.sqrt(np.mean(y*y,axis=0))
        energy=(y-common[:,None])**2
        baseline=np.maximum(.3*np.median(energy,axis=0),floor)+1e-12
        sums=np.vstack((np.zeros(energy.shape[1]),np.cumsum(energy,axis=0)))
        def average(left,right):
            a=np.maximum(0,rows-left)
            b=np.minimum(ns,rows+right)
            return (sums[b]-sums[a])/np.maximum(1,b-a)[:,None]
        before=average(pre,0)
        after=average(0,post)
        contrast=np.log((after+baseline)/(before+baseline))
        score[:,cols]=np.clip(contrast,-2,5)+.8*np.minimum(8,np.log1p(after/baseline))-prior[:,None]
        strength[:,cols]=np.minimum(8,np.log1p(average(half,half+1)/baseline))
    seeds=np.minimum(len(rows)-1,np.floor(times/step+.5).astype(int))
    if np.median(score[seeds,ids])<.7:score=.35*score+.65*strength
    offsets=[]
    radius=max(1,rounded(3/step))
    for col,row in zip(ids,seeds):
        ix=np.arange(max(0,row-radius),min(len(rows),row+radius+1))
        offsets.append(ix[np.argmax(score[ix,col]-.13*abs(ix-row))]-row)
    shift=rounded(np.median(offsets))
    score=np.roll(score,-shift,axis=0)
    if shift>0:score[-shift:]=-2
    if shift<0:score[:-shift]=-2
    score-=(3.5*taper[rows,None]).astype(np.float32)
    score[:max(1,rounded(5/step))]=-5
    limit=(ns-1)*dt
    edge=min(len(rows)-1,rounded(np.clip((limit-max(times))/2,0,20)/step))
    if edge:score[-edge-1:]=-10
    slope=max(.6,1.5*max(abs(np.diff(times)/np.diff(ids))))
    radius=min(20,max(2,int(np.ceil(3*slope/step))))
    radius=min(len(rows)-1,max(radius,int(np.ceil(max(abs(np.diff(seeds)/np.diff(ids)))))))
    if radius>128:raise ValueError("Add intermediate anchors to reduce the slope.")
    path=np.zeros(nt,int)
    jumps=np.arange(-radius,radius+1)
    penalties=(1.2*(jumps*step/slope)**2).astype(np.float32)
    for i,(start,end) in enumerate(zip(ids,ids[1:])):
        back=np.zeros((end-start,len(rows)),np.int16)
        value=np.full(len(rows),-np.inf,np.float32)
        value[seeds[i]]=0
        for j in range(start+1,end+1):
            if check is not None:check()
            best=np.full_like(value,-np.inf)
            for jump,cost in zip(jumps,penalties):
                lo=max(0,-jump)
                hi=min(len(rows),len(rows)-jump)
                candidate=value[lo+jump:hi+jump]-cost
                better=candidate>best[lo:hi]
                back[j-start-1,lo:hi][better]=jump
                np.maximum(best[lo:hi],candidate,out=best[lo:hi])
            value=best+score[:,j]
        path[end]=seeds[i+1]
        for j in range(end,start,-1):
            path[j-1]=path[j]+back[j-start-1,path[j]]
    quality=score[path,np.arange(nt)]
    local=np.array([np.median(rms[max(0,i-15):i+16]) for i in range(nt)])
    weak=(quality<max(.6,threshold*np.median(quality[ids])))|(rms<=np.maximum(np.finfo(float).tiny,.03*local))
    weak[ids]=False
    values=path*step
    values[ids]=times
    good=np.flatnonzero(~weak)
    values[weak]=np.interp(np.flatnonzero(weak),good,values[good])
    return smooth(values,ids,times,limit,window),weak


def align_waveform(samples, dt, ids, times, values, weak, radius_ms, window, *, check=None):
    """Align the coarse energy path to the waveform phase chosen at the anchors."""
    ns, nt = samples.shape
    half_width = min((ns - 1) // 2, max(2, rounded(4 / dt)))
    radius = min(half_width, int(radius_ms / dt))
    if radius == 0:
        return values
    offset_step = max(1, (half_width + 63) // 64)
    shift_step = max(1, (radius + 31) // 32)
    offsets = np.arange(-(half_width // offset_step), half_width // offset_step + 1) * offset_step
    shifts = np.arange(-(radius // shift_step), radius // shift_step + 1) * shift_step
    centers = np.rint(values / dt).astype(int)
    seeds = np.rint(times / dt).astype(int)
    wave = samples[np.clip(seeds[:, None] + offsets, 0, ns - 1), ids[:, None]]
    valid_anchor = (np.isfinite(wave).all(axis=1) &
                    (seeds >= half_width) & (seeds + half_width < ns))
    wave = np.where(valid_anchor[:, None], wave, 0.).astype(float)
    wave -= wave.mean(axis=1, keepdims=True)
    norms = np.linalg.norm(wave, axis=1)
    valid_anchor &= norms > np.finfo(float).tiny
    wave /= np.where(valid_anchor, norms, 1.)[:, None]
    adjustment = np.zeros(nt)
    smooth_sigma = max(1., window / 4.)
    for i, (start, end) in enumerate(zip(ids, ids[1:])):
        if not (valid_anchor[i] or valid_anchor[i + 1]):
            continue
        count = end - start + 1
        similarity = np.full((len(shifts), count), np.nan)
        # Bound the 3D indexing temporary independently of the recording size.
        chunk = max(1, min(128, 250_000 // (len(offsets) * len(shifts))))
        for first in range(start, end + 1, chunk):
            if check is not None:check()
            cols = np.arange(first, min(first + chunk, end + 1))
            rows = centers[cols, None] + shifts
            segments = samples[np.clip(rows[:, :, None] + offsets, 0, ns - 1),
                               cols[:, None, None]].astype(float)
            valid = (np.isfinite(segments).all(axis=2) & (rows >= half_width) &
                     (rows + half_width < ns) & ~weak[cols, None])
            segments = np.where(valid[:, :, None], segments, 0.)
            segments -= segments.mean(axis=2, keepdims=True)
            norms = np.linalg.norm(segments, axis=2)
            valid &= norms > np.finfo(float).tiny
            segments /= np.where(valid, norms, 1.)[:, :, None]
            fraction = (cols - start) / (end - start)
            if valid_anchor[i] and valid_anchor[i + 1]:
                template = (1 - fraction[:, None]) * wave[i] + fraction[:, None] * wave[i + 1]
            else:
                template = np.broadcast_to(wave[i if valid_anchor[i] else i + 1],
                                           (len(cols), len(offsets)))
            correlation = np.einsum("csk,ck->cs", segments, template)
            similarity[:, cols - start] = np.where(valid, correlation, np.nan).T

        # Average only measured correlations. Keep a neutral phase shift where
        # there is insufficient support, and join each interval at its anchors.
        valid = np.isfinite(similarity)
        support = gaussian_filter1d(valid.astype(float), smooth_sigma, axis=1, mode="nearest")
        total = gaussian_filter1d(np.nan_to_num(similarity), smooth_sigma, axis=1, mode="nearest")
        scores = np.divide(total, support, out=np.full_like(total, -1.), where=support >= .5)
        best = np.argmax(scores - .15 * (shifts[:, None] / radius)**2, axis=0)
        pick = np.arange(count)
        shift = np.where((scores[best, pick] >= .15) & ~weak[start:end + 1], shifts[best] * dt, 0.)
        shift = gaussian_filter1d(shift, max(1., 1.5 * smooth_sigma), mode="nearest")
        edge = np.minimum(pick, pick[::-1])
        taper = .5 - .5 * np.cos(np.pi * np.minimum(1., edge / smooth_sigma))
        adjustment[start:end + 1] = shift * taper

    # A weak but measured trace can support the smooth trajectory. Actual
    # NoData at the estimated arrival splits smoothing, even inside an interval.
    limit = (ns - 1) * dt
    refined = np.clip(values + adjustment, 0., limit)
    columns = np.arange(nt)
    arrival = refined / dt
    lower = np.floor(arrival).astype(int)
    upper = np.minimum(ns - 1, np.ceil(arrival).astype(int))
    measured = np.isfinite(samples[lower, columns]) & np.isfinite(samples[upper, columns])
    refined[~measured] = values[~measured]
    supported = np.flatnonzero(measured)
    path_sigma = max(1., (window - 1) / 2)
    for run in np.split(supported, np.flatnonzero(np.diff(supported) > 1) + 1):
        if len(run) < 5:
            continue
        refined[run] = gaussian_filter1d(refined[run], path_sigma, mode="nearest")
        for i in np.flatnonzero((ids >= run[0]) & (ids <= run[-1])):
            col = ids[i]
            reach = 3 * path_sigma
            left_reach = min(reach, col - ids[i - 1]) if i else reach
            right_reach = min(reach, ids[i + 1] - col) if i + 1 < len(ids) else reach
            left = max(run[0], col - int(np.ceil(left_reach)) + 1)
            right = min(run[-1], col + int(np.ceil(right_reach)) - 1)
            near = np.arange(left, right + 1)
            taper = .5 + .5 * np.cos(np.pi * (near - col) /
                                      np.where(near < col, left_reach, right_reach))
            refined[near] += (times[i] - refined[col]) * taper
    np.clip(refined, np.maximum(0., values - radius * dt),
            np.minimum(limit, values + radius * dt), out=refined)
    refined[ids] = times
    return refined
