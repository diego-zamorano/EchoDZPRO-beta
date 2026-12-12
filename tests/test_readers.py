import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from contextlib import closing
import numpy as np
import pytest
from echodzpro.domain import SourceIdentity
from echodzpro.readers import (ByteSource, FlatArraySource, Limits, CancellationToken, InvalidRecording,
    UnsupportedFormat, SourceChanged, BudgetExceeded, Cancelled, Format, FormatRegistry, Candidate,
    default_registry, preflight_many, SourceCache, CacheBusy, CacheCorrupt)


def write(tmp_path, data, name='source.raw'):
    path = tmp_path/name
    path.write_bytes(data)
    return path


def rsd():
    return b'\x01\x04\x7c\x4b\x26\xd9' + b'\0'*(20480-6) + b'fixture record'


def dat(ns=4):
    h = bytearray(158)
    h[4:8] = ns.to_bytes(4,'little')
    h[112:114] = b'\x80\x3f'; h[126] = 1
    return bytes(h) + np.arange(ns,dtype='<f4').tobytes()


def segy(endian='big', code=5, ext=0, text=b'C01 SYNTHETIC'):
    h = bytearray(400)
    for offset, value in [(16,125),(20,4),(24,code),(300,256),(304,ext)]:
        h[offset:offset+2] = value.to_bytes(2,endian)
    return text.ljust(3200,b' ') + h + b' '*3200*ext + b'\0'*(240+4*(2 if code==3 else 4))


@pytest.mark.parametrize('name,data,fmt,meta', [
    ('record.RSD',rsd(),Format.RSD,False), ('unknown',rsd(),Format.RSD,False),
    ('a.txt',b'SAMPLERATE 8000\r\ntrace fixture',Format.BUBBLES_TXT,False),
    ('a.dat',dat()*2,Format.BUBBLES_DAT,True), ('x.sgy',segy(),Format.SEGY,True),
    ('x.segy',segy('little',3,1),Format.SEGY,True),
    ('x.sgy',segy(text=b'C01 SONARDZPRO SEG-Y REV 1 | SEISMIC SECTION'),Format.SEGY,False),
], ids=["rsd","rsd_no_extension","txt","dat","segy_be","segy_le","segy_sonar"])
def test_candidate(tmp_path,name,data,fmt,meta):
    result = default_registry().detect(ByteSource(write(tmp_path,data,name)))
    assert result.format == fmt and result.size == len(data) and result.needs_metadata == meta
    assert result.evidence


@pytest.mark.parametrize('name,data,error', [
    ('a.rsd',b'bad extension',UnsupportedFormat), ('a.rsd',rsd()[:100],InvalidRecording), ('a.rsd',rsd()[:20480],InvalidRecording),
    ('a.txt',b'SAMPLERATE NaN\nbody',InvalidRecording), ('a.txt',b'SAMPLERATE 0\nbody',InvalidRecording),
    ('a.txt',b'SAMPLERATE 8000',InvalidRecording), ('a.txt',b'SAMPLERATE 8000\n',InvalidRecording),
    ('a.txt',b'GPR data',UnsupportedFormat), ('a.dzt',rsd(),UnsupportedFormat), ('a.bin',b'\0'*1000,UnsupportedFormat),
    ('a.csv',b'X,Y\n1,2',UnsupportedFormat), ('a.dat',b'\0'*200,UnsupportedFormat),
    ('a.dat',dat()[:-1],InvalidRecording), ('a.dat',dat()[:100],InvalidRecording),
    ('a.sgy',segy()[:-1],UnsupportedFormat), ('a.segy',b'\0'*300,InvalidRecording),
    ('a.sgy',segy(code=9),UnsupportedFormat), ('a.sgy',segy(text=b'C01 SONARDZPRO GPR SEG-Y'),UnsupportedFormat),
    ('a.sgy',segy(text='C01 AIRBORNE RADAR'.encode('cp500')),UnsupportedFormat),
    ('a.sgy',rsd(),UnsupportedFormat), ('a.rsd',b'SAMPLERATE 1000\nbody',UnsupportedFormat),
    ('a.bin',rsd(),UnsupportedFormat), ('a.txt',b'',InvalidRecording),
], ids=["rsd_bad","rsd_short","rsd_header_only","txt_nan","txt_zero","txt_no_newline","txt_no_body","txt_gpr","dzt","bin_zero","csv","dat_zero","dat_truncated","dat_short","segy_truncated","segy_short","segy_code","segy_gpr","segy_airborne","segy_rsd","rsd_txt","bin_rsd","txt_empty"])
def test_bad_candidates(tmp_path,name,data,error):
    with pytest.raises(error): default_registry().detect(ByteSource(write(tmp_path,data,name)))


