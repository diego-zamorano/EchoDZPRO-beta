import pytest
from echodzpro.ui.demo import demo_project
from echodzpro.ui.viewer import geometry, navigate
from echodzpro.ui.navigation import slider_state, slider_range, SLIDER_MAX

@pytest.mark.parametrize("index",range(5))
def test_along_track_slider(index):
    p=demo_project()[0].entries[index].profile
    g=geometry(p)
    assert slider_state(g,g.bounds)==(0,False)
    i=int(g.side)
    zoom=(1,4) if i else (4,1)
    r=navigate(g,g.bounds,zoom=zoom)
    assert slider_state(g,r)==(500,True)
    for position in [0,100,500,900,SLIDER_MAX]:
        q=slider_range(g,r,position)
        assert q[1-i]==r[1-i]
        assert q[i][1]-q[i][0]==pytest.approx(r[i][1]-r[i][0])
        assert slider_state(g,q)==(position,True)
    assert slider_range(g,r,0)[i][0]==pytest.approx(g.bounds[i][0])
    assert slider_range(g,r,SLIDER_MAX)[i][1]==pytest.approx(g.bounds[i][1])

@pytest.mark.parametrize("position",[-1,1001,True,0.5])
def test_invalid_position(position):
    g=geometry(demo_project()[0].entries[0].profile)
    with pytest.raises(ValueError):
        slider_range(g,g.bounds,position)

def test_ui_designer_contract():
    from pathlib import Path
    from xml.etree import ElementTree as ET
    root=ET.parse(Path(__file__).resolve().parents[1]/"echodzpro/ui/main.ui")
    widgets={n.attrib["name"]:n.attrib["class"] for n in root.iter("widget")}
    assert widgets["channelSelector"]==widgets["horizonSelector"]=="QComboBox"
    assert widgets["traceSlider"]=="QSlider"
    assert widgets["mapNotice"]=="QLabel"
    assert widgets["processingList"]=="QListWidget"
    assert all(widgets[n]=="QWidget" for n in ("plotHost","sideTools","mainTools","bottomNav"))
    assert not any("3d" in n.lower() for n in widgets)
