"""Real headless command and channel integration tests (no Qt required)."""
import pytest
from echodzpro.ui.session import Session, ChannelInfo
from echodzpro.ui.demo import demo_project
from echodzpro.projects import Project
from echodzpro.domain import Modality, SourceIdentity

@pytest.fixture
def demo():
    p,m=demo_project()
    s=Session()
    s.attach(p,metadata=m,demo=True)
    return s

def test_empty():
    s=Session()
    assert not s.entries and not s.capabilities.picking and not s.capabilities.reset_view
    with pytest.raises(ValueError): s.execute("add")

@pytest.mark.parametrize("ids",[(0,),(2,),(3,),(0,1),(0,2),(1,3),(4,),(0,1,2,3),(0,1,4)])
def test_dynamic_channels(ids):
    p,m=demo_project()
    s=Session()
    s.attach(Project([p.entries[i] for i in ids]),metadata=[m[i] for i in ids])
    assert [e.id for e in s.entries]==[str(i) for i in ids]
    for i in ids:
        s.select(str(i))
        assert s.capabilities.picking==(i!=3)
        assert s.active.profile.source==m[i].source
    if ids==(0,1):
        assert "50 kHz" in s.label(s.entries[0])
        assert "200 kHz" in s.label(s.entries[1])

def test_unknown_frequency():
    p,m=demo_project()
    s=Session()
    s.attach(Project([p.entries[0]]))
    assert "kHz" not in s.label(s.active)

def test_same_frequency_keeps_identity():
    p,m=demo_project()
    s=Session()
    s.attach(Project(p.entries[:2]),metadata=[m[0],ChannelInfo(m[1].source,50)])
    assert s.label(s.entries[0])!=s.label(s.entries[1])
    assert all("50 kHz" in s.label(e) for e in s.entries)

@pytest.mark.parametrize("freq",[0,-1,float("nan"),float("inf"),True,"200"])
def test_bad_frequency(freq):
    with pytest.raises(ValueError): ChannelInfo(SourceIdentity("a"*64,"test"),freq)

def test_invalid_metadata_atomic(demo):
    before=demo.project
    with pytest.raises(ValueError):
        demo.attach(before,metadata=[ChannelInfo(SourceIdentity("b"*64,"other"),100)])
    assert demo.project is before

def test_side_metadata_rejects_traditional(demo):
    with pytest.raises(ValueError):
        demo.attach(demo.project,metadata=[ChannelInfo(demo.active.profile.source,50,"Port")])

def test_duplicate_stream_rejected(demo):
    from dataclasses import replace
    e=demo.active
    with pytest.raises(ValueError):
        demo.attach(Project([e,replace(e,id="duplicate")]))

def test_commands_per_stream(demo):
    assert not demo.capabilities.delete
    demo.execute("add")
    assert demo.selected_horizon.id==2 and demo.capabilities.delete and demo.capabilities.undo
    demo.execute("properties",name="Reflector",locked=True,visible=False)
    assert not demo.capabilities.delete
    demo.select("1")
    assert demo.selected_horizon.id==1 and not demo.capabilities.undo
    demo.execute("add")
    demo.select("0")
    assert demo.selected_horizon.name=="Reflector"
    demo.execute("undo")
    assert demo.selected_horizon.name=="Horizon 2" and demo.capabilities.redo
    demo.execute("redo")
    assert demo.selected_horizon.locked
    demo.select("1")
    assert demo.selected_horizon.name=="Horizon 2"

def test_navigation_not_history(demo):
    demo.execute("add")
    h=demo.project.history()
    before=h.current
    demo.select_horizon(1)
    assert h.current is before
    assert not demo.capabilities.delete
    demo.execute("undo")
    assert demo.selected_horizon.id==1
    demo.execute("redo")
    assert len(demo.active.catalog.horizons)==2

def test_sidevu_blocks_commands(demo):
    demo.select("3")
    assert not demo.capabilities.picking
    for cmd in ("add","delete","properties","undo","redo"):
        with pytest.raises(ValueError): demo.execute(cmd)

def test_delete_and_undo(demo):
    demo.execute("add")
    demo.execute("delete")
    assert len(demo.active.catalog.horizons)==1
    demo.execute("undo")
    assert len(demo.active.catalog.horizons)==2

def test_invalid_command_unchanged(demo):
    before=demo.active.catalog
    with pytest.raises(ValueError): demo.execute("properties",color="invalid")
    assert demo.active.catalog is before and not demo.capabilities.undo

def test_inspection_not_import(tmp_path,demo):
    p=tmp_path/"candidate.txt"
    p.write_bytes(b"SAMPLERATE 8000\nTRAZA 0x00000000\n")
    before=demo.project
    r=demo.inspect([p,tmp_path/"missing.rsd"])
    assert r[0].candidate and r[1].error
    assert demo.project is before and len(demo.entries)==5
    s=Session()
    s.inspect([p])
    assert not s.entries and not s.capabilities.picking

def test_clear(demo):
    demo.execute("add")
    demo.clear()
    assert demo.project is None and not demo.capabilities.undo and not demo.demo

def test_demo_immutable(demo):
    for e in demo.entries:
        assert not e.profile.amplitudes.flags.writeable

def test_qt_main_ui_xml():
    from pathlib import Path
    from xml.etree import ElementTree as ET
    p=Path(__file__).resolve().parents[1]/"echodzpro/ui/main.ui"
    r=ET.parse(p).getroot()
    assert r.tag=="ui"
    assert {w.attrib["name"] for w in r.iter("widget")} >= {"notice","plotHost"}