def test_registry_extension_and_conflict(tmp_path):
    source = ByteSource(write(tmp_path,b'fixture'))
    reg = FormatRegistry()
    def a(s,h): return Candidate(Format.RSD,'custom probe',s.size)
    def b(s,h): return Candidate(Format.SEGY,'other probe',s.size)
    reg.register(a)
    assert reg.detect(source).format == Format.RSD
    with pytest.raises(ValueError): reg.register(a)
    reg.register(b)
    with pytest.raises(UnsupportedFormat,match='Conflicting'): reg.detect(source)


def test_batch_error_and_progress(tmp_path):
    good = write(tmp_path,dat(),'a.dat'); bad = write(tmp_path,b'bad','b.txt')
    events = []
    result = preflight_many([good,bad,tmp_path/'missing'],progress=lambda d,t:events.append((d,t)))
    assert [r.candidate is not None for r in result] == [True,False,False]
    assert result[1].error and result[2].error
    assert events == [(0,3),(1,3),(2,3),(3,3)]
    token=CancellationToken()
    def progress(d,t):
        if d==1: token.cancel()
    with pytest.raises(Cancelled): preflight_many([good,bad],token=token,progress=progress)


def test_preflight_cli(tmp_path):
    launcher = Path(__file__).resolve().parents[1]/'EchoDZPRO.py'
    path = write(tmp_path,dat(),'a.dat')
    proc = subprocess.run([sys.executable,str(launcher),'--preflight',str(path)],capture_output=True,text=True)
    assert proc.returncode == 0 and json.loads(proc.stdout)[0]['candidate']['format'] == 'Bubbles DAT'
    proc = subprocess.run([sys.executable,str(launcher),'--preflight',str(path),str(tmp_path/'missing')],capture_output=True,text=True)
    assert proc.returncode == 1 and json.loads(proc.stdout)[1]['error']


@pytest.mark.parametrize('mapped',[False,True])
def test_reads_mapping_unaligned_and_bounds(tmp_path,mapped):
    data = bytes(range(256))*300
    p = write(tmp_path,data)
    s = ByteSource(p,Limits(block_bytes=10000))
    assert s.read(4093,9999,mapped=mapped)==data[4093:14092]
    assert s.read(len(data),0,mapped=mapped)==b''
    for off,n in [(len(data),1),(len(data)+1,0)]:
        with pytest.raises(InvalidRecording): s.read(off,n,mapped=mapped)
    with pytest.raises(BudgetExceeded): s.read(0,10001,mapped=mapped)
    with pytest.raises((ValueError,TypeError)): s.read(-1,1,mapped=mapped)
    assert p.read_bytes()==data
    p.unlink()  # no descriptor or map remains open; Windows CI checks this too


def test_source_change(tmp_path):
    path=write(tmp_path,b'123456789')
    source=ByteSource(path,Limits(block_bytes=3))
    with closing(source.blocks()) as blocks:
        assert next(blocks)==b'123'
        path.write_bytes(b'changed length')
        with pytest.raises(SourceChanged): next(blocks)
    with pytest.raises(SourceChanged): source.read(0,1)


def test_blocks_hash_and_cancellation(tmp_path):
    data=b'abcdefghijklmnopqrstuvwxyz'; p=write(tmp_path,data)
    s=ByteSource(p,Limits(block_bytes=7)); events=[]
    assert b''.join(s.blocks(offset=2,count=21,progress=lambda d,t:events.append((d,t))))==data[2:23]
    assert events==[(0,21),(7,21),(14,21),(21,21)]
    assert s.sha256()==SourceIdentity.from_file(p,stream='test').sha256
    token=CancellationToken()
    def progress(d,t):
        if d>=7: token.cancel()
    with pytest.raises(Cancelled): s.sha256(token=token,progress=progress)
    p.unlink()


