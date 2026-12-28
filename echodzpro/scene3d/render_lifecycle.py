"""Redraw the VTK viewport after Qt shows or restores its top-level window."""
from PySide6.QtCore import QEvent,QObject,QTimer


class ViewportRedraw(QObject):
    def __init__(self,window,widget):
        super().__init__(window)
        self.window=window;self.widget=widget
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(50)
        self.timer.timeout.connect(self.render)
        window.installEventFilter(self)

    def eventFilter(self,obj,event):
        if obj is self.window and event.type() in (QEvent.Type.Show,QEvent.Type.WindowStateChange):
            self.timer.start()
        return False

    def render(self):
        if (self.window.isVisible() and not self.window.isMinimized() and
                not getattr(self.window,'_vtk_closed',False) and
                not getattr(self.window,'_closed_vtk',False) and
                not getattr(self.widget,'_closed',False)):
            self.widget.GetRenderWindow().Render()
