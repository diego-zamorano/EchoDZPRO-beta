import numpy as np
import pytest
from pathlib import Path
from dataclasses import replace
from echodzpro.projects.merge import make_plan,write_merge,read_archive,intervals
from echodzpro.readers.bubbles_txt import import_bubbles_txt
from echodzpro.readers.rsd_project import import_recording,reopen_rsd
from echodzpro.projects import Project,save_project,Entry
from echodzpro.picking import Pick
from echodzpro.domain import Profile,NativeCoordinates
from echodzpro.readers.io import CancellationToken,Cancelled

def file(tmp_path,name,start,latstart):
    p=tmp_path/name
    lines=["SAMPLERATE 8000"]
    for i in range(4):
        lat=latstart+i*.006
        words="".join(f"{v*65536:08x}" for v in range(i+1,i+9))
        lines.append(f"TRAZA S50{lat:09.6f} W07310.000000 Z180.0 UTC1200{start+i:02d} 0x{words}")
    p.write_text("\n".join(lines)+"\n",encoding="ascii")
    e=import_bubbles_txt(p).project.entries[0]
    return replace(e,catalog=e.catalog.edit(1,[(e.profile.key_at(j),Pick(.25)) for j in range(4)]))
@pytest.fixture
def pair(tmp_path):
    return file(tmp_path,"a_2018-11-16.txt",1,30),file(tmp_path,"b_2018-11-16.txt",5,30.024)

def test_plan_and_interval(pair):
    a,b=pair
    plan=make_plan([b,a])
    assert plan.entries==(a,b) and plan.gaps_s==(1.,)
    assert intervals(plan,2,6)==[(0,2,4),(1,0,2)]
    assert plan.gaps_m[0]<30 and plan.turns[0]<1e-4
    with pytest.raises(ValueError):make_plan(pair,max_distance=1)
    with pytest.raises(ValueError):make_plan(pair,max_seconds=0)

@pytest.mark.parametrize("ext",[".txt",".sgy"])
def test_output_reopen(tmp_path,pair,ext):
    a,b=pair
    out=tmp_path/("merged"+ext);plan=make_plan(pair)
    write_merge(plan,out,start=2,stop=6)
    result=import_recording(out).project
    e=result.entries[0]
    expected=np.concatenate([a.profile.amplitudes[:,2:],b.profile.amplitudes[:,:2]],axis=1)
    np.testing.assert_array_equal(e.profile.amplitudes,expected)
    assert len(e.catalog.get(1).picks)==4
    if ext==".sgy":
        import struct
        with out.open("rb") as f:
            f.seek(3600+70);h=f.read(20)
        assert struct.unpack_from(">h",h,0)[0]==-1000
        assert struct.unpack_from(">h",h,18)[0]==2
    arch=read_archive(out,e.profile.source.sha256)
    assert [v["records"] for v in arch["sources"]]==[[3,4],[1,2]]
    path=tmp_path/"merged.echo";save_project(result,path)
    r=reopen_rsd(path,mixed=True).project.entries[0]
    np.testing.assert_array_equal(r.profile.amplitudes,expected)
    assert len(r.catalog.get(1).picks)==4
    with pytest.raises(FileExistsError):write_merge(plan,out)

def test_spatial_only(pair,tmp_path):
    def no_utc(e):
        p=e.profile
        q=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,sample_axes=p.sample_axes,coordinates=p.coordinates)
        return Entry.create(e.id,e.path,q)
    a,b=map(no_utc,pair)
    plan=make_plan([b,a])
    assert plan.spatial_only and plan.entries==(a,b)
    with pytest.raises(ValueError,match="Confirm"):write_merge(plan,tmp_path/"out.sgy")
    out=write_merge(plan,tmp_path/"out.sgy",confirm_spatial=True)
    assert not import_recording(out).project.entries[0].profile.trace_axes

def test_cancel_and_source_change(tmp_path,pair):
    plan=make_plan(pair);out=tmp_path/"out.sgy"
    token=CancellationToken();token.cancel()
    with pytest.raises(Cancelled):write_merge(plan,out,token=token)
    assert not out.exists()
    with pair[0].path.open("ab") as f:f.write(b"\n")
    with pytest.raises(ValueError,match="Source changed"):write_merge(plan,out)
    assert not out.exists()

def test_no_flip(pair):
    a,b=pair
    p=b.profile.take_traces([3,2,1,0])
    # spatial-only reversed geometry cannot be merged by reversing traces.
    q=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,record_ids=p.record_ids,amplitude_unit=p.amplitude_unit,sample_axes=p.sample_axes,coordinates=p.coordinates)
    b=Entry.create(b.id,b.path,q)
    with pytest.raises(ValueError):make_plan([a,b])


def test_real_txt_merge(tmp_path):
    import os
    path=os.environ.get("ECHODZPRO_TEST_TXT")
    if not path:pytest.skip("Real Bubbles TXT fixture not supplied")
    from echodzpro.readers.bubbles_txt import _header
    # Use consecutive original records, not synthetic coordinates or amplitudes.
    with open(path,"rb") as f:
        head=f.readline();lines=[f.readline() for _ in range(64)]
    headers=[_header(l.strip(),i+1,0,0)[0] for i,l in enumerate(lines)]
    k=next(i for i in range(24,40) if headers[i].utc_seconds>headers[i-1].utc_seconds)
    a=tmp_path/"Dickson_2018-11-21_a.txt";b=tmp_path/"Dickson_2018-11-21_b.txt"
    a.write_bytes(head+b"".join(lines[:k]));b.write_bytes(head+b"".join(lines[k:]))
    e1=import_bubbles_txt(a).project.entries[0];e2=import_bubbles_txt(b).project.entries[0]
    plan=make_plan([e2,e1])
    assert plan.entries==(e1,e2)
    out=write_merge(plan,tmp_path/"Dickson_2018-11-21_merged.txt")
    assert out.read_bytes().splitlines()==(head+b"".join(lines)).splitlines()
    q=import_recording(out).project.entries[0].profile
    np.testing.assert_array_equal(q.amplitudes,np.concatenate([e1.profile.amplitudes,e2.profile.amplitudes],axis=1))

@pytest.mark.parametrize("ext",[".txt",".sgy"])
def test_merged_annotations(tmp_path,pair,ext):
    from echodzpro.annotations import Mark
    from echodzpro.ui.viewer import geometry
    from echodzpro.readers.rsd_project import import_many
    from echodzpro.ui.session import Session
    a,b=pair
    def marker(entry,j):
        x=geometry(entry.profile).x
        return Mark("poi","#ee2222",((x.origin+x.step*j,.25),),entry.id)
    annotations={a.id:(marker(a,0),marker(a,3)),b.id:(marker(b,0),marker(b,3))}
    path=tmp_path/("marks"+ext)
    write_merge(make_plan([b,a]),path,start=2,stop=6,annotations=annotations)
    q=import_many([path],mixed=True).project
    e=q.entries[0]
    marks=q.marks(e.id)
    assert [m.label for m in marks]==[a.id,b.id]
    axis=geometry(e.profile).x
    np.testing.assert_allclose([(m.points[0][0]-axis.origin)/axis.step for m in marks],[1,2])
    session=Session()
    session.attach(import_bubbles_txt(a.path).project)
    session.append(q)
    assert session.project.marks(e.id)==marks
    project=tmp_path/"annotated.echo"
    save_project(q,project)
    assert reopen_rsd(project,mixed=True).project.marks(e.id)==marks
