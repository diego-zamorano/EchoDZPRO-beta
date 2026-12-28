"""Explicit QC selection on ORIGINAL. Store only native record IDs."""
from dataclasses import dataclass
import math
import numpy as np
from .filters1d import sample_rate

QC = ("Weak RMS", "High RMS", "Clipping", "Similar waveform", "Exclude record")


@dataclass(frozen=True)
class Selection:
    source: str
    stream: str
    records: tuple
    method: str
    threshold: float
    example: int | None = None

    def __post_init__(self):
        object.__setattr__(self, "records", tuple(self.records))
        if (not self.records or self.method not in QC or not isinstance(self.source, str)
            or not isinstance(self.stream, str) or type(self.threshold) not in (int,float)
            or not math.isfinite(self.threshold) or any(type(k) is not int for k in self.records)
            or len(set(self.records)) != len(self.records)
            or (self.example is not None and type(self.example) is not int)):
            raise ValueError("Invalid or empty QC selection.")

    def dump(self):
        return dict(vars(self))

    def validate(self,p):
        sample_rate(p)
        if (self.source,self.stream)!=(p.source.sha256,p.source.stream):
            raise ValueError("QC selection belongs to another source.")

    def apply(self,data,records):
        if records is None or len(records)!=data.shape[1]:
            raise ValueError("QC requires original record IDs.")
        data[:,np.isin(records,self.records)] = np.nan

    @classmethod
    def select(cls,p,method,threshold,example=None,*,check=None,trace_range=None):
        sample_rate(p)
        if trace_range is not None:
            from .trace_range import TraceRange
            if not isinstance(trace_range,TraceRange):raise ValueError('Invalid trace range.')
            trace_range.validate_profile(p)
        if method not in QC or not math.isfinite(threshold) or threshold < 0:
            raise ValueError("Invalid QC parameters.")
        if method in ("Similar waveform","Exclude record"):
            if example is None or type(example) is not int or not 0<=example<p.shape[1]:
                raise ValueError("Choose a native trace position.")
            ref=p.amplitudes[:,example].astype(float)
            support=p.valid_mask[:,example] & np.isfinite(ref)
            if method=="Similar waveform" and not 0<=threshold<=1:
                raise ValueError("Correlation threshold must be 0 to 1.")
        if method=="Clipping" and threshold<=0:
            raise ValueError("Supply the positive clipping amplitude for this instrument.")
        chosen=[]
        if check:
            check()
        if method=="Exclude record":
            if trace_range is not None and not trace_range.first-1<=example<trace_range.last:
                raise ValueError('The chosen trace is outside the selected trace range.')
            chosen.append(int(p.record_ids[example]))
        else:
            block=max(1,500000//p.shape[0])
            for j in range(0,p.shape[1],block):
                if check:
                    check()
                x=p.amplitudes[:,j:j+block].astype(float)
                good=p.valid_mask[:,j:j+block] & np.isfinite(x)
                if method=="Clipping":
                    take=(good & (np.abs(x)>=threshold)).any(axis=0)
                elif method=="Similar waveform":
                    good &= support[:,None]
                    n=good.sum(axis=0)
                    def center(x):
                        y=np.where(good,x,0.)
                        return np.where(good,y-y.sum(axis=0)/np.maximum(n,1),0.)
                    a,b=center(x),center(ref[:,None])
                    denom=np.linalg.norm(a,axis=0)*np.linalg.norm(b,axis=0)
                    r=np.divide(np.sum(a*b,axis=0),denom,where=denom>0,out=np.full(len(n),np.nan))
                    take=(n>=3)&(r>=threshold-1e-12)
                else:
                    n=good.sum(axis=0)
                    rms=np.sqrt(np.sum(np.where(good,x,0.)**2,axis=0)/np.maximum(n,1))
                    take=(n>0)&((rms<=threshold) if method=="Weak RMS" else (rms>=threshold))
                if trace_range is not None:
                    take &= trace_range.mask(p.record_ids[j:j+block],len(take))
                chosen.extend(map(int,p.record_ids[j:j+block][take]))
        if not chosen:raise ValueError("No traces met the selected criterion.")
        return cls(p.source.sha256,p.source.stream,tuple(chosen),method,threshold,
                   None if example is None else int(p.record_ids[example]))
