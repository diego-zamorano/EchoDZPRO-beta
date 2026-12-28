"""Modal-filter cursor information and safe trace-range selection.

The filter remains modal: physical clicks are sampled only while a range is
being selected and never sent to the underlying interpretation tools.
"""
from dataclasses import dataclass
import hashlib
import sys
import numpy as np
from PySide6.QtCore import QObject, QTimer, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget


def records_digest(profile):
    records=np.ascontiguousarray(profile.record_ids,dtype='<i8')
    return hashlib.sha256(memoryview(records)).hexdigest()


@dataclass(frozen=True,slots=True)
class TraceRangeSelection:
    entry_id: str
    source_sha256: str
    source_stream: str
    trace_count: int
    records_sha256: str
    first: int
    last: int

    @classmethod
    def capture(cls,entry,first,last):
        p=entry.profile;n=p.shape[1]
        if type(first) is not int or type(last) is not int or not 1<=first<=last<=n:
            raise ValueError('Choose a valid inclusive trace range.')
        return cls(entry.id,p.source.sha256,p.source.stream,n,records_digest(p),first,last)

    def validate(self,entry):
        if entry is None or entry.id!=self.entry_id:raise ValueError('The active profile changed. Reopen the filter.')
        p=entry.profile
        if (p.source.sha256!=self.source_sha256 or p.source.stream!=self.source_stream or
                p.shape[1]!=self.trace_count or records_digest(p)!=self.records_sha256):
            raise ValueError('The profile geometry changed. Reopen the filter.')
        if not 1<=self.first<=self.last<=self.trace_count:raise ValueError('Invalid trace range.')
        return self.first-1,self.last


def _left_button_down():
    if sys.platform=='win32':
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(0x01)&0x8000)
    return bool(QApplication.mouseButtons() & Qt.MouseButton.LeftButton)


class FilterCursorMonitor(QObject):
    """Poll global pointer while dialog is modal, without synthesizing clicks."""
    def __init__(self,dialog,window):
        super().__init__(dialog);self.dialog=dialog;self.window=window;self.selector=None;self._last_hover=None;self._last_poll=None
        self.timer=QTimer(self);self.timer.setInterval(20);self.timer.timeout.connect(self.poll)
        self.timer.start();dialog.finished.connect(self.stop)

    def stop(self,*_):
        if self.selector is not None:self.selector.cancel_selection()
        self.timer.stop()

    def poll(self):
        if not self.dialog.isVisible():return
        modal=QApplication.activeModalWidget()
        if modal is not None and modal is not self.dialog:return
        position=QCursor.pos()
        plot=getattr(self.window,'plot',None)
        key=(position.x(),position.y(),id(getattr(plot,'profile',None)),id(getattr(plot,'display_geometry',None)),
             self.dialog.x(),self.dialog.y())
        selecting=self.selector is not None and self.selector._selecting
        if not selecting and key==self._last_poll:return
        self._last_poll=key
        self.sample(position,_left_button_down())

    def sample(self,global_pos,left_down):
        if not self.dialog.isVisible():return
        if self.dialog.frameGeometry().contains(global_pos):
            if self.selector is not None:self.selector.button_state(left_down,None)
            return
        plot=getattr(self.window,'plot',None)
        if plot is None or getattr(plot,'display_geometry',None) is None:
            if self.selector is not None:self.selector.button_state(left_down,None)
            return
        viewport=plot.viewport();local=viewport.mapFromGlobal(global_pos)
        target=QApplication.widgetAt(global_pos)
        if not viewport.rect().contains(local) or target is None or (target is not viewport and not viewport.isAncestorOf(target)):
            if self.selector is not None:self.selector.button_state(left_down,None)
            return
        scene=plot.mapToScene(plot.mapFromGlobal(global_pos));vb=plot.getViewBox()
        if not vb.sceneBoundingRect().contains(scene):
            if self.selector is not None:self.selector.button_state(left_down,None)
            return
        # This is the same read-only cursor inspection used by normal hover.
        marker=(global_pos.x(),global_pos.y(),id(plot.profile),id(plot.display_geometry))
        if marker!=self._last_hover:
            plot._cursor(scene);self._last_hover=marker
        if self.selector is not None:
            from .map_model import trace_at_cursor
            point=vb.mapSceneToView(scene)
            hit=trace_at_cursor(plot.display_geometry,point.x(),point.y(),plot.pair,plot.profile)
            self.selector.button_state(left_down,hit)


