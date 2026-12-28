"""Combined SideVu display. Native streams and unmatched records remain independent."""
from dataclasses import dataclass
import numpy as np
from .sidevu import display_pairs, side_of, display_counts
from .viewer import Geometry, DisplayAxis, Frame, geometry, _indices, native_value, sonar_filtered_samples

@dataclass(eq=False)
class PairView:
    port: object
    starboard: object
    rows: np.ndarray
    geometry: Geometry
    aligned: int = 0

    @classmethod
    def create(cls,port,starboard):
        pairs,aligned=display_pairs(port,starboard)
        gp,gs=geometry(port),geometry(starboard)
        if gp.x.label!="Slant range (m)" or gs.x.label!="Slant range (m)":
            raise ValueError("Combined SideVu requires metric ranges on both sides.")
        # Keep all pings. Align only unambiguous timestamp pairs. Sort by source
        # record order; unmatched pings have a transparent opposite half.
        usedp,useds=set(pairs[:,0]),set(pairs[:,1])
        rows=[tuple(row) for row in pairs]
        rows += [(j,-1) for j in range(port.shape[1]) if j not in usedp]
        rows += [(-1,j) for j in range(starboard.shape[1]) if j not in useds]
        def key(row):
            return min(int(p.record_ids[j]) for p,j in zip((port,starboard),row) if j>=0)
        rows=np.asarray(sorted(rows,key=key),dtype=np.int64)
        rows.setflags(write=False)
        step=min(gp.x.step,gs.x.step)
        left=max(0.,-gp.x.bounds[0]);right=max(0.,gs.x.bounds[1])
        step=max(step,(left+right)/999998)
        nl, nr=max(1,int(np.ceil(left/step))),max(1,int(np.ceil(right/step)))
        g=Geometry(DisplayAxis(nl+nr,(-nl+.5)*step,step,"Signed slant range (m)"),
                   DisplayAxis(len(rows),0.,1.,"Acquisition row (0-based)"),True)
        return cls(port,starboard,rows,g,aligned)

    @property
    def profiles(self):return self.port,self.starboard

    def side_index(self,profile):
        return next(k for k,p in enumerate(self.profiles) if p is profile)

    def row_for(self,profile,j):
        ids=np.flatnonzero(self.rows[:,self.side_index(profile)]==j)
        return int(ids[0]) if len(ids) else None

    def native_window(self,profile,window):
        if window is None:return None
        ids=self.rows[slice(*window),self.side_index(profile)]
        ids=ids[ids>=0]
        return (int(ids.min()),int(ids.max())+1) if len(ids) else None

    def point(self,x,y):
        g=self.geometry
        if not np.isfinite([x,y]).all() or not all(lo<=v<hi for v,(lo,hi) in zip((x,y),g.bounds)):return None
        k=int(x>=0);row=int(np.floor(y+.5))
        j=int(self.rows[row,k]);p=self.profiles[k]
        if j<0:return None
        pos=p.ping_depth.sample_position(j,abs(x))
        if pos is None:return None
        i=int(np.floor(pos+.5))
        if not p.valid_mask[i,j]:return None
        bottom=p.ping_depth.bottom[j]
        return p,j,i,p.amplitudes[i,j].item(),float(bottom) if np.isfinite(bottom) else None

    def frame(self,viewport=None,*,max_samples=1024,max_traces=2048,processing=(None,None),check=None):
        if check:check()
        g=self.geometry;x,y=g.bounds if viewport is None else viewport
        wx,wy=g.x.window(x),g.y.window(y)
        if wx is None or wy is None:return None
        si,ti=_indices(*wx,max_samples),_indices(*wy,max_traces)
        coords=g.x.origin+si*g.x.step
        data=np.full((len(ti),len(si)),np.nan)
        for k,p in enumerate(self.profiles):
            if check:check()
            cols=np.flatnonzero(coords<0 if k==0 else coords>=0)
            native=self.rows[ti,k];rr=np.flatnonzero(native>=0);j=native[rr]
            if not len(cols) or not len(rr):continue
            d=p.ping_depth;rng=abs(coords[cols,None])
            a,b=d.start[j],d.end[j]
            with np.errstate(invalid="ignore",divide="ignore"):
                pos=(rng-a)/(b-a)*(d.counts[j]-1)
            valid=np.isfinite(pos)&(rng>=a)&(rng<=b)
            ii=np.clip(np.floor(np.where(valid,pos,0)+.5).astype(np.int64),0,p.shape[0]-1)
            valid &= p.valid_mask[ii,j]
            stack=processing[k]
            if stack is not None and stack.layers and stack.full_trace:
                v=sonar_filtered_samples(p,stack,ii,j,valid,check=check)
            else:
                raw=display_counts(p,ii,j)
                v=stack.evaluate(raw,valid,check=check) if stack is not None and stack.layers else np.where(valid,raw,np.nan)
            data[np.ix_(rr,cols)]=v.T
        x0,x1=g.x.edges(*wx);y0,y1=g.y.edges(*wy)
        if check:check()
        return Frame(data,(x0,y0,x1-x0,y1-y0),si,ti,len(si)<wx[1]-wx[0] or len(ti)<wy[1]-wy[0])

    def bottoms(self):
        out=[]
        for k,p in enumerate(self.profiles):
            j=self.rows[:,k];valid=j>=0;d=p.ping_depth
            x=np.full(len(j),np.nan);jj=j[valid];b=d.bottom[jj]
            x[valid]=np.where((b>=d.start[jj])&(b<=d.end[jj]),b*(-1 if k==0 else 1),np.nan)
            out.append(x)
        return out

