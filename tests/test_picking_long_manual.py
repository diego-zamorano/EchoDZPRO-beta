import numpy as np
import pytest
from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.picking.unified import manual_segment
from echodzpro.projects import Project, Entry
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer


def long_profile(mode,n):
    sonar=mode=='Traditional'
    return Profile(source=SourceIdentity(('b' if sonar else 'a')*64,'rsd:20:1' if sonar else 'bubbles:txt'),
                   modality=mode,amplitudes=np.ones((4,n),dtype=np.float32),
                   valid_mask=np.ones((4,n),dtype=bool),record_ids=np.arange(1,n+1),amplitude_unit='counts',
                   sample_axes=[Axis('depth' if sonar else 'two_way_time',np.arange(4.),'m' if sonar else 'ms')])


@pytest.mark.parametrize('mode,n',[('Seismics',5001),('Traditional',2501)])
def test_manual_interpolation_spans_entire_long_profile(mode,n):
    p=long_profile(mode,n)
    picks=manual_segment(p,[(0,1),(n-1,2)])
    assert len(picks)==n and all(pick is not None for _,pick in picks)
    assert picks[0][1].value==1 and picks[-1][1].value==2
    with pytest.raises(ValueError,match='large'):
        manual_segment(p,[(0,1),(n-1,2)],max_traces=10)


def test_long_manual_preview_and_commit_remain_available(tmp_path,qtbot,monkeypatch):
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    p=long_profile('Seismics',5001)
    window=MainWindow();qtbot.addWidget(window)
    window.attach_project(Project([Entry.create('one',tmp_path/'profile.txt',p)]))
    tool=window.plot.picking_tool;tool.start('manual')
    tool.select(0,1);tool.select(5000,2)
    assert len(tool.anchors)==2 and len(tool.pending)==5001 and tool.preview.isVisible()
    tool.accept()
    assert len(window.session.selected_horizon.picks)==5001
    window._dirty=False


def test_long_seismic_smart_uses_bounded_overlapping_blocks(monkeypatch):
    import echodzpro.picking.unified as picking
    p=long_profile('Seismics',21001)
    anchors=[(index,1) for index in range(0,21001,3000)]
    blocks=[]
    def fake_block(profile,group,config,stack,check=None):
        blocks.append(group)
        return tuple((profile.key_at(i),picking.Pick.for_profile(profile,1.))
                     for i in range(group[0][0],group[-1][0]+1))
    monkeypatch.setattr(picking,'_reflector_block',fake_block)
    result=picking.reflector_segment(p,anchors,picking.SeismicDetection())
    assert len(result)==21001 and len(blocks)>1
    assert all(group[-1][0]-group[0][0]+1<=4000 for group in blocks)
