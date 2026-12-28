from PySide6.QtCore import QSettings
from echodzpro.domain import NativeCoordinates
from echodzpro.projects import Entry,Project
from echodzpro import spatial
from echodzpro.ui import qt_processing
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer
from test_segy_delay_model import profile


def test_segmented_filter_uses_named_reference_and_saved_gap(qtbot,tmp_path,monkeypatch):
    coords=NativeCoordinates([-.01,-.0099,-.001],[0,0,0],x_unit='deg',y_unit='deg')
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,coordinates=coords)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w.attach_project(Project([Entry.create('source',tmp_path/'profile.seg',p)]))
    seen={}
    def parameters(parent,title,fields,note,validate=None,on_apply=None,**kwargs):
        seen.update(title=title,fields=fields,note=note)
        values=(3,100.)
        validate(values);on_apply(values)
    monkeypatch.setattr(qt_processing,'parameters',parameters)
    w.processing_panel.add(spatial.SEG_MEAN)
    assert [row[0] for row in seen['fields']]==['Window (traces)','Maximum GPS gap (m)']
    assert 'WGS 84' in seen['note'] and 'EPSG' not in str(seen['fields'])
    layer=w.session.active.processing.layers[-1]
    assert layer.operation==spatial.SEG_MEAN and layer.value==(3.,100.,4326.)
    assert any('Running mean X (GPS segments)' in a.text() for a in w.processing_panel.spatial_menu.actions())


def test_segmented_difference_shows_gap_without_numeric_crs(qtbot,tmp_path,monkeypatch):
    coords=NativeCoordinates([-.01,-.0099,-.001],[0,0,0],x_unit='deg',y_unit='deg')
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,coordinates=coords)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w.attach_project(Project([Entry.create('a',tmp_path/'a.seg',p)]))
    seen={}
    def parameters(parent,title,fields,note,validate,on_apply,**kwargs):
        seen['fields']=fields;seen['note']=note
        validate((100.,));on_apply((100.,))
    monkeypatch.setattr(qt_processing,'parameters',parameters)
    w.processing_panel.add(spatial.SEG_DIFF)
    assert [row[0] for row in seen['fields']]==['Maximum GPS gap (m)']
    assert 'WGS 84' in seen['note'] and 'EPSG' not in str(seen['fields'])
    layer=w.session.active.processing.layers[-1]
    assert layer.operation==spatial.SEG_DIFF and layer.value==(100.,4326.)
    assert any('Trace difference (GPS segments)' in a.text() for a in w.processing_panel.spatial_menu.actions())
    assert w.processing_panel.segmented_actions[spatial.SEG_DIFF].isVisible()
    assert not w.processing_panel.standard_segmentable_actions[spatial.DIFF].isVisible()


def test_standard_seismic_hides_segmented_variants(qtbot, tmp_path, monkeypatch):
    from test_bubbles_txt import make
    from echodzpro.readers.rsd_project import import_recording
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w.attach_project(import_recording(make(tmp_path)).project)
    assert w.processing_panel.standard_segmentable_actions[spatial.DIFF].isVisible()
    assert not w.processing_panel.segmented_actions[spatial.SEG_DIFF].isVisible()


def test_batch_segmented_filter_freezes_each_reference(qtbot,tmp_path,monkeypatch):
    from echodzpro.domain import SourceIdentity
    coords1=NativeCoordinates([-.01,-.0099,-.001],[0,0,0],x_unit='deg',y_unit='deg',crs='EPSG:4326')
    coords2=NativeCoordinates([-.02,-.0199,-.011],[0,0,0],x_unit='deg',y_unit='deg',crs='EPSG:4269')
    a=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,coordinates=coords1)
    b=profile(source=SourceIdentity('b'*64,'segy:section'),segy_delays_ms=[-7,-5,-3],segy_native_samples=5,coordinates=coords2)
    project=Project([Entry.create('a',tmp_path/'a.seg',a),Entry.create('b',tmp_path/'b.seg',b)])
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w.attach_project(project)
    w.processing_panel._publish_group(project,'a',spatial.SEG_MEAN,(3.,100.,4326.),('a','b'),{})
    assert project.processing_history('a').current.layers[-1].value==(3.,100.,4326.)
    assert project.processing_history('b').current.layers[-1].value==(3.,100.,4269.)
    w.processing_panel._publish_group(project,'a',spatial.SEG_DIFF,(100.,4326.),('a','b'),{})
    assert project.processing_history('a').current.layers[-1].value==(100.,4326.)
    assert project.processing_history('b').current.layers[-1].value==(100.,4269.)
