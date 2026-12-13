import json
import hashlib
import numpy as np
import pytest
from echodzpro.domain import Profile,SourceIdentity,Axis,NativeCoordinates
from echodzpro.projects import Project,Entry,save_project,load_project
from echodzpro.projects.cut import apply_cut,install
from echodzpro.picking import Pick
from echodzpro.annotations import Mark
from echodzpro.ui.session_history import SessionHistory
from echodzpro.processing import Operation

def make(tmp_path):
    f=tmp_path/"raw.txt";f.write_bytes(b"fixture")
    p=Profile(source=SourceIdentity(hashlib.sha256(f.read_bytes()).hexdigest(),"bubbles:txt"),modality="Seismics",
              amplitudes=np.arange(48,dtype=np.float32).reshape(8,6),record_ids=[10,20,35,50,90,99],amplitude_unit="count",
              sample_axes=[Axis("two_way_time",np.arange(8)*.125,"ms")],
              trace_axes=[Axis("acquisition_time",np.array([1.,1.,2.,3.,3.,4.]),"s")],
              coordinates=NativeCoordinates(np.arange(6.)-73,np.arange(6.)-50,x_unit="deg",y_unit="deg",crs="EPSG:4326"))
    project=Project([Entry.create("a",f,p)])
    project.history().apply("pick",lambda c:c.edit(1,[(p.key_at(j),Pick(.25)) for j in range(6)]))
    project.processing_history().apply(lambda s:s.add(Operation.GAIN,2.))
    project.set_marks("a",False,(Mark("poi","#ff0000",((2.,.25),),"POI"),Mark("brush","#ff0000",((0.,.25),(5.,.25)))))
    return project,p

def test_cut_raw_and_history(tmp_path):
    project,p=make(tmp_path)
    before,after=apply_cut(project,"a",1,5)
    q=project.entries[0].profile
    np.testing.assert_array_equal(q.amplitudes,p.amplitudes[:,1:5])
    np.testing.assert_array_equal(q.coordinates.x,p.coordinates.x[1:5])
    assert q.key_at(0)==p.key_at(1)
    assert len(project.entries[0].catalog.get(1).picks)==4
    assert project.entries[0].processing==before.processing.current
    assert project.marks("a")[0].points[0][0]==1.
    journal=SessionHistory();journal.record("cut",lambda:install(project,before,after),lambda:install(project,after,before))
    assert journal.undo() and project.entries[0].profile is p
    assert len(project.entries[0].catalog.get(1).picks)==6
    assert journal.redo() and project.entries[0].profile is q

def test_filtered_roundtrip_and_repeated_cut(tmp_path):
    project,p=make(tmp_path)
    apply_cut(project,"a",1,5,filtered=True)
    assert not project.entries[0].processing.layers
    np.testing.assert_array_equal(project.entries[0].profile.amplitudes,p.amplitudes[:,1:5]*2)
    apply_cut(project,"a",1,3)
    q=project.entries[0].profile
    path=tmp_path/"project.echo";save_project(project,path)
    assert json.loads(path.read_text())["schema"]==5
    reopened=load_project(path,lambda *args:p)
    np.testing.assert_array_equal(reopened.entries[0].profile.amplitudes,q.amplitudes)
    assert reopened.entries[0].profile.key_at(0)==p.key_at(2)
    assert reopened.marks("a")==project.marks("a")
    assert len(reopened.entries[0].catalog.get(1).picks)==2
    # Further cut after load still references original data.
    apply_cut(reopened,"a",0,1)
    save_project(reopened,path)
    assert load_project(path,lambda *args:p).entries[0].profile.shape==(8,1)

def test_bad_cut_atomic(tmp_path):
    project,p=make(tmp_path)
    for first,last in [(0,6),(2,2),(-1,2),(2,7)]:
        with pytest.raises(ValueError):apply_cut(project,"a",first,last)
    with pytest.raises(ValueError,match="budget"):apply_cut(project,"a",1,5,budget=1)
    assert project.entries[0].profile is p and not project._cuts

def test_manifest_tamper(tmp_path):
    project,p=make(tmp_path);apply_cut(project,"a",1,5)
    path=tmp_path/"project.echo";save_project(project,path)
    obj=json.loads(path.read_text());obj["profiles"][0]["cut"]["stages"][0]["records"]=[20,50]
    path.write_text(json.dumps(obj))
    with pytest.raises(ValueError,match="contiguous"):load_project(path,lambda *args:p)


@pytest.mark.parametrize("disk", [False, True])
def test_real_txt_cut_reopen(tmp_path,disk):
    import os
    from echodzpro.readers.rsd_project import import_recording,reopen_rsd
    path=os.environ.get("ECHODZPRO_TEST_TXT")
    if not path:pytest.skip("Real Bubbles TXT fixture not supplied")
    project=import_recording(path).project
    e=project.entries[0]
    n=e.profile.shape[1]
    start,stop=n//3,n//3+min(40,n//3)
    original=e.profile.amplitudes[:,start:stop].copy()
    directory=tmp_path if disk else None
    apply_cut(project,e.id,start,stop,cache_directory=directory)
    dest=tmp_path/"cut.echo";save_project(project,dest)
    reloaded=reopen_rsd(dest,mixed=True,cache_directory=directory).project.entries[0]
    np.testing.assert_array_equal(reloaded.profile.amplitudes,original)
    assert reloaded.profile.key_at(0)==e.profile.key_at(start)
    np.testing.assert_array_equal(reloaded.profile.coordinates.x,e.profile.coordinates.x[start:stop])
