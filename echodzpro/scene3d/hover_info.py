"""Compact, explicitly relative 3D cursor readout with bounded picking."""
import math
from PySide6.QtCore import QObject,QTimer
from vtkmodules.vtkRenderingCore import vtkCellPicker


def format_hover(name,group,position,exaggeration,trace=None):
    if len(position)!=3 or not all(math.isfinite(float(v)) for v in position):return ''
    if not math.isfinite(exaggeration) or exaggeration<=0:return ''
    x,y,z=map(float,position); z/=exaggeration
    # Coordinates are local to the scene; elevation is not implied by Z.
    trace_text='—' if trace is None else f'≈{trace+1}'
    return f'{name} | X local {x:.2f} m | Y local {y:.2f} m | Z visual {z:.2f} m | Trace {trace_text}'


class HoverInfo(QObject):
    def __init__(self,window,interactor,renderer,layers,metadata,label):
        super().__init__(window)
        self.window,self.interactor,self.renderer=window,interactor,renderer
        self.layers,self.metadata,self.label=layers,metadata,label
        self.picker=vtkCellPicker();self.picker.SetTolerance(.004)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(120)
        self.timer.timeout.connect(self.update)
        self.observer=interactor.AddObserver('MouseMoveEvent',self._moved,-1.)
    def _moved(self,*_):
        self.timer.start()
    def update(self):
        if getattr(self.window,'_vtk_closed',False) or not self.window.isVisible():return
        rows=[];self.picker.InitializePickList();self.picker.PickFromListOn()
        for row,visual,_ in tuple(self.layers):
            if not visual.GetVisibility():continue
            for actor in getattr(visual,'parts',(visual,)):
                if actor.GetVisibility() and actor.GetPickable():
                    self.picker.AddPickList(actor);rows.append((row,actor))
        if not rows:self.label.clear();return
        x,y=self.interactor.GetEventPosition()
        if not self.picker.Pick(x,y,0,self.renderer):self.label.clear();return
        actor=self.picker.GetActor()
        row=next((row for row,part in rows if part is actor or part==actor),None)
        if row is None:self.label.clear();return
        trace=None
        try:
            mesh=actor.GetMapper().GetInput();index=mesh.GetPointData().GetArray('Source trace index')
            point=self.picker.GetPointId()
            if index is not None and 0<=point<index.GetNumberOfTuples():
                value=float(index.GetTuple1(point))
                if math.isfinite(value) and value>=0 and value.is_integer():trace=int(value)
        except (AttributeError,TypeError,ValueError,OverflowError):pass
        name=row.text(0);group=row.parent().text(0) if row.parent() is not None else ''
        result=format_hover(name,group,self.picker.GetPickPosition(),float(self.window._vertical_exaggeration),trace)
        self.label.setText(result)
        meta=self.metadata.get(id(row),{})
        self.label.setToolTip(str(meta.get('vertical_reference','Local display coordinates; no datum implied.')))
    def close(self,*_):
        self.timer.stop()
        if self.observer is not None:
            try:self.interactor.RemoveObserver(self.observer)
            except (AttributeError,RuntimeError):pass
            self.observer=None
