"""Independent synthetic fixtures and optional real RSD regression."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import json
import numpy as np
import pytest
from test_rsd_index import v, fields, u, record, write, head
from echodzpro.readers import RSDRecording, match_times, ByteSource, Limits, CancellationToken, Cancelled, BudgetExceeded
from echodzpro.readers.rsd import RSDStructureError

def items(*values):
    return v(len(values))+b"".join(v(len(x))+x for x in values)

def header():
    a=fields([(0,v(3)),(1,fields([(1,v(200000)),(2,v(200000))]))])
    b=fields([(0,v(4)),(1,fields([(1,v(45000)),(2,v(55000))]))])
    ch=fields([(0,items(v(20),v(21))), (2,items(a,b))])
    return fields([(0,u(0xD9264B7C)),(5,fields([(0,struct.pack("<H",920)),(3,u(1000))])),
                   (6,v(1)+ch)]).ljust(20480,b"\0")

def metadata():
    return [(1,v(4000)),(3,v(1000)),(4,v(10000)),(9,u(0xe0000000)),(10,u(0xc0000000))]

def test_header_and_pulses(tmp_path):
    p=write(tmp_path,header()+record(20,1,ns=4,tick=12,extra=metadata())+
            record(21,1,ns=3,width=3,tick=12)+record(20,1,ns=4,tick=12))
    r=RSDRecording(p)
    assert r.header.software_hundredths==920
    assert r.transducer(20).frequencies_hz==(200000,)
    assert r.transducer(21).frequencies_hz==(45000,55000)
    assert r.transducer(21).port==4
    assert r.transducer(99) is None
    assert r.clock_datetime(12).isoformat()=="1989-12-31T00:16:40.012000"
    a,b=list(r.iter_channel(20,1))
    assert a.metadata.record_offset!=b.metadata.record_offset
    assert a.metadata.time_ms==b.metadata.time_ms==12
    assert a.metadata.latitude_deg==-45 and a.metadata.longitude_deg==-90
    assert a.metadata.depth_m==2
    np.testing.assert_allclose(a.ranges_m(),np.linspace(.5,5,4))
    assert a.words.tolist()==[256,770,1284,1798]
    assert not a.words.flags.writeable
    assert a.raw_payload==bytes(range(8))
    q=next(r.iter_channel(21,1))
    assert q.words.tolist()==[0x020100,0x050403,0x080706]
    assert q.raw_payload==bytes(range(9))
    assert q.legacy_16bit_counts().tolist()==[256,770,1284]
    assert q.ranges_m() is None and q.metadata.depth_m is None
    assert q.metadata.latitude_deg is None and "unvalidated" in q.amplitude_unit
    assert r.summary()["channels"][0]["gps_pulses"]==1

@pytest.mark.parametrize("beam",[1,2,3,4])
def test_single_mode_missing_metadata(tmp_path,beam):
    r=RSDRecording(write(tmp_path,head()+record(99,beam,extra=[(9,u(2147483647)),(1,v(3)),(3,v(4)),(4,v(2))])))
    q=next(r.iter_channel(99,beam))
    assert q.metadata.latitude_deg is None and q.metadata.depth_m is None
    assert not q.metadata.valid_range and r.clock_datetime(0) is None
    assert r.transducer(99) is None

def test_slice_and_budget(tmp_path):
    p=write(tmp_path,head()+record()+record(tick=4))
    r=RSDRecording(p)
    assert [m.time_ms for m in r.iter_channel(20,1,start=1,decode=False)]==[4]
    with pytest.raises(KeyError):list(r.iter_channel(21,1))
    with pytest.raises(ValueError):list(r.iter_channel(20,1,start=3))
    r=RSDRecording(ByteSource(p,Limits(block_bytes=8)))
    with pytest.raises(BudgetExceeded):list(r.iter_channel(20,1))
    assert len(list(r.iter_channel(20,1,decode=False)))==2

def test_cancel(tmp_path):
    r=RSDRecording(write(tmp_path,head()+record()))
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):list(r.iter_channel(20,1,token=token))
    with pytest.raises(Cancelled):r.summary(token=token)

def test_invalid_nested(tmp_path):
    h=fields([(0,u(0xD9264B7C)),(6,b"\x01\x80")]).ljust(20480,b"\0")
    with pytest.raises(RSDStructureError):RSDRecording(write(tmp_path,h+record()))

def test_match_times():
    np.testing.assert_equal(match_times([100,102,104,105,110,200,None],[110,100,104,104,106,None],tolerance_ms=2),
                            [1,-1,-1,-1,0,-1,-1])
    assert match_times([100,101],[100],tolerance_ms=1).tolist()==[0,0]
    assert match_times([0],[],tolerance_ms=0).tolist()==[-1]
    with pytest.raises(ValueError):match_times([1],[1],tolerance_ms=-1)

def test_cli(tmp_path):
    p=write(tmp_path,header()+record(extra=metadata()))
    launcher=Path(__file__).resolve().parents[1]/"EchoDZPRO.py"
    q=subprocess.run([sys.executable,str(launcher),"--decode-rsd",str(p)],capture_output=True,text=True)
    assert q.returncode==0,q.stderr
    assert json.loads(q.stdout)["channels"][0]["transducer"]["frequencies_hz"]==[200000]
    q=subprocess.run([sys.executable,str(launcher),"--decode-rsd",str(p),"--check"],capture_output=True,text=True)
    assert q.returncode==2

def test_real_rsd_decode(tmp_path):
    path=os.environ.get("ECHODZPRO_TEST_RSD")
    if not path:pytest.skip("ECHODZPRO_TEST_RSD not supplied")
    source=ByteSource(path); digest=source.sha256()
    known={"3d68a2dfd3dd9768def7cf7c2a425a9ecf664d0ee6819f8ba04a5c11dce0c85b":327874685,
           "af98ae0901098234b0fed906b5f3658444b1a98de6c48b9eb1e920b55dbebf29":325415005,
           "c902991d3b78b4fea89a310a6a53a7fee52013f81476fe89eeb0b013eabdd372":321743751}
    if digest in known:
        with pytest.raises(RSDStructureError):RSDRecording(source)
        p=tmp_path/"prefix.rsd"
        with p.open("wb") as f:
            for block in source.blocks(count=known[digest]):f.write(block)
    else:p=Path(path)
    r=RSDRecording(p)
    for c in r.channels:
        for j in sorted({0,c.pulses//2,c.pulses-1}):
            q=next(r.iter_channel(c.channel,c.beam,start=j,stop=j+1))
            raw=q.raw_payload; width=q.metadata.bytes_per_sample
            expected=[int.from_bytes(raw[i:i+width],"little") for i in range(0,len(raw),width)]
            assert q.words.tolist()==expected
            assert q.legacy_16bit_counts().tolist()==[int.from_bytes(raw[i:i+2],"little") for i in range(0,2*q.metadata.samples,2)]
            assert q.metadata.record_offset>=20480
        if c.channel in (9,11,13,20) and digest in known:
            assert r.transducer(c.channel).frequencies_hz==((200000,) if c.channel==20 else (245000,275000))
    assert source.sha256()==digest
