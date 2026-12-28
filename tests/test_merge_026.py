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


def test_user_ordered_intervals_and_silent_gap(tmp_path, pair):
    import hashlib
    from echodzpro.projects.merge import make_ordered_plan

    a, b = pair
    original = [hashlib.sha256(entry.path.read_bytes()).digest() for entry in (a, b)]
    plan = make_ordered_plan((b, a), ((0, 2), (2, 4)))
    assert plan.entries == (b, a)
    assert plan.gap_counts[0] > 0
    assert plan.count == 4 + sum(plan.gap_counts)
    destination = tmp_path / "cut-merge.sgy"
    write_merge(plan, destination)
    entry = import_recording(destination).project.entries[0]
    profile = entry.profile
    np.testing.assert_array_equal(profile.amplitudes[:, :2], b.profile.amplitudes[:, :2])
    np.testing.assert_array_equal(profile.amplitudes[:, -2:], a.profile.amplitudes[:, -2:])
    assert not profile.valid_mask[:, 2:-2].any()
    assert np.isnan(profile.coordinates.x[2:-2]).all()
    np.testing.assert_array_equal(profile.coordinates.x[:2],plan.coords[0][:,0])
    np.testing.assert_array_equal(profile.coordinates.y[:2],plan.coords[0][:,1])
    np.testing.assert_array_equal(profile.coordinates.x[-2:],plan.coords[1][:,0])
    np.testing.assert_array_equal(profile.coordinates.y[-2:],plan.coords[1][:,1])
    assert set(entry.catalog.horizons[0].picks) == {profile.key_at(i) for i in (0, 1, plan.count-2, plan.count-1)}
    provenance = read_archive(destination, profile.source.sha256)
    assert provenance["sources"][0]["records"] == [1, 2]
    assert provenance["sources"][1]["first_output_record"] == plan.count - 1
    assert provenance["gaps"][0]["first_output_record"] == 3
    with destination.open("rb") as stream:
        header = stream.read(3200)
    assert b"PRODUCT merged" in header and b"MERGE HASH " in header
    assert all(entry.profile.source.sha256.encode() not in header for entry in (a, b))
    assert original == [hashlib.sha256(e.path.read_bytes()).digest() for e in (a, b)]


def test_ordered_gap_free_bubbles_export(tmp_path, pair):
    from echodzpro.projects.merge import make_ordered_plan, write_ordered_merge

    destination = tmp_path / "cut-merge.txt"
    plan = make_ordered_plan(pair, ((1, 4), (0, 2)), gap_spacing=20)
    assert plan.gap_counts == (0,)
    write_ordered_merge(plan, destination)
    entry = import_recording(destination).project.entries[0]
    expected = np.hstack((pair[0].profile.amplitudes[:, 1:4], pair[1].profile.amplitudes[:, :2]))
    np.testing.assert_array_equal(entry.profile.amplitudes, expected)
    np.testing.assert_array_equal(entry.profile.coordinates.x,np.r_[pair[0].profile.coordinates.x[1:4],pair[1].profile.coordinates.x[:2]])
    np.testing.assert_array_equal(entry.profile.coordinates.y,np.r_[pair[0].profile.coordinates.y[1:4],pair[1].profile.coordinates.y[:2]])
    assert len(entry.catalog.get(1).picks) == 5


@pytest.mark.parametrize('ext',['txt','sgy'])
def test_ordered_merge_uses_disk_for_large_grid_with_bounded_heap(tmp_path,ext):
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge
    ns=30000
    entries=[]
    for part in range(2):
        path=tmp_path/f'part{part}.txt'
        with path.open('w',encoding='ascii') as output:
            output.write('SAMPLERATE 8000\n')
            for j in range(40):
                output.write(f'TRAZA S5030.{part*40+j:06d} W07310.000000 UTC12{part:02d}{j:02d} 0x' + '00010000'*ns+'\n')
        entries.append(import_bubbles_txt(path).project.entries[0])
    plan=make_ordered_plan(entries,((0,40),(0,40)),gap_spacing=100000)
    budget=40*1024**2
    assert plan.count*(ns*24+2048)>budget
    destination=tmp_path/f'bounded.{ext}'
    write_ordered_merge(plan,destination,budget=budget)
    result=import_recording(destination,cache_directory=tmp_path).project.entries[0].profile
    assert result.shape==(ns,80) and np.all(result.amplitudes[:,::20]==1)
    assert not list(tmp_path.glob('.echo-merge-cache-*'))


def test_ordered_merge_checks_temporary_disk_before_allocating(tmp_path,pair,monkeypatch):
    import shutil
    from collections import namedtuple
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge
    usage=namedtuple('usage','total used free')
    monkeypatch.setattr(shutil,'disk_usage',lambda path:usage(100,99,1))
    destination=tmp_path/'insufficient.txt'
    with pytest.raises(ValueError,match='free temporary disk space'):
        write_ordered_merge(make_ordered_plan(pair,((0,4),(0,4))),destination)
    assert not destination.exists() and not list(tmp_path.glob('.echo-merge-cache-*'))


