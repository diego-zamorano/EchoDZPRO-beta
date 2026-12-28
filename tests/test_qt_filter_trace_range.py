import numpy as np
import pytest
from types import SimpleNamespace
from PySide6.QtWidgets import QDialog,QMainWindow
from echodzpro.ui.qt_filter_trace_range import TraceRangeSelection,TraceRangeWidget,FilterCursorMonitor
from echodzpro.ui.qt_filter_form import ApplyScope
from echodzpro.ui.qt_viewer import ProfilePlot
from test_spectrum import profile


def setup_window(qtbot):
    p=profile();entry=SimpleNamespace(id='one',profile=p)
    window=QMainWindow();qtbot.addWidget(window);window.plot=ProfilePlot()
    window.session=SimpleNamespace(active=entry);window.setCentralWidget(window.plot);window.show()
    dialog=QDialog(window);qtbot.addWidget(dialog);dialog.show()
    return window,dialog,entry


def test_trace_scope_single_file_and_click_selection(qtbot):
    window,dialog,entry=setup_window(qtbot)
    scope=ApplyScope('one',[('one','test')],{'enabled':True},dialog)
    scope.selector.setCurrentIndex(3);selection=scope.range_widget
    assert selection is not None
    selection.start_selection();assert dialog.windowOpacity()==pytest.approx(.5,abs=.01)
    selection.button_state(False,None);selection.button_state(True,(entry.profile,2))
    selection.button_state(False,None);selection.button_state(True,(entry.profile,0))
    selected=scope.selected();assert isinstance(selected,TraceRangeSelection)
    assert (selected.first,selected.last)==(1,3) and selected.validate(entry)==(0,3)
    assert dialog.windowOpacity()==pytest.approx(1.,abs=.01)
    selection.start_selection()
    with pytest.raises(ValueError,match='Finish or cancel'):scope.selected()
    scope.selector.setCurrentIndex(0)
    assert dialog.windowOpacity()==pytest.approx(1.,abs=.01) and not selection._selecting
    scope.selector.setCurrentIndex(3)
    selection.first.setValue(3);selection.last.setValue(1)
    with pytest.raises(ValueError,match='First trace'):scope.selected()
    dialog.close();window.close()


def test_cancel_and_changed_profile_restore_opacity(qtbot):
    window,dialog,entry=setup_window(qtbot)
    widget=TraceRangeWidget(dialog,window,'one');widget.start_selection()
    widget.cancel_selection();assert dialog.windowOpacity()==pytest.approx(1.,abs=.01)
    widget.start_selection();window.session.active=SimpleNamespace(id='two',profile=entry.profile)
    widget.button_state(False,None);assert dialog.windowOpacity()==pytest.approx(1.,abs=.01)
    with pytest.raises(ValueError,match='active profile changed'):widget.selection()
    dialog.close();window.close()


def test_scope_keeps_existing_modes_and_disables_unsupported(qtbot):
    window,dialog,entry=setup_window(qtbot)
    scope=ApplyScope('one',[('one','one'),('two','two')],{'enabled':False,'reason':'No safe range'},dialog)
    assert not scope.selector.model().item(3).isEnabled()
    assert scope.selected()==('one',)
    scope.selector.setCurrentIndex(1);assert scope.selected()==('one','two')
    scope.selector.setCurrentIndex(2);assert scope.selected()==('one',)
    dialog.close();window.close()


def test_identity_rejects_reordered_records():
    source=SimpleNamespace(sha256='a'*64,stream='test')
    p=SimpleNamespace(source=source,shape=(5,3),record_ids=np.array([1,2,3]))
    entry=SimpleNamespace(id='a',profile=p);selected=TraceRangeSelection.capture(entry,1,2)
    assert selected.validate(entry)==(0,2)
    p2=SimpleNamespace(source=source,shape=(5,3),record_ids=np.array([1,3,2]))
    with pytest.raises(ValueError,match='geometry changed'):selected.validate(SimpleNamespace(id='a',profile=p2))

def test_modal_monitor_cursor_and_clicks_do_not_trigger_profile_tools(qtbot,monkeypatch):
    from PySide6.QtCore import QPointF,Qt
    from PySide6.QtWidgets import QApplication
    from echodzpro.ui.viewer import geometry
    window,dialog,entry=setup_window(qtbot);plot=window.plot
    plot.profile=entry.profile;plot.display_geometry=geometry(entry.profile)
    plot.getViewBox().setRange(xRange=(0,2),yRange=(0,255),padding=0)
    dialog.move(window.x()+window.width()+40,window.y());dialog.setWindowModality(Qt.WindowModality.ApplicationModal);dialog.show()
    widget=TraceRangeWidget(dialog,window,'one');widget.start_selection()
    calls=[];monkeypatch.setattr(plot,'_cursor',lambda point:calls.append(point))
    monkeypatch.setattr(QApplication,'widgetAt',lambda point:plot.viewport())
    def position(x):return plot.mapToGlobal(plot.mapFromScene(plot.getViewBox().mapViewToScene(QPointF(x,100))))
    monitor=widget.monitor
    monitor.sample(position(.05),False);monitor.sample(position(.05),True);monitor.sample(position(.05),False)
    monitor.sample(position(1.95),True);monitor.sample(position(1.95),False)
    assert (widget.first.value(),widget.last.value())==(1,3) and len(calls)==2
    before=len(calls);monitor.sample(dialog.frameGeometry().center(),False);assert len(calls)==before
    assert not widget._selecting and dialog.windowOpacity()==pytest.approx(1.,abs=.01)
    dialog.close();window.close()

def test_filter_and_mute_dialog_install_cursor_monitor(qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog
    from echodzpro.ui.qt_filter_form import parameters
    from echodzpro.ui.qt_mute_below import MuteBelowDialog
    from echodzpro.picking import PickingCatalog
    window,_,entry=setup_window(qtbot)
    seen=[]
    def fake_exec(dialog):
        seen.append(dialog._filter_cursor_monitor is not None)
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(QDialog,'exec',fake_exec)
    parameters(window,'Test',[('Value',1.,0.,10.)])
    mute=MuteBelowDialog(window,PickingCatalog(entry.profile),1,lambda *args:None)
    qtbot.addWidget(mute);assert mute._filter_cursor_monitor is not None
    assert seen==[True]
    mute.close();window.close()