def transfer_viewport(old,new,ranges):
    """Preserve relative along-track window; preserve metric depth where compatible."""
    oi,ni=int(old.side),int(new.side)
    oa,na=(old.x,old.y),(new.x,new.y)
    result=list(new.bounds)
    lo,hi=oa[oi].bounds;nlo,nhi=na[ni].bounds
    result[ni]=tuple(nlo+(v-lo)/(hi-lo)*(nhi-nlo) for v in ranges[oi])
    if old.side==new.side and oa[1-oi].label==na[1-ni].label and old.port==new.port:
        result[1-ni]=tuple(ranges[1-oi])
    from .viewer import navigate
    return navigate(new,result)


def _record_centers(profile,pair=None):
    """Common acquisition coordinate: immutable byte positions, not ping numbers."""
    if pair is None:
        return np.asarray(profile.record_ids,dtype=np.float64)
    a,b=(np.asarray(p.record_ids,dtype=np.float64) for p in pair.profiles)
    x=np.full(len(pair.rows),np.inf)
    for k,ids in enumerate((a,b)):
        j=pair.rows[:,k];v=j>=0
        x[v]=np.minimum(x[v],ids[j[v]])
    return x

def _record_axis(profile,g,pair=None):
    a=g.y if g.side else g.x
    records=_record_centers(profile,pair)
    if len(records)!=a.count or len(records)<2 or not np.isfinite(records).all() or not np.all(np.diff(records)>0):
        return None
    centers=a.origin+a.step*np.arange(a.count)
    # Extrapolate half a native interval at each end; no invented sample IDs.
    r=np.r_[records[0]-(records[1]-records[0])/2,records,records[-1]+(records[-1]-records[-2])/2]
    x=np.r_[a.bounds[0],centers,a.bounds[1]]
    return x,r

def transfer_acquisition_view(old_profile,new_profile,old,new,ranges,*,old_pair=None,new_pair=None,target_saved=None):
    """Map longitudinal windows using shared RSD byte offsets, with explicit fallback.

    Native sample identity remains unchanged. Channels may have different ping counts.
    Cross-orientation transverse bounds use the target's last view if available.
    """
    result=list(transfer_viewport(old,new,ranges))
    oi,ni=int(old.side),int(new.side)
    if (old.side!=new.side or old.port!=new.port) and target_saved is not None:
        result[1-ni]=tuple(target_saved[1-ni])
    if (old_profile.source.sha256==new_profile.source.sha256
            and old_profile.source.stream.startswith("rsd:") and new_profile.source.stream.startswith("rsd:")):
        a=_record_axis(old_profile,old,old_pair);b=_record_axis(new_profile,new,new_pair)
        if a is not None and b is not None:
            full=np.allclose(ranges[oi],(old.y if oi else old.x).bounds,rtol=0,atol=1e-8)
            if full:
                result[ni]=(new.y if ni else new.x).bounds
            else:
                source=np.interp(ranges[oi],a[0],a[1])
                mapped=np.interp(source,b[1],b[0])
                if mapped[1]>mapped[0]:
                    result[ni]=tuple(mapped)
                else:
                    # Outside target coverage: nearest native ping, not proportional displacement.
                    step=(new.y if ni else new.x).step
                    result[ni]=(mapped[0]-step/2,mapped[0]+step/2)
    from .viewer import navigate
    return navigate(new,result)