def test_ordered_merge_cancellation_cleans_all_outputs_and_temporary_files(tmp_path,pair):
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge,archive_path
    import hashlib
    original=[hashlib.sha256(e.path.read_bytes()).digest() for e in pair]
    token=CancellationToken()
    destination=tmp_path/'cancelled.sgy'
    def progress(stage,done,total):token.cancel()
    with pytest.raises(Cancelled):
        write_ordered_merge(make_ordered_plan(pair,((0,4),(0,4))),destination,token=token,progress=progress)
    assert not destination.exists() and not archive_path(destination).exists()
    assert not list(tmp_path.glob('.echo-merge-*'))
    assert original==[hashlib.sha256(e.path.read_bytes()).digest() for e in pair]


def test_fractional_microsecond_merge_uses_rev2_and_preserves_nine_gaps(tmp_path):
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge
    from echodzpro.segy_export import rev1_sampling_compatible
    entries=[]
    for name,start,lat in [('a.txt',1,30),('b.txt',5,30.024)]:
        entry=file(tmp_path,name,start,lat)
        text=entry.path.read_text(encoding='ascii').replace('SAMPLERATE 8000','SAMPLERATE 16000')
        entry.path.write_text(text,encoding='ascii')
        entries.append(import_bubbles_txt(entry.path).project.entries[0])
    plan=make_ordered_plan(entries,((0,4),(0,4)),gap_spacing=100000)
    assert not rev1_sampling_compatible(entries[0].profile)
    sgy=tmp_path/'exact.sgy'
    plan_with_gaps=replace(plan,gap_counts=(9,))
    write_ordered_merge(plan_with_gaps,sgy)
    imported=import_recording(sgy).project.entries[0].profile
    assert imported.sample_axes[0].values[1]==pytest.approx(.0625)
    assert imported.shape==(8,17) and not imported.valid_mask[:,4:13].any()
    assert np.isnan(imported.coordinates.x[4:13]).all()
    np.testing.assert_array_equal(imported.amplitudes[:,:4],entries[0].profile.amplitudes)
    np.testing.assert_array_equal(imported.amplitudes[:,13:],entries[1].profile.amplitudes)
    with sgy.open('rb') as stream:
        binary=stream.read(3600)[3200:]
    import struct
    assert binary[300:302]==b'\x02\x01'
    assert struct.unpack_from('>d',binary,72)[0]==pytest.approx(62.5)
    output=tmp_path/'exact.txt'
    write_ordered_merge(plan,output)
    result=import_bubbles_txt(output).project.entries[0].profile
    assert result.sample_axes[0].values[1]==pytest.approx(.0625)
    np.testing.assert_array_equal(result.amplitudes,np.hstack([e.profile.amplitudes for e in entries]))


def test_fractional_microsecond_merge_ui_offers_rev2_with_warning(tmp_path,qtbot,monkeypatch):
    from echodzpro.projects.merge import make_ordered_plan
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_merge import MergeDialog
    from echodzpro.ui.qt_tiles import TileLayer
    from PySide6.QtWidgets import QFileDialog,QMessageBox
    entries=[]
    for name,start,lat in [('a.txt',1,30),('b.txt',5,30.024)]:
        entry=file(tmp_path,name,start,lat)
        entry.path.write_text(entry.path.read_text(encoding='ascii').replace('SAMPLERATE 8000','SAMPLERATE 16000'),encoding='ascii')
        entries.append(import_bubbles_txt(entry.path).project.entries[0])
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window);window.attach_project(Project(entries))
    dialog=MergeDialog(window);qtbot.addWidget(dialog)
    dialog.plan=replace(make_ordered_plan(entries,((0,4),(0,4))),gap_counts=(9,))
    warnings=[];selected=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:warnings.append(args[2]))
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:(selected.append(args[3]) or ('','')))
    dialog.save()
    assert warnings and 'Rev 2.1' in warnings[0] and 'external' in warnings[0]
    assert selected and 'SEG-Y' in selected[0] and 'TXT' not in selected[0]


