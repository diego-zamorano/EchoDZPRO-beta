import numpy as np
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from echodzpro.domain import Axis, Profile, SourceIdentity
from echodzpro.projects import Project, Entry
from echodzpro.ui.main import MainWindow
from echodzpro.ui.qt_tiles import TileLayer


def test_cursor_only_on_valid_picking_samples(tmp_path,qtbot,monkeypatch):
    data=np.ones((10,10),dtype=np.float32)
    mask=np.ones_like(data,dtype=bool);mask[4,4]=False
    p=Profile(source=SourceIdentity('a'*64,'bubbles:txt'),modality='Seismics',
              amplitudes=data,valid_mask=mask,record_ids=np.arange(1,11),amplitude_unit='counts',
              sample_axes=[Axis('two_way_time',np.arange(10.),'ms')])
    monkeypatch.setattr(TileLayer,'schedule',lambda *args:None)
    window=MainWindow();qtbot.addWidget(window)
    window.attach_project(Project([Entry.create('one',tmp_path/'profile.txt',p)]))
    window.show();qtbot.waitExposed(window)
    plot=window.plot;tool=plot.picking_tool
    view=plot.getViewBox()
    def at(x,y):return plot.mapFromScene(view.mapViewToScene(QPointF(x,y)))
    def move(pos):
        event=QMouseEvent(QEvent.Type.MouseMove,QPointF(pos),QPointF(plot.viewport().mapToGlobal(pos)),
                          Qt.MouseButton.NoButton,Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(plot.viewport(),event)
    tool.start('manual')
    move(at(2,2))
    assert plot.viewport().cursor().shape()==Qt.CursorShape.CrossCursor
    move(at(4,4))
    assert plot.viewport().cursor().shape()!=Qt.CursorShape.CrossCursor
    move(plot.viewport().rect().topLeft()+QPointF(2,2).toPoint())
    assert plot.viewport().cursor().shape()!=Qt.CursorShape.CrossCursor
    tool.clear()
    assert plot.viewport().cursor().shape()!=Qt.CursorShape.CrossCursor
    tool.start('smart')
    move(at(2,2))
    assert plot.viewport().cursor().shape()==Qt.CursorShape.CrossCursor
    move(at(4,4))
    assert plot.viewport().cursor().shape()!=Qt.CursorShape.CrossCursor
    tool.clear()
    window._dirty=False
