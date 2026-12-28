from PySide6.QtCore import QSettings
from echodzpro.domain import NativeCoordinates,SourceIdentity
from echodzpro.projects import Entry,Project
from echodzpro.processing import Operation
from echodzpro.ui import qt_processing
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer
from test_segy_delay_model import profile


def test_distance_gain_freezes_reference_without_code_input(qtbot,tmp_path,monkeypatch):
    coords=NativeCoordinates([-.01,-.0099,-.0098],[0,0,0],x_unit='deg',y_unit='deg')
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,coordinates=coords)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w.attach_project(Project([Entry.create('a',tmp_path/'a.seg',p)]))
    seen={}
    def parameters(parent,title,fields,note,validate=None,on_apply=None,**kwargs):
        seen.update(fields=fields,note=note)
        validate((-3.,));on_apply((-3.,))
    monkeypatch.setattr(qt_processing,'parameters',parameters)
    w.processing_panel.add(Operation.HORIZONTAL)
    layer=w.session.active.processing.layers[-1]
    assert layer.operation is Operation.REFERENCED_DISTANCE and layer.value==(-3.,4326.)
    assert len(seen['fields'])==1 and 'EPSG' not in str(seen['fields'])
    assert 'WGS 84' in seen['note']


def test_batch_distance_gain_freezes_each_profile_reference(qtbot,tmp_path,monkeypatch):
    a=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,
              coordinates=NativeCoordinates([-.01,-.0099,-.0098],[0,0,0],x_unit='deg',y_unit='deg',crs='EPSG:4326'))
    b=profile(source=SourceIdentity('b'*64,'segy:section'),segy_delays_ms=[-7,-5,-3],segy_native_samples=5,
              coordinates=NativeCoordinates([-.02,-.0199,-.0198],[0,0,0],x_unit='deg',y_unit='deg',crs='EPSG:4269'))
    project=Project([Entry.create('a',tmp_path/'a.seg',a),Entry.create('b',tmp_path/'b.seg',b)])
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w.attach_project(project)
    w.processing_panel._publish_group(project,'a',Operation.REFERENCED_DISTANCE,(-3.,4326.),('a','b'),{})
    assert project.processing_history('a').current.layers[-1].value==(-3.,4326.)
    assert project.processing_history('b').current.layers[-1].value==(-3.,4269.)
