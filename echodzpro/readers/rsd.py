"""Garmin RSD structural index (zero-based byte offsets, no decoding).

Based on SonarDZPRO v3.122 indexRSD/fieldsAt/varint/fixed/value.
Unknown acoustic bodies are retained, never classified by guesswork.
"""
from dataclasses import dataclass
from collections import Counter
import struct
import numpy as np
from .io import ByteSource, CancellationToken, InvalidRecording, BudgetExceeded, report

HEADER_BYTES = 20480
HEADER_MAGIC = 0xD9264B7C
RECORD_MAGIC = 0xB7E9DA86
FOOTER_MAGIC = 0xF98EACBC
# All optional integer metadata is raw; -1 indicates absent. No timestamps
# or geographic reference are inferred at this stage.
ROW = struct.Struct("<QQQqqqqqB")
DTYPE = np.dtype([("offset","<u8"),("length","<u8"),("payload_offset","<u8"),
                  ("channel","<i8"),("beam","<i8"),("samples","<i8"),
                  ("time_raw","<i8"),("payload_bytes","<i8"),("status","u1")])
EMPTY, KNOWN, UNKNOWN = 0, 1, 2
BEAMS = {1:"Traditional",2:"SideVu Port",3:"SideVu Starboard",4:"ClearVu"}

class RSDStructureError(InvalidRecording):
    def __init__(self, offset, message):
        self.offset = offset
        super().__init__(f"RSD byte {offset}: {message}")

class _Window:
    def __init__(self, source, token):
        self.source, self.token = source, token
        self.base, self.data = -1, b""
    def get(self, pos, count, end):
        if pos < 0 or count < 0 or pos > end or count > end-pos:
            raise RSDStructureError(pos,"Field exceeds enclosing structure or file.")
        if count > self.source.limits.block_bytes:
            raise BudgetExceeded("RSD metadata read exceeds block budget.")
        if not (self.base <= pos and pos+count <= self.base+len(self.data)):
            self.base = pos
            self.data = self.source.read(pos,min(self.source.limits.block_bytes,self.source.size-pos),token=self.token)
        return self.data[pos-self.base:pos-self.base+count]

def _var(w,pos,end):
    n=0
    for shift in range(0,35,7):
        b=w.get(pos,1,end)[0]
        pos+=1
        if shift == 28 and b > 15:
            raise RSDStructureError(pos-1,"Variable integer exceeds uint32.")
        n |= (b&127)<<shift
        if b<128:
            return n,pos
    raise RSDStructureError(pos,"Invalid variable integer.")

def _fields(w,pos,end):
    n,pos=_var(w,pos,end)
    if n>128:
        raise RSDStructureError(pos,"Too many fields.")
    fields={}
    for _ in range(n):
        key,pos=_var(w,pos,end)
        field,length=key//8,key%8
        if field>255 or field in fields:
            raise RSDStructureError(pos,"Invalid or duplicate field ID.")
        if length==7:
            length,pos=_var(w,pos,end)
        if length>end-pos:
            raise RSDStructureError(pos,"Truncated field.")
        fields[field]=(pos,length)
        pos+=length
    return fields,pos

def _fixed(w,fields,k):
    if k not in fields:
        return -1
    pos,n=fields[k]
    if not 1<=n<=8:
        raise RSDStructureError(pos,"Unsupported fixed integer length.")
    v=int.from_bytes(w.get(pos,n,pos+n),"little")
    if v>2**63-1:
        raise RSDStructureError(pos,"Integer exceeds index representation.")
    return v

def _value(w,fields,k):
    if k not in fields:
        return -1
    pos,n=fields[k]
    v,stop=_var(w,pos,pos+n)
    if stop!=pos+n:
        raise RSDStructureError(pos,"Unexpected trailing bytes in variable integer.")
    return v

@dataclass(frozen=True,slots=True)
class ChannelSummary:
    channel: int
    beam: int
    role: str
    pulses: int
    sample_counts: tuple[int,...]
    bytes_per_sample: tuple[int,...]

