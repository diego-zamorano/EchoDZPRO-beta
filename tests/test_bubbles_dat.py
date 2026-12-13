import hashlib
import numpy as np
import pytest
from echodzpro.readers.bubbles_dat import read_bubbles_dat
from echodzpro.readers.io import InvalidRecording, BudgetExceeded, Cancelled, CancellationToken
from echodzpro.readers.rsd_project import import_many,reopen_rsd
from echodzpro.projects import save_project
from echodzpro.annotations import Mark,erase_marks
from echodzpro.picking.files import save_picking,load_picking
from echodzpro.waypoints import write_waypoint

def make(tmp_path):
    p=tmp_path/"samples.dat"
    a=np.array([[1.5,-2.5,0],[3.25,8,-0.125],[10,-8,2]],dtype="<f4")
    h=bytearray(158);h[4:8]=(3).to_bytes(4,"little");h[112:114]=bytes([128,63]);h[126]=1
    p.write_bytes(b"".join(bytes(h)+a[:,j].tobytes() for j in range(3)))
    return p,a

def gps(tmp_path):
    p=tmp_path/"gps.csv"
    p.write_text("""Trace,Latitude_deg,Longitude_deg,Altitude_m,UTC_seconds
1,-50,-73,150,86399
2,-50.1,-73.1,,0
3,-50.2,-73.2,151,0
""")
    return p

@pytest.mark.parametrize("disk", [False, True])
def test_dat_values(tmp_path,disk):
    p,a=make(tmp_path)
    q=read_bubbles_dat(p,sample_rate_hz=8000,csv_path=gps(tmp_path),cache_directory=tmp_path if disk else None)
    np.testing.assert_array_equal(q.amplitudes,a)
    np.testing.assert_array_equal(q.sample_axes[0].values,[0,.125,.25])
    np.testing.assert_array_equal(q.trace_axes[0].values,[86399,86400,86400])
    assert q.source.sha256==hashlib.sha256(p.read_bytes()).hexdigest()
    assert not q.amplitudes.flags.writeable and q.coordinates.crs=="EPSG:4326"
    assert np.isnan(q.coordinates.z[1]) and q.coordinates.vertical_reference is None

def test_no_gps(tmp_path):
    p,_=make(tmp_path)
    q=read_bubbles_dat(p,sample_rate_hz=1234.5)
    assert q.coordinates is None and not q.trace_axes
    with pytest.raises(InvalidRecording):read_bubbles_dat(p)

@pytest.mark.parametrize("mode",["header","nan","truncated"])
def test_corrupt(tmp_path,mode):
    p,_=make(tmp_path); b=bytearray(p.read_bytes())
    if mode=="header":b[170]=1
    elif mode=="nan":b[158:162]=np.array([np.nan],dtype="<f4").tobytes()
    else:b.pop()
    p.write_bytes(b)
    with pytest.raises(InvalidRecording):read_bubbles_dat(p,sample_rate_hz=8000)

@pytest.mark.parametrize("text",["Latitude_deg,Longitude_deg\n-50,-73\n","Trace,Latitude_deg,Longitude_deg\n1,-50,-73\n3,-50,-73\n2,-50,-73\n","Latitude_deg,Longitude_deg\n-91,-73\n-50,-73\n-50,-73\n"])
def test_invalid_csv(tmp_path,text):
    p,_=make(tmp_path); c=tmp_path/"bad.csv";c.write_text(text)
    with pytest.raises(InvalidRecording):read_bubbles_dat(p,sample_rate_hz=8000,csv_path=c)

def test_budget_cancel(tmp_path):
    p,_=make(tmp_path)
    with pytest.raises(BudgetExceeded):read_bubbles_dat(p,sample_rate_hz=8000,max_profile_bytes=1)
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):read_bubbles_dat(p,sample_rate_hz=8000,token=token)

def test_project_dat_marks_roundtrip(tmp_path):
    p,a=make(tmp_path);c=gps(tmp_path)
    result=import_many([p],mixed=True,dat_options={str(p.resolve()):{"sample_rate_hz":7999.3,"csv_path":str(c)}})
    project=result.project;e=project.entries[0]
    mark=Mark("brush","#abcdef",((1.,.1),(2.,.2)))
    project.set_marks(e.id,False,[mark])
    path=save_project(project,tmp_path/"data.echo")
    c.unlink()
    restored=reopen_rsd(path,mixed=True).project
    assert restored.marks(e.id)==(mark,)
    q=restored.entries[0].profile
    np.testing.assert_array_equal(q.amplitudes,a)
    np.testing.assert_array_equal(q.trace_axes[0].values,[86399,86400,86400])
    np.testing.assert_array_equal(q.sample_axes[0].values,e.profile.sample_axes[0].values)
    assert q.coordinates.crs=="EPSG:4326"

def test_erase_segment():
    a=Mark("brush","#ff0000",((0.,0.),(10.,0.)))
    b=Mark("poi","#123456",((5.,10.),),"P1")
    assert erase_marks((a,b),5.,0.,1.,1.)==(b,)
    assert Mark.load(a.dump())==a

def test_picking_and_waypoint(tmp_path):
    p,_=make(tmp_path); c=gps(tmp_path)
    q=import_many([p],mixed=True,dat_options={str(p.resolve()):{"sample_rate_hz":8000,"csv_path":c}}).project.entries[0]
    out=tmp_path/"p.epick";save_picking(q.catalog,out)
    restored=load_picking(q.profile,out)
    assert restored.active_id==q.catalog.active_id
    wp=tmp_path/"wp.kmz";write_waypoint(wp,"A & B",q.profile,1,"EPSG:4326")
    import zipfile
    with zipfile.ZipFile(wp) as z:
        xml=z.read("doc.kml").decode()
    assert "A &amp; B" in xml and "OriginalRecordID" in xml and "-73.100000000000,-50.100000000000" in xml


def test_latlon_export_with_no_header(tmp_path):
    p, data = make(tmp_path)
    csv = tmp_path / "line_LatLon.csv"
    rows = "-50.84,-73.10,184.12,1\n-50.84,-73.10,184.12,2\n-50.85,-73.12,185,3\n"
    csv.write_text(rows, encoding="utf-8-sig")
    profile = read_bubbles_dat(p, sample_rate_hz=8000, csv_path=csv)
    c = profile.coordinates
    assert c.crs == "EPSG:4326"
    np.testing.assert_array_equal(c.x, [-73.10,-73.10,-73.12])
    np.testing.assert_array_equal(c.y, [-50.84,-50.84,-50.85])
    np.testing.assert_array_equal(c.z, [184.12,184.12,185])
    np.testing.assert_array_equal(profile.amplitudes, data)
    for name, text in [("plain.csv",rows), ("bad_latlon.csv",rows.replace(",2",",1")),
                       ("bad_LatLon.csv",rows.replace("-50.85","-91"))]:
        bad = tmp_path / name
        bad.write_text(text)
        with pytest.raises(InvalidRecording):
            read_bubbles_dat(p, sample_rate_hz=8000, csv_path=bad)