def test_ordered_merge_56_files_preserves_samples_and_gps(tmp_path):
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge,read_archive
    entries=[]
    for n in range(56):
        path=tmp_path/f'part{n:02}.txt'
        lines=['SAMPLERATE 8000']
        for j in range(3):
            words=''.join(f'{(n+j+1)*65536:08x}' for _ in range(32))
            lines.append(f'TRAZA S5030.{n*3+j:06d} W07310.000000 UTC12{n//15:02d}{(n%15)*4+j:02d} 0x{words}')
        path.write_text('\n'.join(lines)+'\n',encoding='ascii')
        entries.append(import_bubbles_txt(path).project.entries[0])
    plan=make_ordered_plan(entries,[(0,3)]*56,gap_spacing=100000)
    out=tmp_path/'combined.sgy'
    write_ordered_merge(plan,out,budget=40*1024**2)
    result=import_recording(out,cache_directory=tmp_path).project.entries[0].profile
    np.testing.assert_array_equal(result.amplitudes,np.hstack([e.profile.amplitudes for e in entries]))
    np.testing.assert_array_equal(result.coordinates.x,np.concatenate([e.profile.coordinates.x for e in entries]))
    np.testing.assert_array_equal(result.coordinates.y,np.concatenate([e.profile.coordinates.y for e in entries]))
    archive=read_archive(out,result.source.sha256)
    assert [v['source_sha256'] for v in archive['sources']]==[e.profile.source.sha256 for e in entries]


def test_ordered_merge_requires_consistent_horizontal_and_vertical_reference(tmp_path, pair):
    from echodzpro.projects.merge import make_ordered_plan, write_ordered_merge
    from echodzpro.readers.seismic_extended import read_extended

    def referenced(entry, vertical):
        p = entry.profile
        c = p.coordinates
        c = NativeCoordinates(c.x, c.y, x_unit="deg", y_unit="deg", crs="EPSG:4326",
                              z=c.z, z_unit="m", vertical_reference=vertical)
        profile = Profile(source=p.source, modality=p.modality, amplitudes=p.amplitudes,
                          valid_mask=p.valid_mask, record_ids=p.record_ids, coordinates=c,
                          sample_axes=p.sample_axes, trace_axes=p.trace_axes,
                          amplitude_unit=p.amplitude_unit)
        return Entry.create(entry.id, entry.path, profile)

    a, b = pair
    a = referenced(a, "Campaign datum")
    with pytest.raises(ValueError, match="CRS of all"):
        make_ordered_plan((a, b), ((0, 4), (0, 4)))
    for other, expected in (("Campaign datum", "Campaign datum"), ("Different datum", None)):
        plan = make_ordered_plan((a, referenced(b, other)), ((0, 4), (0, 4)))
        output = tmp_path / f"{other}.sgy"
        write_ordered_merge(plan, output)
        coords = read_extended(output).coordinates
        assert coords.vertical_reference == expected
        assert np.isfinite(coords.z).all()
        np.testing.assert_array_equal(coords.z,np.r_[a.profile.coordinates.z,referenced(b,other).profile.coordinates.z])


def test_ordered_merge_preserves_elevation_with_unknown_vertical_datum(tmp_path,pair):
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge
    from echodzpro.readers.seismic_extended import read_extended
    plan=make_ordered_plan(pair,((0,4),(0,4)),gap_spacing=100000)
    assert plan.z_reference is None and 'unknown' in plan.note
    output=tmp_path/'unknown-datum.sgy'
    write_ordered_merge(plan,output)
    coords=read_extended(output).coordinates
    assert coords.z_unit=='m' and coords.vertical_reference is None
    np.testing.assert_array_equal(coords.z,np.r_[pair[0].profile.coordinates.z,pair[1].profile.coordinates.z])


def test_ordered_merge_converts_known_vertical_units_and_rejects_unknown(tmp_path,pair):
    from echodzpro.projects.merge import make_ordered_plan,write_ordered_merge
    from echodzpro.readers.seismic_extended import read_extended
    def change_unit(entry,unit):
        p=entry.profile;c=p.coordinates
        coords=NativeCoordinates(c.x,c.y,x_unit=c.x_unit,y_unit=c.y_unit,crs=c.crs,z=c.z,
                                 z_unit=unit,vertical_reference=None)
        q=Profile(source=p.source,modality=p.modality,amplitudes=p.amplitudes,valid_mask=p.valid_mask,
                  record_ids=p.record_ids,sample_axes=p.sample_axes,trace_axes=p.trace_axes,
                  coordinates=coords,amplitude_unit=p.amplitude_unit)
        return Entry.create(entry.id,entry.path,q)
    feet=change_unit(pair[0],'ft')
    plan=make_ordered_plan((feet,pair[1]),((0,4),(0,4)),gap_spacing=100000)
    output=tmp_path/'mixed-units.sgy';write_ordered_merge(plan,output)
    coords=read_extended(output).coordinates
    assert coords.z_unit=='m' and coords.vertical_reference is None
    np.testing.assert_allclose(coords.z,np.r_[feet.profile.coordinates.z*.3048,pair[1].profile.coordinates.z],rtol=0,atol=1e-12)
    with pytest.raises(ValueError,match='vertical unit'):
        make_ordered_plan((change_unit(pair[0],'unknown'),pair[1]),((0,4),(0,4)))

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
