import numpy as np
import pytest
from test_rsd_index import record,write,head,v
from test_rsd_decode import header,metadata
from echodzpro.readers.traditional import import_traditional
from echodzpro.readers import CancellationToken,Cancelled,BudgetExceeded,UnsupportedFormat
from echodzpro.readers.rsd import RSDStructureError
from echodzpro.ui.viewer import geometry,render_frame,native_value
from echodzpro.ui.palettes import palette,adjusted_levels
from echodzpro.picking import Pick
from echodzpro.projects.storage import fingerprint

def test_native_variable_ranges(tmp_path):
    p=write(tmp_path,header()+record(20,1,ns=4,extra=metadata())+
        record(20,1,ns=3,extra=[(3,v(4000)),(4,v(16000))])+record(20,1,ns=2)+record(21,1,ns=2,extra=metadata())+record(9,4))
    result=import_traditional(p)
    a,b=result.project.entries
    assert len(result.unavailable)==1
    assert result.frequencies[0][1]==(200000,)
    assert result.frequencies[1][1]==(45000,55000)
    q=a.profile
    assert q.shape==(4,3)
    np.testing.assert_equal(q.amplitudes[:,0],[256,770,1284,1798])
    np.testing.assert_equal(q.amplitudes[:,1],[256,770,1284,0])
    np.testing.assert_equal(q.valid_mask[:,1],[True,True,True,False])
    np.testing.assert_equal(q.ping_depth.start,[.5,2,np.nan])
    np.testing.assert_equal(q.ping_depth.end,[5,8,np.nan])
    assert q.ping_depth.bottom[0]==2
    assert q.coordinates.crs is None
    before=fingerprint(q)
    g=geometry(q); assert g.y.label=="Acoustic range (m)" and not g.side
    f=render_frame(q,g)
    assert np.isnan(f.data[:,2]).all()
    assert f.data[0,0]==256 and np.isnan(f.data[0,1])
    assert f.data[-1,1]==1284 and np.isnan(f.data[-1,0])
    assert native_value(q,g,0,.5)==(0,0,256,2.)
    assert native_value(q,g,1,.5) is None
    assert native_value(q,g,2,3) is None
    assert fingerprint(q)==before and not q.amplitudes.flags.writeable
    h=a.catalog.add()
    h=h.edit(2,[(q.key_at(1),Pick(4))])
    assert h.project(2,q.take_traces([1,0]))[0][0]==4
    with pytest.raises(ValueError):h.edit(2,[(q.key_at(1),Pick(1))])
    with pytest.raises(ValueError):h.edit(2,[(q.key_at(2),Pick(1))])

def test_no_ranges(tmp_path):
    q=import_traditional(write(tmp_path,head()+record())).project.entries[0].profile
    g=geometry(q)
    assert g.y.label=="Sample index" and np.isfinite(render_frame(q,g).data).all()
    assert native_value(q,g,0,0)==(0,0,256,None)

@pytest.mark.parametrize("beam,width",[(2,2),(4,2),(1,3)])
def test_unsupported(tmp_path,beam,width):
    with pytest.raises(UnsupportedFormat):import_traditional(write(tmp_path,head()+record(beam=beam,width=width)))

def test_cancel_budget_corrupt(tmp_path):
    p=write(tmp_path,head()+record())
    with pytest.raises(BudgetExceeded):import_traditional(p,max_profile_bytes=1)
    token=CancellationToken()
    def progress(stage,d,t):
        if stage.startswith("Decoding"):token.cancel()
    with pytest.raises(Cancelled):import_traditional(p,token=token,progress=progress)
    p.write_bytes(p.read_bytes()[:-1])
    with pytest.raises(RSDStructureError):import_traditional(p)

def test_palettes():
    for n in ("Grayscale","Inverse grayscale","Amber","Blue"):
        a=palette(n); assert a.shape==(256,3) and a.dtype==np.uint8
    assert adjusted_levels((0,100),0,1)==(0,100)
    assert adjusted_levels((0,100),.25,2)==(0,50)
    with pytest.raises(ValueError):adjusted_levels((0,100),0,0)

def test_project_roundtrip(tmp_path):
    from echodzpro.projects import save_project,load_project
    p=write(tmp_path,head()+record(extra=metadata()))
    project=import_traditional(p).project
    saved=save_project(project,tmp_path/"test.echo")
    restored=load_project(saved,lambda path,sid,mode:import_traditional(path).project.entries[0].profile)
    assert fingerprint(restored.entries[0].profile)==fingerprint(project.entries[0].profile)


def test_real_traditional():
    import os
    from pathlib import Path
    from echodzpro.readers import ByteSource
    from echodzpro.readers.rsd import index_rsd
    name=os.environ.get("ECHODZPRO_TEST_RSD")
    if not name:pytest.skip("ECHODZPRO_TEST_RSD not supplied")
    p=Path(name);s=ByteSource(p);digest=s.sha256()
    if digest in {"af98ae0901098234b0fed906b5f3658444b1a98de6c48b9eb1e920b55dbebf29","c902991d3b78b4fea89a310a6a53a7fee52013f81476fe89eeb0b013eabdd372","3d68a2dfd3dd9768def7cf7c2a425a9ecf664d0ee6819f8ba04a5c11dce0c85b"}:
        with pytest.raises(RSDStructureError):import_traditional(p)
        return
    result=import_traditional(p)
    ix=index_rsd(s)
    by_offset={int(r["offset"]):r for r in ix.records}
    with p.open("rb") as fh:
        for e in result.project.entries:
            q=e.profile;g=geometry(q)
            assert np.isfinite(render_frame(q,g).data).any()
            for j in sorted({0,q.shape[1]//2,q.shape[1]-1}):
                r=by_offset[int(q.record_ids[j])]
                fh.seek(int(r["payload_offset"]))
                assert q.amplitudes[:int(r["samples"]),j].astype("<u2").tobytes()==fh.read(int(r["payload_bytes"]))
    assert s.sha256()==digest
