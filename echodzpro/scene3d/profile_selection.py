"""Explicit, click-only selection of an existing 3D profile layer."""
from vtkmodules.vtkRenderingCore import vtkCellPicker


class ProfileSelectionTool:
    def __init__(self,interactor,renderer,actors,selected,message,*,picker=None):
        self.interactor=interactor;self.renderer=renderer;self.actors=actors
        self.selected=selected;self.message=message;self.enabled=False;self.start=None
        self.picker=picker or vtkCellPicker();self.picker.SetTolerance(.008)
        self.press=interactor.AddObserver('LeftButtonPressEvent',self._press,.5)
        self.release=interactor.AddObserver('LeftButtonReleaseEvent',self._release,.5)

    def set_enabled(self,value):
        self.enabled=bool(value);self.start=None
        self.message('Click a visible profile or navigation line to open it in 2D.' if self.enabled else '')

    def _press(self,caller,event):
        if self.enabled:self.start=tuple(self.interactor.GetEventPosition())

    def _release(self,caller,event):
        if not self.enabled or self.start is None:return
        point=tuple(self.interactor.GetEventPosition());start=self.start;self.start=None
        if (point[0]-start[0])**2+(point[1]-start[1])**2>25:return
        candidates=self.actors()
        self.picker.InitializePickList();self.picker.PickFromListOn()
        for actor,entry_id,navigation in candidates:
            if actor.GetVisibility():self.picker.AddPickList(actor)
        if not self.picker.Pick(point[0],point[1],0,self.renderer):
            self.message('No selectable profile at this point.');return
        actor=self.picker.GetActor()
        match=next(((value,navigation) for candidate,value,navigation in candidates if candidate is actor or candidate==actor),None)
        if match is None:self.message('No selectable profile at this point.');return
        entry_id,navigation=match
        hit=None
        if navigation:
            import math
            position=self.picker.GetPickPosition()
            if len(position)>=2 and all(math.isfinite(float(v)) for v in position[:2]):
                if navigation is True:
                    hit={'cell':int(self.picker.GetCellId()),'sub':int(self.picker.GetSubId()),
                         'xy':[float(position[0]),float(position[1])]}
                elif navigation=='curtain':
                    hit=_curtain_hit(actor,self.picker.GetCellId(),position)
                elif navigation=='bottom_line':
                    hit=_line_hit(actor,self.picker.GetCellId(),self.picker.GetSubId(),position)
        self.selected(entry_id,hit)

    def close(self):
        self.interactor.RemoveObserver(self.press);self.interactor.RemoveObserver(self.release)
        self.enabled=False;self.start=None


def _line_hit(actor,cell_id,sub_id,position):
    """Identify one continuous rendered bottom-line interval and source traces."""
    import math
    try:
        mesh=actor.GetMapper().GetInput()
        if not 0<=cell_id<mesh.GetNumberOfCells():return None
        cell=mesh.GetCell(cell_id);indices=mesh.GetPointData().GetArray('Source trace index')
        if cell is None or indices is None or not 0<=sub_id<cell.GetNumberOfPoints()-1:return None
        ends=[];traces=[];matrix=actor.GetMatrix()
        for offset in (0,1):
            point_id=cell.GetPointId(sub_id+offset);world=matrix.MultiplyPoint((*mesh.GetPoint(point_id),1.))
            if not all(math.isfinite(float(v)) for v in world) or abs(world[3]-1.)>1e-9:return None
            ends.append([float(world[0]),float(world[1])]);traces.append(int(indices.GetTuple1(point_id)))
        if traces[0]==traces[1]:return None
        return {'kind':'line','xy':[float(position[0]),float(position[1])],'ends':ends,'traces':traces}
    except (AttributeError,TypeError,ValueError,OverflowError):return None


def _curtain_hit(actor,cell_id,position):
    """Describe a picked vertical triangle without guessing source traces.

    The 2D parent validates these endpoints against its captured navigation.
    A triangle with three distinct XY positions, zero width, malformed data or
    a non-finite transformation is not used to choose a trace.
    """
    import math
    try:
        mesh=actor.GetMapper().GetInput()
        if not 0<=cell_id<mesh.GetNumberOfCells():return None
        cell=mesh.GetCell(cell_id)
        if cell is None or cell.GetNumberOfPoints()!=3:return None
        matrix=actor.GetMatrix();points=[];trace_array=mesh.GetPointData().GetArray('Source trace index')
        traces=[]
        for i in range(3):
            point_id=cell.GetPointId(i);native=mesh.GetPoint(point_id)
            world=matrix.MultiplyPoint((*native,1.))
            if not all(math.isfinite(float(v)) for v in world) or abs(world[3]-1.)>1e-9:return None
            xy=(float(world[0]),float(world[1]))
            if trace_array is not None:
                trace=int(trace_array.GetTuple1(point_id))
                if trace in traces:
                    p=points[traces.index(trace)]
                    if math.hypot(xy[0]-p[0],xy[1]-p[1])>1e-6:return None
                else:traces.append(trace);points.append(xy)
            elif not any(math.hypot(xy[0]-p[0],xy[1]-p[1])<=1e-6 for p in points):points.append(xy)
        if len(points)!=2:return None
        result={'kind':'curtain','xy':[float(position[0]),float(position[1])],
                'ends':[list(points[0]),list(points[1])]}
        if trace_array is not None:result['traces']=traces
        return result
    except (AttributeError,TypeError,ValueError,OverflowError):return None