@pytest.mark.parametrize('dtype,order',[('>i8','C'),('<f4','F'),('>f8','F'),('u1','C')])
def test_flat_array_blocks(tmp_path,dtype,order):
    a=np.arange(30,dtype=dtype).reshape(5,6)
    raw=b'header'+a.tobytes(order=order)
    p=write(tmp_path,raw); source=ByteSource(p,Limits(block_bytes=17))
    arr=FlatArraySource(source,dtype=dtype,shape=a.shape,offset=6,order=order)
    values=[]
    for start,block in arr.blocks():
        assert start == sum(len(v) for v in values)
        assert block.nbytes<=17 and not block.flags.writeable
        with pytest.raises(ValueError): block.setflags(write=True)
        values.append(block)
    joined=np.concatenate(values).reshape(a.shape,order=order)
    np.testing.assert_array_equal(joined,a)
    assert arr.read(1,1).dtype==np.dtype(dtype)
    with pytest.raises(InvalidRecording): arr.read(29,2)
    with pytest.raises(InvalidRecording): FlatArraySource(source,dtype=dtype,shape=(29,),offset=6)
    p.unlink()


def test_invalid_limits_and_array(tmp_path):
    for kw in [{'block_bytes':0},{'cache_bytes':-1},{'reserve_bytes':True}]:
        with pytest.raises((TypeError,ValueError)): Limits(**kw)
    p=write(tmp_path,b'\0'*8); s=ByteSource(p,Limits(block_bytes=1))
    with pytest.raises(ValueError): FlatArraySource(s,dtype=object,shape=(1,))
    with pytest.raises(ValueError): FlatArraySource(s,dtype='i8',shape=(1,),order='X')
    arr=FlatArraySource(s,dtype='i8',shape=(1,))
    with pytest.raises(BudgetExceeded): list(arr.blocks())
    with pytest.raises(InvalidRecording): ByteSource(tmp_path)


def cache_for(tmp_path,quota=100):
    return SourceCache(tmp_path/'cache',Limits(block_bytes=7,cache_bytes=quota,reserve_bytes=0))


def test_cache_dedup_and_quota(tmp_path):
    p=write(tmp_path,b'abc'*20); c=cache_for(tmp_path,60)
    events=[]; s=c.store(ByteSource(p),progress=lambda d,t:events.append((d,t)))
    digest=hashlib.sha256(p.read_bytes()).hexdigest()
    assert s.path.name==digest+'.blob' and s.sha256()==digest
    assert events[0]==(0,120) and events[-1]==(120,120)
    assert [x[0] for x in events]==sorted(x[0] for x in events)
    duplicate=write(tmp_path,p.read_bytes(),'duplicate')
    assert c.store(ByteSource(duplicate)).path==s.path
    assert c.open_verified(digest).path==s.path
    different=write(tmp_path,b'a','other')
    with pytest.raises(BudgetExceeded): c.store(ByteSource(different))
    assert list(c.root.iterdir())==[s.path] and p.read_bytes()==b'abc'*20


@pytest.mark.parametrize('mode',['hash','copy','final','callback','rename','write'])
def test_cache_failure_atomic(tmp_path,monkeypatch,mode):
    p=write(tmp_path,b'0123456789'*4); c=cache_for(tmp_path)
    token=CancellationToken()
    def progress(d,t):
        if mode=='hash' and d>=7 or mode=='copy' and d>40 or mode=='final' and d==80: token.cancel()
        if mode=='callback' and d>40: raise RuntimeError('callback failed')
    def fail(*args,**kwargs): raise OSError('simulated disk error')
    if mode=='rename': monkeypatch.setattr(os,'replace',fail)
    if mode=='write': monkeypatch.setattr(os,'fsync',fail)
    with pytest.raises(Cancelled if mode in ('hash','copy','final') else RuntimeError if mode=='callback' else OSError):
        c.store(ByteSource(p),token=token,progress=progress)
    assert list(c.root.iterdir())==[] and p.read_bytes()==b'0123456789'*4
    p.unlink()