@dataclass(frozen=True,slots=True)
class RSDIndex:
    source_sha256: str
    size: int
    records: np.ndarray
    channels: tuple[ChannelSummary,...]
    empty_records: int
    unknown_records: int
    header_fields: tuple[tuple[int,int,int],...]
    unknown_groups: tuple[tuple[int,int,int],...]
    def summary(self):
        from dataclasses import asdict
        return {"source_sha256":self.source_sha256,"size":self.size,
                "records":len(self.records),"empty_records":self.empty_records,
                "unknown_records":self.unknown_records,
                "channels":[asdict(c) for c in self.channels],
                "unknown_groups":[{"channel":c,"beam":b,"records":n} for c,b,n in self.unknown_groups]}

def index_rsd(source, *, token=None, progress=None, max_index_bytes=64*1024**2):
    """Strict whole-file scan. Publish no index on cancellation or corruption.

    Progress is in bytes over two passes (index and SHA-256). Index budget
    limits packed rows; immutable publication temporarily copies that buffer.
    No amplitudes are allocated. Repeated pings are retained verbatim.
    """
    if not isinstance(source,ByteSource):
        source=ByteSource(source)
    if isinstance(max_index_bytes,bool) or not isinstance(max_index_bytes,int) or max_index_bytes<ROW.size:
        raise ValueError("Invalid RSD index budget.")
    token=token or CancellationToken()
    size=source.size
    report(token,progress,0,2*size)
    if size<=HEADER_BYTES:
        raise RSDStructureError(0,"Truncated header or no records.")
    w=_Window(source,token)
    h,_=_fields(w,0,HEADER_BYTES)
    if _fixed(w,h,0)!=HEADER_MAGIC:
        raise RSDStructureError(0,"Invalid file signature.")
    rows=bytearray()
    counts=Counter()
    unknown_counts=Counter()
    samples={}
    widths={}
    pos=HEADER_BYTES
    empty=unknown=0
    while pos<size:
        token.check()
        a,k=_fields(w,pos,size)
        if _fixed(w,a,0)!=RECORD_MAGIC:
            raise RSDStructureError(pos,"Invalid record signature.")
        nbytes=_fixed(w,a,4)
        body=k+4
        stop=body+nbytes
        if nbytes<0 or body>size or stop+12>size:
            raise RSDStructureError(pos,"Truncated or invalid record length.")
        magic,length=struct.unpack("<II",w.get(stop,8,size))
        end=stop+12
        if magic!=FOOTER_MAGIC or length!=end-pos:
            raise RSDStructureError(pos,"Invalid footer signature or record length.")
        tick=_fixed(w,a,5)
        ch=beam=ns=-1
        payload=body
        status=EMPTY
        if nbytes:
            g,payload=_fields(w,body,stop)
            ns=_fixed(w,g,7)
            beam=_value(w,g,12)
            ch=_value(w,g,0)
            nb=stop-payload
            if ch>=0 and beam in BEAMS and ns>0 and nb in (2*ns,3*ns):
                status=KNOWN
                key=(ch,beam)
                counts[key]+=1
                samples.setdefault(key,set()).add(ns)
                widths.setdefault(key,set()).add(nb//ns)
            else:
                status=UNKNOWN
                unknown+=1
                unknown_counts[ch,beam]+=1
        else:
            empty+=1
        if len(rows)+ROW.size>max_index_bytes:
            raise BudgetExceeded(f"RSD index budget exceeded at byte {pos}.")
        rows.extend(ROW.pack(pos,end-pos,payload,ch,beam,ns,tick,stop-payload,status))
        pos=end
        if len(rows)//ROW.size%2048==0:
            report(token,progress,pos,2*size)
    if not counts and not unknown:
        raise RSDStructureError(HEADER_BYTES,"No nonempty acoustic records.")
    report(token,progress,size,2*size)
    digest=source.sha256(token=token,progress=lambda done,total:report(token,progress,size+done,2*size))
    out=np.frombuffer(bytes(rows),dtype=DTYPE)
    channels=tuple(ChannelSummary(ch,beam,BEAMS[beam],counts[ch,beam],
                     tuple(sorted(samples[ch,beam])),tuple(sorted(widths[ch,beam])))
                   for ch,beam in sorted(counts))
    return RSDIndex(digest,size,out,channels,empty,unknown,
                    tuple((key,*h[key]) for key in sorted(h)),
                    tuple((c,b,n) for (c,b),n in sorted(unknown_counts.items())))
