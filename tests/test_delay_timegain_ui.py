import numpy as np
import pytest
from PySide6.QtCore import QSettings
from echodzpro.processing import Operation
from echodzpro.ui import qt_processing
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer
from echodzpro.ui.viewer import sample_grid
from test_segy_delay_preflight import fixture


@pytest.mark.parametrize('requested,expected,values',[
    (Operation.EXP,Operation.TIMED_ENERGY,(10.,40.)),
    (Operation.POWER,Operation.TIMED_FUNCTION,(1.,1.,40.)),
])
def test_axis_gain_ui_and_render(qtbot,tmp_path,monkeypatch,requested,expected,values):
    path=fixture(tmp_path/'source.seg')
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w._import_transaction(str(path),'import')
    seen={}
    def parameters(parent,title,fields,note,validate=None,on_apply=None,**kwargs):
        seen.update(title=title,note=note)
        validate(values);on_apply(values)
    monkeypatch.setattr(qt_processing,'parameters',parameters)
    w.processing_panel.add(requested)
    layer=w.session.active.processing.layers[-1]
    assert layer.operation is expected
    assert seen['title']==str(requested) and 'before zero' in seen['note']
    p=w.session.active.profile
    out=sample_grid(p,w.plot.display_geometry,np.arange(p.shape[0]),np.arange(p.shape[1]),w.session.active.processing)
    assert np.array_equal(np.isfinite(out),p.valid_mask)
