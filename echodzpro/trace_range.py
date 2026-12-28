"""Source-bound trace ranges for partial, reversible processing layers."""
from dataclasses import dataclass
import hashlib
import re
import numpy as np

MAX_RUNS=100_000


def record_digest(profile):
    ids=np.asarray(profile.record_ids,dtype='<i8')
    return hashlib.sha256(ids.tobytes()).hexdigest()


@dataclass(frozen=True,slots=True)
class TraceRange:
    source_sha256:str
    source_stream:str
    record_sha256:str
    trace_count:int
    first:int
    last:int
    runs:tuple

    def __post_init__(self):
        if (not isinstance(self.source_sha256,str) or re.fullmatch('[0-9a-f]{64}',self.source_sha256) is None or
            not isinstance(self.record_sha256,str) or re.fullmatch('[0-9a-f]{64}',self.record_sha256) is None or
            not isinstance(self.source_stream,str) or not self.source_stream or len(self.source_stream)>256):
            raise ValueError('Invalid trace-range source identity.')
        if any(type(v) is not int for v in (self.trace_count,self.first,self.last)) or not 1<=self.first<=self.last<=self.trace_count:
            raise ValueError('Invalid trace range.')
        runs=tuple(tuple(pair) for pair in self.runs)
        if not runs or len(runs)>MAX_RUNS:raise ValueError('The trace range exceeds the identifier budget.')
        previous=-1;count=0
        for pair in runs:
            if len(pair)!=2 or any(type(v) is not int for v in pair):raise ValueError('Invalid trace-range record IDs.')
            a,b=pair
            if a<0 or a>b or a<=previous or b>np.iinfo(np.int64).max:raise ValueError('Invalid trace-range record IDs.')
            count+=b-a+1;previous=b
        if count!=self.last-self.first+1:raise ValueError('Trace-range records do not match the selected length.')
        object.__setattr__(self,'runs',runs)

    @classmethod
    def capture(cls,profile,first,last):
        if type(first) is not int or type(last) is not int or not 1<=first<=last<=profile.shape[1]:
            raise ValueError('Choose valid first and last trace numbers.')
        ids=np.sort(np.asarray(profile.record_ids[first-1:last],dtype=np.int64))
        starts=np.r_[0,np.flatnonzero(np.diff(ids)!=1)+1];ends=np.r_[starts[1:]-1,len(ids)-1]
        if len(starts)>MAX_RUNS:raise ValueError('The selected trace identifiers exceed the metadata budget.')
        runs=tuple((int(ids[a]),int(ids[b])) for a,b in zip(starts,ends,strict=True))
        return cls(profile.source.sha256,profile.source.stream,record_digest(profile),profile.shape[1],first,last,runs)

    def validate_profile(self,profile):
        self.validate_source(profile)
        if profile.shape[1]!=self.trace_count or record_digest(profile)!=self.record_sha256:
            raise ValueError('The trace order changed since the range was selected.')
        expected=TraceRange.capture(profile,self.first,self.last)
        if expected.runs!=self.runs:raise ValueError('The trace range no longer matches its source records.')

    def validate_source(self,profile):
        if profile is None or profile.source.sha256!=self.source_sha256 or profile.source.stream!=self.source_stream:
            raise ValueError('Trace-range processing requires its original source profile.')

    def mask(self,records,width):
        if records is None:raise ValueError('Trace IDs are required for range-limited processing.')
        a=np.asarray(records)
        if a.ndim!=1 or a.shape!=(width,) or a.dtype.kind not in 'iu':raise ValueError('Invalid trace IDs for range-limited processing.')
        starts=np.fromiter((x[0] for x in self.runs),dtype=np.int64,count=len(self.runs))
        ends=np.fromiter((x[1] for x in self.runs),dtype=np.int64,count=len(self.runs))
        i=np.searchsorted(starts,a,side='right')-1
        return (i>=0)&(a<=ends[np.maximum(i,0)])

    def dump(self):
        return {'source_sha256':self.source_sha256,'source_stream':self.source_stream,'record_sha256':self.record_sha256,
                'trace_count':self.trace_count,'first':self.first,'last':self.last,'runs':[list(p) for p in self.runs]}