def test_cache_corrupt_and_lock(tmp_path):
    p=write(tmp_path,b'xyz'); c=cache_for(tmp_path)
    s=c.store(ByteSource(p)); digest=s.sha256()
    s.path.write_bytes(b'abc')
    with pytest.raises(CacheCorrupt): c.open_verified(digest)
    with pytest.raises(CacheCorrupt): c.store(ByteSource(p))
    assert s.path.read_bytes()==b'abc'
    lock=c.root/'.writer.lock'; lock.touch()
    with pytest.raises(CacheBusy): c.store(ByteSource(p))
    assert lock.exists()


def test_disk_reserve(tmp_path,monkeypatch):
    import shutil
    p=write(tmp_path,b'xyz'); c=cache_for(tmp_path)
    monkeypatch.setattr(shutil,'disk_usage',lambda _:shutil._ntuple_diskusage(10,9,1))
    with pytest.raises(BudgetExceeded,match='disk space'): c.store(ByteSource(p))
    assert not list(c.root.iterdir())


def test_cache_source_changes(tmp_path):
    p=write(tmp_path,b'xyz'*10); c=cache_for(tmp_path)
    def progress(d,t):
        if d>30: p.write_bytes(b'changed')
    with pytest.raises(SourceChanged): c.store(ByteSource(p),progress=progress)
    assert not list(c.root.iterdir())


def test_large_real_file_io(tmp_path):
    # Actual 64 MiB disk file, synthetic bytes; no full-array allocation in reader.
    import tracemalloc
    path=tmp_path/'large.raw'; block=bytes(range(256))*4096; h=hashlib.sha256()
    with path.open('wb') as f:
        for _ in range(64): f.write(block); h.update(block)
    limits=Limits(block_bytes=1024**2,cache_bytes=64*1024**2,reserve_bytes=0)
    s=ByteSource(path,limits)
    tracemalloc.start()
    try:
        assert s.sha256()==h.hexdigest()
        c=SourceCache(tmp_path/'cache',limits); result=c.store(s)
        assert result.read(63*1024**2,1024**2,mapped=True)==block
        assert result.sha256()==h.hexdigest()
        _,peak=tracemalloc.get_traced_memory()
    finally: tracemalloc.stop()
    assert peak < 8*1024**2  # Python allocations only, not OS page cache / total RSS


@pytest.mark.parametrize("mapped", [False, True])
def test_windows_stat_interfaces_differ(tmp_path, monkeypatch, mapped):
    """Exercise Windows-like unequal metadata on real file reads."""
    from types import SimpleNamespace
    from echodzpro.readers import io
    actual = os.fstat
    def windows_like(fd):
        s = actual(fd)
        return SimpleNamespace(st_dev=0, st_ino=0, st_size=s.st_size,
            st_mode=s.st_mode, st_mtime_ns=s.st_mtime_ns//100*100,
            st_ctime_ns=s.st_ctime_ns//100*100)
    monkeypatch.setattr(io, "_WINDOWS", True)
    monkeypatch.setattr(io.os, "fstat", windows_like)
    p=write(tmp_path,b"abcdef")
    source=ByteSource(p,Limits(block_bytes=3))
    assert source.read(1,3,mapped=mapped)==b"bcd"
    assert source.sha256()==hashlib.sha256(b"abcdef").hexdigest()
    p.write_bytes(b"changed")
    with pytest.raises(SourceChanged): source.read(0,1)


def test_windows_descriptor_change_detected(tmp_path,monkeypatch):
    from types import SimpleNamespace
    from echodzpro.readers import io
    actual=os.fstat
    changed=False
    def windows_like(fd):
        s=actual(fd)
        return SimpleNamespace(st_dev=0,st_ino=0,st_size=s.st_size,
            st_mode=s.st_mode,st_mtime_ns=s.st_mtime_ns+int(changed),
            st_ctime_ns=s.st_ctime_ns)
    monkeypatch.setattr(io,"_WINDOWS",True)
    monkeypatch.setattr(io.os,"fstat",windows_like)
    p=write(tmp_path,b"abc")
    source=ByteSource(p)
    changed=True
    with pytest.raises(SourceChanged): source.read(0,1)


def test_same_size_source_change(tmp_path):
    p=write(tmp_path,b"abc")
    source=ByteSource(p)
    old=p.stat()
    p.write_bytes(b"def")
    os.utime(p,ns=(old.st_atime_ns,old.st_mtime_ns+2_000_000_000))
    with pytest.raises(SourceChanged): source.read(0,1)
