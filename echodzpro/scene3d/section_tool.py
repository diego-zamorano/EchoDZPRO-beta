"""Two click section endpoints restricted to one selected visible surface."""
import math
from vtkmodules.vtkRenderingCore import vtkCellPicker


class SectionTool:
    def __init__(self,interactor,renderer,actors,complete,message):
        self.interactor=interactor;self.renderer=renderer;self.actors=actors
        self.complete=complete;self.message=message;self.enabled=False;self.first=None
        self.picker=vtkCellPicker();self.picker.SetTolerance(.005)
        self.observer=interactor.AddObserver('LeftButtonPressEvent',self._click,1.)

    def set_enabled(self,value):
        self.enabled=bool(value);self.first=None
        if self.enabled:self.message('Select two endpoints on the selected surface.')

    def _click(self,caller,event):
        if not self.enabled:return
        actors=self.actors()
        if not actors:self.first=None;self.message('The selected surface changed; restart the section.');return
        self.picker.InitializePickList();self.picker.PickFromListOn()
        for actor in actors:self.picker.AddPickList(actor)
        x,y=self.interactor.GetEventPosition()
        if not self.picker.Pick(x,y,0,self.renderer):
            self.message('Select a point on the selected surface.');return
        point=self.picker.GetPickPosition()
        if len(point)!=3 or not all(math.isfinite(float(v)) for v in point):return
        xy=(float(point[0]),float(point[1]))
        if self.first is None:self.first=xy;self.message('Select the second section endpoint.');return
        first=self.first;self.first=None
        if math.dist(first,xy)<=1e-9:self.message('Section endpoints must be distinct.');return
        self.complete(first,xy)

    def close(self):
        self.interactor.RemoveObserver(self.observer);self.enabled=False;self.first=None
