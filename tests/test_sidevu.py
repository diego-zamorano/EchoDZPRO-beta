import numpy as np
import pytest
from test_rsd_index import write,record,head,v
from test_rsd_decode import metadata
from echodzpro.readers.traditional import import_rsd
from echodzpro.readers import UnsupportedFormat
from echodzpro.ui.viewer import geometry,render_frame,native_value
from echodzpro.ui.sidevu import exact_pairs,paired_preview,display_counts,RAW3
from echodzpro.ui.session import Session
from echodzpro.projects import save_project,load_project
from echodzpro.projects.storage import fingerprint

@pytest.mark.parametrize("beam",[2,3])
@pytest.mark.parametrize("width",[2,3])
def test_independent_side(tmp_path,beam,width):
    p=write(tmp_path,head()+record(11,beam,ns=4,width=width,extra=metadata()))
    raw=p.read_bytes()
    result=import_rsd(p); e=result.project.entries[0]; q=e.profile
    assert not result.unavailable and e.catalog is None
    assert str(q.modality)=="SideVu"
    session=Session();session.attach(result.project)
    assert ("Port" if beam==2 else "Starboard") in session.compact_label(e)
    assert not session.capabilities.picking
    with pytest.raises(ValueError):session.execute("add")
    g=geometry(q);assert g.side and g.port==(beam==2)
    assert g.x.label=="Slant range (m)"
    expected=np.frombuffer(bytes(range(8)),dtype="<u2")
    np.testing.assert_equal(render_frame(q,g).data[0],expected[::-1] if beam==2 else expected)
    assert native_value(q,g,-.5 if beam==2 else .5,0)[1]==0
    if width==3:
        assert q.amplitude_unit==RAW3
        assert b"".join(int(x).to_bytes(3,"little") for x in q.amplitudes[:,0])==bytes(range(12))
        np.testing.assert_equal(display_counts(q,np.arange(4),0),expected)
    assert not q.amplitudes.flags.writeable and p.read_bytes()==raw

def test_pairs_and_gaps(tmp_path):
    records=[]
    for ch,beam,times in [(11,2,[1,2,2,3,5]),(13,3,[1,2,3,4])]:
        records.extend(record(ch,beam,ns=4,width=3,tick=t,extra=metadata()) for t in times)
    a,b=[e.profile for e in import_rsd(write(tmp_path,head()+b"".join(records))).project.entries]
    np.testing.assert_equal(exact_pairs(a,b),[[0,0],[3,2]])
    count,frames=paired_preview(a,b,max_samples=4,max_pairs=2)
    assert count==2
    for data,bounds,bottom in frames:assert data.shape==(2,4)
    np.testing.assert_equal(frames[0][2],[-2,-2])
    np.testing.assert_equal(frames[1][2],[2,2])
    np.testing.assert_equal(frames[0][0][:,::-1],frames[1][0])
    with pytest.raises(ValueError):exact_pairs(b,a)

def test_no_pair_and_no_ranges(tmp_path):
    a,b=[e.profile for e in import_rsd(write(tmp_path,head()+record(11,2,tick=1)+record(13,3,tick=2))).project.entries]
    assert geometry(a).x.label=="Sample index"
    assert len(exact_pairs(a,b))==0
    with pytest.raises(ValueError):paired_preview(a,b)

def test_variable_range_padding_roundtrip(tmp_path):
    p=write(tmp_path,head()+record(11,2,ns=4,width=3,extra=metadata())+
            record(11,2,ns=3,width=3,extra=[(3,v(4000)),(4,v(16000))])+record(11,2,ns=2,width=3))
    project=import_rsd(p).project
    q=project.entries[0].profile;g=geometry(q);data=render_frame(q,g).data
    assert np.isnan(data[2]).all() and np.isnan(data[0,0]) and np.isnan(data[1,-1])
    assert not q.valid_mask[-1,1]
    restored=load_project(save_project(project,tmp_path/"side.echo"),lambda path,sid,mode:import_rsd(path).project.entries[0].profile)
    assert fingerprint(restored.entries[0].profile)==fingerprint(q)

def test_mixed_width_rejected(tmp_path):
    p=write(tmp_path,head()+record(11,2,width=2)+record(11,2,width=3))
    with pytest.raises(UnsupportedFormat):import_rsd(p)


def test_budget_reordering_preserves_selector_order(tmp_path):
    # Large downward channel last by ID would exceed 16*cells+retained.
    # Decoding it first makes the same budget sufficient.
    path=write(tmp_path,head()+record(11,2,ns=16,width=3)+record(20,1,ns=64))
    result=import_rsd(path,max_profile_bytes=1550)
    assert [e.profile.source.stream for e in result.project.entries]==["rsd:11:2","rsd:20:1"]

def test_channel_comparison(tmp_path, qtbot):
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_compare import reading, index_clock
    records = [record(ch, beam, ns=4, width=3, tick=t, extra=metadata())
               for ch, beam, ticks in [(11,2,[1,2,2,5]), (13,3,[1,3,6])] for t in ticks]
    project = import_rsd(write(tmp_path,head()+b"".join(records))).project
    a,b = [e.profile for e in project.entries]
    assert reading(a,index_clock(a),2.,1.) == "Ambiguous clock"
    assert reading(b,index_clock(b),2.,1.) == "Ambiguous clock"
    assert reading(b,index_clock(b),5.,1.).startswith("Nearest +1 ms")
    assert "Outside range" in reading(b,index_clock(b),3.,100.)
    assert "Outside clock" in reading(b,index_clock(b),9.,1.)
    window = MainWindow()
    qtbot.addWidget(window)
    window.session.attach(project)
    window.actions["compare_rsd"].trigger()
    window.plot.set_profile(a)
    from PySide6.QtCore import QPointF
    window.show()
    qtbot.waitExposed(window)
    point = window.plot.getViewBox().mapViewToScene(QPointF(-float(a.ping_depth.start[0])-.01,0))
    window.plot._cursor(point)
    assert window.comparison.text().count("Exact | Ping 1") == 2
    assert "256 provisional legacy word" in window.comparison.text()
    window.plot.set_profile(b)
    assert window.comparison.channels is None
    window.comparison.close()
