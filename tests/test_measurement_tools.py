import numpy as np
from PySide6.QtCore import QPointF, Qt


def test_multiple_measurements_drag_erase_and_profile_switch(qtbot):
    from echodzpro.ui.main import MainWindow
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, '_dirty', False))
    window.show(); window.open_demo(); qtbot.waitExposed(window)
    window.actions["reset_view"].trigger()
    plot = window.plot; tool = plot.measurement
    window.actions['measure_ab'].trigger()
    tool.select(10, 1.); assert tool.select(20, 2.) is not None
    assert tool.mode == 'ab' and not tool.points
    tool.select(30, 1.); assert tool.select(40, 2.) is not None
    assert len(tool._current()) == 2
    first = tool._current()[0]
    assert first['text'].toPlainText() == f"{first['result'].value_m:.1f} m"
    (xmin,xmax),(ymin,ymax) = plot.getViewBox().viewRange()
    assert xmin <= first['text'].pos().x() <= xmax
    assert ymin <= first['text'].pos().y() <= ymax

    def at(x,y):
        return plot.mapFromScene(plot.getViewBox().mapViewToScene(QPointF(x,y)))
    old = first['result'].value_m
    qtbot.mousePress(plot.viewport(), Qt.LeftButton, pos=at(20,2.))
    qtbot.mouseMove(plot.viewport(), at(25,2.5))
    qtbot.mouseRelease(plot.viewport(), Qt.LeftButton, pos=at(25,2.5))
    assert first['result'].value_m != old
    assert np.isclose(first['points'][1][1],25)
    window._history_step('undo')
    assert np.isclose(first['result'].value_m,old)
    window._history_step('redo')
    assert np.isclose(first['points'][1][1],25)
    window.profiles.setCurrentRow(1)
    assert not first['line'].isVisible()
    window.profiles.setCurrentRow(0)
    assert first['line'].isVisible() and len(tool._current()) == 2
    window.actions['annotation_erase'].trigger()
    qtbot.mouseClick(plot.viewport(), Qt.LeftButton, pos=at(17.5,1.75))
    assert len(tool._current()) == 1


def test_measurement_label_clamped_near_view_edge(qtbot):
    from echodzpro.ui.main import MainWindow
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w: setattr(w, '_dirty', False))
    window.show(); window.open_demo(); qtbot.waitExposed(window)
    window.actions["reset_view"].trigger()
    plot=window.plot; tool=plot.measurement
    window.actions['measure_ab'].trigger()
    tool.select(124, 7.0); result=tool.select(127, 7.75)
    assert result is not None
    record=tool._current()[0]
    tool._place_labels()
    visible=plot.getViewBox().sceneBoundingRect()
    label=record['text'].sceneBoundingRect()
    assert label.left() >= visible.left()-1
    assert label.right() <= visible.right()+1
    assert label.top() >= visible.top()-1
    assert label.bottom() <= visible.bottom()+1
    plot.getViewBox().setRange(xRange=(0, 20), yRange=(0, 2), padding=0)
    tool._place_labels()
    assert not record['text'].isVisible()


def test_segment_visibility_for_crossing_and_nonintersecting_diagonals():
    from echodzpro.ui.qt_measure import _segment_in_rect
    rect=((0,1),(0,1))
    assert _segment_in_rect((-1,.5),(2,.5),rect)
    assert not _segment_in_rect((-1,.9),(.9,2),rect)


def test_seismic_measurement_updates_when_velocity_changes(qtbot):
    from dataclasses import replace
    from echodzpro.ui.main import MainWindow
    window=MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w:setattr(w,'_dirty',False))
    window.show();window.open_demo();window.profiles.setCurrentRow(4)
    window.actions['measure_ab'].trigger()
    tool=window.plot.measurement
    tool.select(10,1.);tool.select(10,3.)
    record=tool._current()[0]
    before=record['result'].value_m
    window.plot.set_seismic_display(replace(window.plot.seismic_display,water_velocity=3000.))
    assert np.isclose(record['result'].value_m,2*before)


def test_measurements_and_annotations_share_keyboard_history(qtbot):
    from echodzpro.annotations import Mark
    from echodzpro.ui.main import MainWindow
    window=MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w:setattr(w,'_dirty',False))
    window.show();window.open_demo();qtbot.waitExposed(window)
    plot=window.plot;tool=plot.measurement
    window.actions['measure_ab'].trigger()
    tool.select(10,1.);assert tool.select(20,2.) is not None
    record=tool._current()[0]
    key=plot.annotation_tool.key()
    brush=Mark('brush','#ff3030',((10.,1.),(20.,2.)))
    waypoint=Mark('waypoint','#ff3030',((12.,1.),),'W1')
    window.commit_marks(key,(),(brush,),'Draw brush stroke')
    window.commit_marks(key,(brush,),(brush,waypoint),'Add waypoint')
    window.activateWindow();plot.setFocus();qtbot.wait(100)
    for expected in ((brush,),(),None):
        qtbot.keyClick(plot,Qt.Key_Z,modifier=Qt.ControlModifier)
        if expected is None:
            assert not tool._current() and not record['line'].isVisible()
        else:assert window.session.project.marks(*key)==expected
    for _ in range(3):qtbot.keyClick(plot,Qt.Key_Z,modifier=Qt.ControlModifier|Qt.ShiftModifier)
    assert tool._current()==[record]
    assert window.session.project.marks(*key)==(brush,waypoint)


def test_sidevu_measurement_undo_and_eraser_redo(qtbot,monkeypatch):
    from types import SimpleNamespace
    import echodzpro.ui.qt_measure as measurement
    monkeypatch.setattr(measurement,'measure_ab',lambda *args,**kwargs:SimpleNamespace(value_m=2.,kind='A–B',method='synthetic'))
    from echodzpro.ui.main import MainWindow
    window=MainWindow()
    qtbot.addWidget(window, before_close_func=lambda w:setattr(w,'_dirty',False))
    window.show();window.open_demo();window.profiles.setCurrentRow(3);qtbot.waitExposed(window)
    window.actions['measure_ab'].trigger()
    tool=window.plot.measurement
    tool.select(1.,10.);assert tool.select(2.,20.) is not None
    record=tool._current()[0]
    window._history_step('undo');assert not tool._current()
    window._history_step('redo');assert tool._current()==[record]
    assert tool.erase_at(1.5,15.)
    window._history_step('undo');assert tool._current()==[record]
    window._history_step('redo');assert not tool._current()
