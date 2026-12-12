"""Structural RSD tests; fixture encoding independent of the indexer."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import pytest
from echodzpro.readers import ByteSource, Limits, CancellationToken, Cancelled, BudgetExceeded
from echodzpro.readers.rsd import index_rsd, RSDStructureError, ROW, KNOWN, EMPTY, UNKNOWN

def v(n):
    out=bytearray()
    while n>=128:
        out.append((n&127)|128);n>>=7
    out.append(n)
    return bytes(out)

def fields(items):
    result=v(len(items))
    for k,data in items:
        n=len(data)
        result+=v(k*8+min(7,n))+(v(n) if n>=7 else b"")+data
    return result

def u(n): return struct.pack("<I",n)
def head(): return fields([(0,u(0xD9264B7C))]).ljust(20480,b"\0")

def record(ch=20,beam=1,ns=8,width=2,tick=0,empty=False,extra=()):
    g=[(0,v(ch)),(12,v(beam)),(7,u(ns))]+list(extra)
    body=b"" if empty else fields(g)+bytes(range(ns*width))
    a=fields([(0,u(0xB7E9DA86)),(4,u(len(body))),(5,u(tick))])+b"\0"*4
    return a+body+struct.pack("<III",0xF98EACBC,len(a)+len(body)+12,0)

def write(tmp_path, data):
    p=tmp_path/"sample.rsd";p.write_bytes(data);return p

@pytest.mark.parametrize("spec",[
    [(20,1)],[(9,4)],[(11,2)],[(13,3)],[(20,1),(21,1)],
    [(20,1),(9,4),(11,2),(13,3)],[(20,1),(20,4)]])
def test_channel_subsets(tmp_path,spec):
    recs=[record(ch,b,tick=123) for ch,b in spec]
    raw=head()+b"".join(recs)
    p=write(tmp_path,raw); result=index_rsd(p)
    assert result.source_sha256==hashlib.sha256(raw).hexdigest()
    assert [(c.channel,c.beam) for c in result.channels]==sorted(spec)
    assert all(c.pulses==1 and c.sample_counts==(8,) and c.bytes_per_sample==(2,) for c in result.channels)
    assert result.records["offset"].tolist()==[20480+sum(map(len,recs[:i])) for i in range(len(recs))]
    assert result.records["time_raw"].tolist()==[123]*len(recs)
    assert not result.records.flags.writeable
    with pytest.raises(ValueError):result.records.setflags(write=True)
    assert p.read_bytes()==raw

def test_unknown_empty_and_repeated_time(tmp_path):
    p=write(tmp_path,head()+record(empty=True)+record(20,1)+record(20,1,width=3)+record(20,99)+record(9,4,width=1))
    ix=index_rsd(p)
    assert ix.records["status"].tolist()==[EMPTY,KNOWN,KNOWN,UNKNOWN,UNKNOWN]
    assert ix.empty_records==1 and ix.unknown_records==2
    assert ix.unknown_groups==((9,4,1),(20,99,1))
    assert ix.channels[0].pulses==2 and ix.channels[0].bytes_per_sample==(2,3)

@pytest.mark.parametrize("kind",["header","record","footer","length","short","trailing","duplicate","varint","field","empty"])
def test_corruption(tmp_path,kind):
    data=bytearray(head()+record())
    if kind=="header":data[2]^=1
    elif kind=="record":data[20482]^=1
    elif kind=="footer":data[-12]^=1
    elif kind=="length":data[-8]^=1
    elif kind=="short":del data[-1:]
    elif kind=="trailing":data+=b"\0"
    elif kind=="duplicate":data=bytearray(head()+record(extra=((7,u(8)),)))
    elif kind=="varint":data[20480:20485]=b"\x80"*5
    elif kind=="field":data[20481]=0x07;data[20482:20487]=b"\xff\xff\xff\xff\x0f"
    elif kind=="empty":data=bytearray(head()+record(empty=True))
    p=write(tmp_path,data)
    with pytest.raises(RSDStructureError):index_rsd(p)
    assert p.read_bytes()==data

def test_small_block_and_progress(tmp_path):
    p=write(tmp_path,head()+record()+record(11,2,width=3))
    events=[]
    ix=index_rsd(ByteSource(p,Limits(block_bytes=8)),progress=lambda d,t:events.append((d,t)))
    assert len(ix.records)==2
    assert events[0]==(0,2*p.stat().st_size) and events[-1]==(2*p.stat().st_size,)*2
    assert all(a[0]<=b[0] for a,b in zip(events,events[1:]))

def test_budget_and_cancellation(tmp_path):
    p=write(tmp_path,head()+record()+record())
    with pytest.raises(BudgetExceeded):index_rsd(p,max_index_bytes=ROW.size)
    token=CancellationToken()
    def progress(d,t):
        if d:token.cancel()
    with pytest.raises(Cancelled):index_rsd(p,token=token,progress=progress)

def test_cli(tmp_path):
    import json
    p=write(tmp_path,head()+record())
    launcher=Path(__file__).resolve().parents[1]/"EchoDZPRO.py"
    q=subprocess.run([sys.executable,str(launcher),"--index-rsd",str(p)],capture_output=True,text=True)
    assert q.returncode==0,q.stderr
    assert json.loads(q.stdout)["channels"][0]["channel"]==20
    p.write_bytes(p.read_bytes()[:-1])
    q=subprocess.run([sys.executable,str(launcher),"--index-rsd",str(p)],capture_output=True,text=True)
    assert q.returncode==1 and "RSD byte" in q.stderr and not q.stdout

def test_real_rsd_index(tmp_path):
    """A known truncated mount is a regression, not a valid original."""
    name=os.environ.get("ECHODZPRO_TEST_RSD")
    if not name:pytest.skip("ECHODZPRO_TEST_RSD not supplied")
    p=Path(name); src=ByteSource(p); digest=src.sha256()
    truncated="af98ae0901098234b0fed906b5f3658444b1a98de6c48b9eb1e920b55dbebf29"
    full="08c52befce8f3850ee98f7bc42a4b9942f3627b4f5d0fe7474bc019243322bcd"
    known_truncations={
        "3d68a2dfd3dd9768def7cf7c2a425a9ecf664d0ee6819f8ba04a5c11dce0c85b":
            (327874685,66522,{9:17000,11:16265,13:16265,20:16988}),
        truncated:(325415005,66020,{9:16867,20:16855,11:16147,13:16147}),
        "c902991d3b78b4fea89a310a6a53a7fee52013f81476fe89eeb0b013eabdd372":
            (321743751,65271,{9:16668,20:16658,11:15971,13:15970}),
    }
    if digest in known_truncations:
        boundary,record_count,expected=known_truncations[digest]
        with pytest.raises(RSDStructureError) as err:index_rsd(src)
        assert err.value.offset==boundary
        # Temporary complete prefix: exact source bytes, not a repaired original.
        q=tmp_path/"complete_prefix.rsd"
        with q.open("wb") as f:
            for block in src.blocks(count=err.value.offset):f.write(block)
        ix=index_rsd(q)
        assert ix.size==boundary and len(ix.records)==record_count
        assert ix.empty_records==4 and ix.unknown_records==0
    else:
        ix=index_rsd(src)
        assert ix.source_sha256==digest
        expected={9:19543,20:19528,11:18605,13:18605} if digest==full else None
        if digest==full:
            assert len(ix.records)==76289 and ix.empty_records==8 and ix.unknown_records==0
    if expected is not None:
        assert {c.channel:c.pulses for c in ix.channels}==expected
        for c in ix.channels:
            assert c.sample_counts==((1865,) if c.beam in (2,3) else (2048,))
            assert c.bytes_per_sample==((3,) if c.beam in (2,3) else (2,))
    assert int(ix.records[-1]["offset"])+int(ix.records[-1]["length"])==ix.size
    assert src.sha256()==digest
