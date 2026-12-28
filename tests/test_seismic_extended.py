import struct
import numpy as np
import pytest
from echodzpro.readers.seismic_extended import read_extended, reflex_info, canonical, ibm32
from echodzpro.readers.rsd_project import import_many, import_recording,reopen_rsd
from echodzpro.readers import InvalidRecording, BudgetExceeded, CancellationToken, Cancelled, default_registry, ByteSource, Format
from echodzpro.projects import ProjectError, save_project

def reflex(tmp_path,modern=False,processed=False):
    ns,nt=4,3
    p=tmp_path/("line.01T" if processed else "line.DAT")
    q=p.with_suffix(".01R" if processed else ".PAR")
    b=bytearray(3568 if modern else 2196)
    for i,s in [(13,b"METER"),(14,b"ms")]:
        o=(i-1)*21;b[o]=len(s);b[o+1:o+1+len(s)]=s
    a=[0]*16;a[0]=ns;a[1]=nt;a[8]=3
    c=[0.]*20;c[1]=.125;c[2]=ns*.125
    struct.pack_into("<16i2i20d" if modern else "<16h2i20f",b,420,*a,nt,0,*c)
    q.write_bytes(b)
    with p.open("wb") as f:
        for j in range(nt):
            h=bytearray(158)
            struct.pack_into("<ii",h,0,j+1,ns)
            if not processed:
                struct.pack_into("<d",h,38,100.)
                struct.pack_into("<dd",h,54,630000.+j,4370000.+j)
            f.write(h);f.write(np.arange(j,j+ns,dtype="<f4").tobytes())
    return p,q

def csv_file(path,n=3):
    path.write_text("Trace,Latitude_deg,Longitude_deg,Altitude_m,UTC_seconds\n"+"\n".join(f"{j+1},-50.{j+1},-73.1,185,80000" for j in range(n)))

@pytest.mark.parametrize("modern,processed",[(False,False),(True,True)])
def test_reflex_pair(tmp_path,modern,processed):
    p,q=reflex(tmp_path,modern,processed)
    assert canonical(q)==p
    assert default_registry().detect(ByteSource(q)).format is Format.REFLEX
    a=read_extended(q)
    assert a.shape==(4,3) and a.sample_axes[0].values[-1]==.375
    np.testing.assert_array_equal(a.amplitudes[:,1],[1,2,3,4])
    assert (a.coordinates is None)==processed
    assert a.source.stream==("reflex:processed" if processed else "reflex:raw")
    if not processed:
        assert a.coordinates.crs is None and a.coordinates.x[0]==630000
    result=import_many([p,q],mixed=True)
    assert len(result.project.entries)==1

def test_reflex_csv_project(tmp_path):
    p,q=reflex(tmp_path,True,True); csv=p.with_suffix(".CSV");csv_file(csv)
    a=import_recording(p).project
    assert a.entries[0].profile.coordinates.crs=="EPSG:4326"
    out=tmp_path/"test.echo";save_project(a,out);csv.unlink()
    b=reopen_rsd(out,mixed=True).project
    np.testing.assert_array_equal(a.entries[0].profile.coordinates.y,b.entries[0].profile.coordinates.y)
    q.write_bytes(q.read_bytes()+b"\0")
    with pytest.raises(Exception):reopen_rsd(out,mixed=True)
    with pytest.raises(Exception):save_project(a,out)

def test_reflex_wrong_csv(tmp_path):
    p,q=reflex(tmp_path,True,True);csv_file(p.with_suffix(".csv"),2)
    with pytest.raises(InvalidRecording):read_extended(p)


def test_project_rejects_late_reflex_companion_change(tmp_path):
    source, header = reflex(tmp_path, modern=True, processed=True)
    project = import_recording(source).project
    target = save_project(project, tmp_path / "previous.echo")
    before = target.read_bytes()

    def progress(stage, done, total):
        if done == total - 1:
            raw = bytearray(header.read_bytes())
            raw[-1] ^= 1
            header.write_bytes(raw)

    with pytest.raises(ProjectError, match="SHA-256|changed during save"):
        save_project(project, target, progress=progress)
    assert target.read_bytes() == before
    assert not list(tmp_path.glob(".echo-*.tmp"))


@pytest.mark.parametrize("link_kind", ["symbolic", "hard"])
def test_project_rejects_reflex_companion_as_destination(tmp_path, link_kind):
    source, header = reflex(tmp_path)
    target = tmp_path / "different.echo"
    if link_kind == "symbolic":
        header.rename(target)
        try:
            header.symlink_to(target)
        except OSError:
            pytest.skip("Symlink creation unavailable")
    else:
        target.hardlink_to(header)
    project = import_recording(source).project
    before = header.read_bytes()

    with pytest.raises(ProjectError, match="overwrite.*companion"):
        save_project(project, target)

    assert header.read_bytes() == target.read_bytes() == before
    assert header.samefile(target)
    assert not list(tmp_path.glob(".echo-*.tmp"))


def test_project_revalidates_reflex_companion_after_last_profile(tmp_path):
    first_dir, second_dir = tmp_path / "first", tmp_path / "second"
    first_dir.mkdir()
    second_dir.mkdir()
    source, header = reflex(first_dir)
    second, _ = reflex(second_dir, processed=True)
    project = import_many([source, second], mixed=True).project
    target = save_project(project, tmp_path / "saved.echo")
    assert len(reopen_rsd(target, mixed=True).project.entries) == 2
    before = header.read_bytes()

    def progress(stage, done, total):
        if stage.startswith(second.name):
            header.write_bytes(before[:-1] + bytes([before[-1] ^ 1]))

    with pytest.raises(ProjectError, match="SHA-256"):
        reopen_rsd(target, mixed=True, progress=progress)