def install_filter_cursor_monitor(dialog,window):
    """Install once; dialogs without a profile plot remain untouched."""
    monitor=getattr(dialog,'_filter_cursor_monitor',None)
    if monitor is None and window is not None and hasattr(window,'plot'):
        monitor=FilterCursorMonitor(dialog,window);dialog._filter_cursor_monitor=monitor
    return monitor


class TraceRangeWidget(QWidget):
    def __init__(self,dialog,window,current,range_options=None):
        super().__init__(dialog);self.dialog=dialog;self.window=window;self.current=current
        entry=window.session.active
        if entry is None or entry.id!=current:raise ValueError('The active profile changed.')
        self._initial_profile=entry.profile
        self.identity=TraceRangeSelection.capture(entry,1,entry.profile.shape[1])
        self._selecting=False;self._armed=False;self._previous_down=False;self._first_hit=None;self._opacity=None
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        row=QHBoxLayout();row.addWidget(QLabel('First trace'))
        self.first=QSpinBox();self.first.setObjectName('filterTraceFirst');self.first.setRange(1,self.identity.trace_count);self.first.setValue(1);row.addWidget(self.first)
        row.addWidget(QLabel('Last trace'))
        self.last=QSpinBox();self.last.setObjectName('filterTraceLast');self.last.setRange(1,self.identity.trace_count);self.last.setValue(self.identity.trace_count);row.addWidget(self.last)
        self.select=QPushButton('Select on profile');self.select.setObjectName('filterTraceSelect');self.select.clicked.connect(self.start_selection);row.addWidget(self.select)
        self.cancel=QPushButton('Cancel selection');self.cancel.hide();self.cancel.clicked.connect(self.cancel_selection);row.addWidget(self.cancel)
        layout.addLayout(row)
        self.status=QLabel('Positions are 1-based and apply only to the current file.');self.status.setWordWrap(True);layout.addWidget(self.status)
        self.monitor=install_filter_cursor_monitor(dialog,window)
        if self.monitor is not None:self.monitor.selector=self
        dialog.finished.connect(self.cancel_selection)

    def selection(self):
        if self._selecting:raise ValueError('Finish or cancel the trace selection before applying.')
        self.identity.validate(self.window.session.active)
        first,last=self.first.value(),self.last.value()
        if first>last:raise ValueError('First trace must not exceed last trace.')
        return TraceRangeSelection.capture(self.window.session.active,first,last)

    def start_selection(self):
        try:self.identity.validate(self.window.session.active)
        except ValueError as exc:self.status.setText(str(exc));return
        self._selecting=True;self._first_hit=None;self._armed=False;self._previous_down=True
        self._opacity=self.dialog.windowOpacity();self.dialog.setWindowOpacity(.5)
        self.select.setEnabled(False);self.cancel.show()
        self.status.setText('Click the first trace, then the last trace on the profile. The filter window remains modal.')

    def button_state(self,down,hit):
        if not self._selecting:return
        active=self.window.session.active
        if active is None or active.id!=self.current or active.profile is not self._initial_profile:
            self.cancel_selection();self.status.setText('The active profile changed. Reopen the filter.');return
        if not down:self._armed=True
        edge=bool(down and not self._previous_down and self._armed)
        self._previous_down=bool(down)
        if not edge or hit is None:return
        profile,j=hit
        if profile is not self.window.session.active.profile or not 0<=j<self.identity.trace_count:
            self.status.setText('Select a trace of the active profile.');return
        j=int(j)+1
        if self._first_hit is None:
            self._first_hit=j;self.status.setText(f'First trace: {j}. Click the last trace on the profile.')
        else:
            self.first.setValue(min(self._first_hit,j));self.last.setValue(max(self._first_hit,j))
            self.cancel_selection();self.status.setText(f'Selected traces {self.first.value()}–{self.last.value()} (inclusive).')

    def cancel_selection(self,*_):
        if not self._selecting:return
        self._selecting=False;self._armed=False;self._previous_down=False;self._first_hit=None
        if self._opacity is not None:self.dialog.setWindowOpacity(self._opacity)
        self._opacity=None;self.select.setEnabled(True);self.cancel.hide()
        self.status.setText('Selection ended. Positions are 1-based and apply only to the current file.')
