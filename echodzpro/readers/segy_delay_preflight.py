"""Read-only fixed-trace SEG-Y delay geometry; no amplitudes are decoded."""
from dataclasses import dataclass
import struct
from .io import ByteSource, CancellationToken, InvalidRecording, UnsupportedFormat, BudgetExceeded


@dataclass(frozen=True, slots=True)
class DelayGeometry:
    samples: int
    interval_us: int
    delays_ms: tuple[int, ...]
    first_us: int
    last_us: int
    aligned: bool
    grid_samples: int | None
    endian: str
    sample_format: int


def inspect_delay_geometry(path, *, token=None, max_traces=1_000_000, max_grid_cells=100_000_000):
    token=token or CancellationToken()
    if type(max_traces) is not int or max_traces<1 or type(max_grid_cells) is not int or max_grid_cells<1:
        raise ValueError('Invalid preflight budget.')
    src=ByteSource(path)
    if src.size<3600: raise InvalidRecording('Truncated SEG-Y headers.')
    b=src.read(3200,400,token=token)
    candidates=[]
    for endian in ('>','<'):
        dt,ns,code,rev= (struct.unpack_from(endian+'H',b,i)[0] for i in (16,20,24,300))
        ext=struct.unpack_from(endian+'h',b,304)[0]
        if not dt or ns<2 or code not in (1,2,3,5) or rev not in (0,256) or ext<0:continue
        start=3600+3200*ext;stride=240+ns*(2 if code==3 else 4)
        if src.size>=start+stride and (src.size-start)%stride==0:
            candidates.append((endian,dt,ns,code,start,stride,(src.size-start)//stride))
    if len(candidates)!=1:raise UnsupportedFormat('Unsupported, truncated or ambiguous fixed-trace SEG-Y layout.')
    endian,dt,ns,code,start,stride,nt=candidates[0]
    if nt>max_traces:raise BudgetExceeded('Trace count exceeds preflight budget.')
    delays=[]
    for i in range(nt):
        h=src.read(start+i*stride,240,token=token)
        count,rate=struct.unpack_from(endian+'HH',h,114)
        if count not in (0,ns) or rate not in (0,dt):
            raise UnsupportedFormat('Variable trace sample count or interval.')
        delays.append(struct.unpack_from(endian+'h',h,108)[0])
    first=min(delays)*1000; last=max(delays)*1000+(ns-1)*dt
    aligned=all((v*1000-first)%dt==0 for v in delays)
    grid=(last-first)//dt+1 if aligned else None
    if grid is not None and grid*nt>max_grid_cells:raise BudgetExceeded('Aligned grid exceeds preflight cell budget.')
    token.check()
    return DelayGeometry(ns,dt,tuple(delays),first,last,aligned,grid,endian,code)