def test_project_round_trip_through_linked_destination_directory(tmp_path):
    source, _ = reflex(tmp_path)
    real_dir = tmp_path / "nested" / "real"
    real_dir.mkdir(parents=True)
    alias_dir = tmp_path / "alias"
    try:
        alias_dir.symlink_to(real_dir, target_is_directory=True)
    except OSError:
        pytest.skip("Directory symlink creation unavailable")

    project = import_recording(source).project
    target = alias_dir / "saved.echo"
    save_project(project, target)
    restored = reopen_rsd(target, mixed=True).project
    assert restored.entries[0].path == source.resolve()

@pytest.mark.parametrize("endian,code,values",[
    (">",1,[0x41100000,0xc1200000,0x40800000,0]),
    ("<",5,[1.,-2.,.5,0.]),(">",2,[1,-2,3,0]),("<",3,[1,-2,3,0])])
def test_segy(tmp_path,endian,code,values):
    p=tmp_path/"a.sgy";b=bytearray(400)
    for off,val in [(16,125),(20,4),(24,code),(54,1),(300,256),(302,1),(304,0)]:struct.pack_into(endian+"H",b,off,val)
    h=bytearray(240)
    for off,val in [(68,1),(70,-100),(88,3),(114,4),(116,125)]:struct.pack_into(endian+"h",h,off,val)
    struct.pack_into(endian+"ii",h,72,-7300,-5000)
    v=struct.pack(endian+{1:"4I",2:"4i",3:"4h",5:"4f"}[code],*values)
    p.write_bytes(b"C01 SYNTHETIC".ljust(3200,b" ")+b+h+v)
    a=read_extended(p,crs="EPSG:4326")
    np.testing.assert_array_equal(a.amplitudes[:,0],[1,-2,.5,0] if code in (1,5) else values)
    assert a.coordinates.x[0]==-73 and a.coordinates.y[0]==-50
    out=tmp_path/"t.echo";save_project(import_recording(p,dat_options={"crs":"EPSG:4326"}).project,out)
    np.testing.assert_array_equal(reopen_rsd(out,mixed=True).project.entries[0].profile.amplitudes,a.amplitudes)

def test_bin(tmp_path):
    p=tmp_path/"a.bin";p.write_bytes(np.arange(12,dtype="<f4").tobytes());csv_file(p.with_suffix(".csv"))
    with pytest.raises(InvalidRecording):read_extended(p)
    a=read_extended(p,samples_per_trace=4,sample_rate_hz=8000)
    np.testing.assert_array_equal(a.amplitudes[:,1],[4,5,6,7])
    assert a.coordinates.crs=="EPSG:4326"
    with pytest.raises(InvalidRecording):read_extended(p,samples_per_trace=5,sample_rate_hz=8000)
    with pytest.raises(BudgetExceeded):read_extended(p,samples_per_trace=4,sample_rate_hz=8000,max_profile_bytes=100)
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):read_extended(p,samples_per_trace=4,sample_rate_hz=8000,token=token)
    out=tmp_path/"t.echo";save_project(import_recording(p,dat_options={"samples_per_trace":4,"sample_rate_hz":8000}).project,out)
    assert reopen_rsd(out,mixed=True).project.entries[0].profile.shape==(4,3)

def test_projected_reflex_basemap(tmp_path):
    from echodzpro.ui.basemap import projected_track
    from echodzpro.georeference import native_track
    p,_=reflex(tmp_path)
    result=import_recording(p,dat_options={"crs":"EPSG:32718"})
    a=result.project.entries[0].profile
    out=projected_track(native_track(a),a,result.project)
    assert out is not None and out.reference=="EPSG:3857"
    assert a.coordinates.x[0]==630000

def test_bin_projected_roundtrip(tmp_path):
    p = tmp_path / "section.bin"
    p.write_bytes(np.arange(8, dtype="<f4").tobytes())
    csv = tmp_path / "section_UTM.csv"
    csv.write_text("632834.11,4369527.68,183.09,1\n632834.11,4369527.68,183.09,2\n")
    opts = dict(samples_per_trace=4, sample_rate_hz=8000, csv_path=csv, crs="EPSG:32718")
    project = import_recording(p, dat_options=opts).project
    out = tmp_path / "profile.echo"
    save_project(project, out)
    csv.unlink()
    restored = reopen_rsd(out, mixed=True).project.entries[0].profile
    c = restored.coordinates
    assert (c.crs, c.x_unit, c.y_unit, c.z_unit) == ("EPSG:32718","m","m","m")
    np.testing.assert_array_equal(c.x, [632834.11]*2)
    np.testing.assert_array_equal(c.y, [4369527.68]*2)
    np.testing.assert_array_equal(c.z, [183.09]*2)
    np.testing.assert_array_equal(restored.record_ids, [1,2])
    np.testing.assert_array_equal(restored.amplitudes, np.arange(8).reshape(2,4).T)


@pytest.mark.parametrize("rows,crs", [
    ("1,2,3,1", "EPSG:4326"), ("1,2,3,1", "EPSG:2263"),
    ("1,2,3,2", "EPSG:32718"), ("1,2,nan,1", "EPSG:32718"),
    ("1,2,3,1\n2,3,4,2", "EPSG:32718"), ("", "EPSG:32718"),
    ("1,2,3,1", None), ("1,2,3,1,5", "EPSG:32718")])
def test_bin_invalid_coordinates(tmp_path, rows, crs):
    p = tmp_path / "section.bin"
    p.write_bytes(np.arange(4, dtype="<f4").tobytes())
    csv = p.with_suffix(".csv")
    csv.write_text(rows)
    with pytest.raises(InvalidRecording):
        read_extended(p, samples_per_trace=4, sample_rate_hz=8000, csv_path=csv, crs=crs)
