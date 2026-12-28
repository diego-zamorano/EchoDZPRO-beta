from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog,QDialogButtonBox,QLabel,QLineEdit
from echodzpro.domain import NativeCoordinates
from echodzpro.projects import Entry,Project
from echodzpro.processing import Operation
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer
from test_segy_delay_model import profile


def test_signed_migration_uses_named_reference(qtbot,tmp_path,monkeypatch):
    coords=NativeCoordinates([-.01,-.0099,-.0098],[0,0,0],x_unit='deg',y_unit='deg')
    p=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,coordinates=coords)
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w.attach_project(Project([Entry.create('a',tmp_path/'profile.seg',p)]))
    seen=[]; original=QDialog.exec
    def configure(dialog):
        if dialog.windowTitle()!='Kirchhoff migration':return original(dialog)
        fields=dialog.findChildren(QLineEdit)
        for field,value in zip(fields[:6],('1500','30','50','0','0','0')):field.setText(value)
        seen.extend(label.text() for label in dialog.findChildren(QLabel))
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Apply).click()
        assert w.session.active.processing.layers
        dialog.reject()  # Scope-enabled filter dialogs stay open for tuning.
        return dialog.result()
    monkeypatch.setattr(QDialog,'exec',configure)
    w.processing_panel.add(Operation.KIRCHHOFF)
    layer=w.session.active.processing.layers[-1]
    assert layer.operation is Operation.SIGNED_KIRCHHOFF and layer.value[-1]==4326
    assert any('WGS 84' in text and 'before time zero' in text for text in seen)


def test_signed_migration_batch_freezes_each_reference(qtbot,tmp_path,monkeypatch):
    from echodzpro.domain import SourceIdentity
    a=profile(segy_delays_ms=[-7,-5,-3],segy_native_samples=5,
              coordinates=NativeCoordinates([-.01,-.0099,-.0098],[0,0,0],x_unit='deg',y_unit='deg',crs='EPSG:4326'))
    b=profile(source=SourceIdentity('b'*64,'segy:section'),segy_delays_ms=[-7,-5,-3],segy_native_samples=5,
              coordinates=NativeCoordinates([-.02,-.0199,-.0198],[0,0,0],x_unit='deg',y_unit='deg',crs='EPSG:4269'))
    project=Project([Entry.create('a',tmp_path/'a.seg',a),Entry.create('b',tmp_path/'b.seg',b)])
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    w=MainWindow();w.track_plot.map_settings=QSettings(str(tmp_path/'map.ini'),QSettings.Format.IniFormat)
    qtbot.addWidget(w,before_close_func=lambda window:setattr(window,'_dirty',False))
    w.show();w.attach_project(project)
    params=(1500.,30.,50.,0.,0.,0.,0.,0.,4326.)
    w.processing_panel._publish_group(project,'a',Operation.SIGNED_KIRCHHOFF,params,('a','b'),{})
    assert project.processing_history('a').current.layers[-1].value[-1]==4326.
    assert project.processing_history('b').current.layers[-1].value[-1]==4269.
