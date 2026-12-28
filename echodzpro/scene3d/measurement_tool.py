"""Interactive two-point VTK measurement with host-owned frame validation."""
import numpy as np
from vtkmodules.vtkFiltersSources import vtkLineSource
from vtkmodules.vtkRenderingCore import vtkActor, vtkBillboardTextActor3D, vtkCellPicker, vtkPolyDataMapper, vtkTextActor
from .geometry import SceneError
from .measurement import measure_points


class MeasurementTool:
    """Capture left clicks while enabled; host supplies frame metadata per actor.

    ``frame_for(actor)`` returns a mapping with ``frame_id``,
    ``vertical_reference``, ``provenance``, ``vertical_exaggeration`` and
    ``vertical_origin_m``, or None for an unmeasurable actor. Actors from the
    same frame must use the same vertical display transform. Displayed picked
    coordinates are inverted using that transform before computing distances.
    ``message(text)`` reports missing picks, invalid frames and results.
    """
    def __init__(self, interactor, renderer, frame_for, message, *, picker=None):
        self.interactor,self.renderer,self.frame_for,self.message=interactor,renderer,frame_for,message
        self.picker=picker or vtkCellPicker();self.picker.SetTolerance(.005)
        self.enabled=False;self.first=None;self.last_measurement=None;self._display_origin=0.;self._previous=[]
        self.line=vtkLineSource();mapper=vtkPolyDataMapper();mapper.SetInputConnection(self.line.GetOutputPort())
        self.actor=vtkActor();self.actor.SetMapper(mapper);self.actor.GetProperty().SetColor(.1,1.,.25);self.actor.GetProperty().SetLineWidth(3.)
        self.label=vtkTextActor();self.label.SetPosition(12,12);self.label.GetTextProperty().SetColor(.1,1.,.25)
        self.actor.PickableOff();self.label.PickableOff()
        self.renderer.AddActor(self.actor);self.renderer.AddViewProp(self.label)
        self.actor.SetVisibility(False);self.label.SetVisibility(False)
        self.observer=interactor.AddObserver('LeftButtonPressEvent',self._click,1.0)

    def set_enabled(self, enabled):
        self.enabled=bool(enabled);self.first=None
        self.message('Select two points in the same 3D reference.' if self.enabled else '3D measurement disabled.')

    def set_display_color(self,color):
        """Change only annotation colours, preserving measurement coordinates."""
        rgb=tuple(float(value) for value in color)
        if len(rgb)!=3 or not np.isfinite(rgb).all() or any(value<0 or value>1 for value in rgb):
            raise ValueError('Invalid measurement display color.')
        self._display_color=rgb
        self.actor.GetProperty().SetColor(*rgb);self.label.GetTextProperty().SetColor(*rgb)
        for _,_,_,actor,label in self._previous:
            actor.GetProperty().SetColor(*rgb);label.GetTextProperty().SetColor(*rgb)

    def clear(self, *, scene_changed=True):
        had_measurement=self.first is not None or self.last_measurement is not None or bool(self._previous)
        self.first=None;self.last_measurement=None;self._display_origin=0.
        self.actor.SetVisibility(False);self.label.SetVisibility(False)
        for _,_,_,actor,label in self._previous:
            self.renderer.RemoveActor(actor);self.renderer.RemoveViewProp(label)
        self._previous.clear()
        if had_measurement:self.message('Measurements cleared because the scene changed.' if scene_changed else 'Measurements cleared.')

    def measurements(self):
        """Completed measurements and their display origins, oldest first."""
        result=[(item,origin) for item,origin,_,_,_ in self._previous]
        if self.last_measurement is not None and self.actor.GetVisibility():
            result.append((self.last_measurement,self._display_origin))
        return tuple(result)

    def restore_measurements(self, records, exaggeration):
        """Restore validated physical endpoints; never reinterpret a datum."""
        if not isinstance(records,list) or len(records)>200:
            raise SceneError('Invalid saved 3D measurements.')
        if isinstance(exaggeration,bool) or not np.isfinite(exaggeration) or exaggeration<=0:
            raise SceneError('Invalid vertical display scale.')
        validated=[]
        for record in records:
            if not isinstance(record,dict) or set(record)!={'start','end','vertical_reference','provenance','origin'}:
                raise SceneError('Invalid saved 3D measurement.')
            origin=record['origin']
            if isinstance(origin,bool) or not isinstance(origin,(int,float)) or not np.isfinite(origin) or abs(origin)>1e12:
                raise SceneError('Invalid measurement display origin.')
            result=measure_points(record['start'],record['end'],vertical_reference=record['vertical_reference'],provenance=record['provenance'])
            validated.append((result,float(origin)))
        self.clear(scene_changed=False)
        for result,origin in validated:
            self._save_previous()
            self.last_measurement=result;self._display_origin=origin
            def display(point):return (point[0],point[1],origin+(point[2]-origin)*exaggeration)
            self.line.SetPoint1(*display(result.start_m));self.line.SetPoint2(*display(result.end_m));self.line.Update()
            self.label.SetInput(f'{result.distance_m:.2f} m  |  horizontal {result.horizontal_m:.2f} m  |  ΔZ {result.vertical_m:.2f} m')
            self.actor.SetVisibility(True);self.label.SetVisibility(True)

    def _save_previous(self):
        if self.last_measurement is None or not self.actor.GetVisibility():return
        line=vtkLineSource();line.SetPoint1(self.line.GetPoint1());line.SetPoint2(self.line.GetPoint2());line.Update()
        mapper=vtkPolyDataMapper();mapper.SetInputConnection(line.GetOutputPort())
        actor=vtkActor();actor.SetMapper(mapper);actor.GetProperty().SetColor(*getattr(self,'_display_color',(.1,1.,.25)));actor.GetProperty().SetLineWidth(3.);actor.PickableOff()
        label=vtkBillboardTextActor3D();label.SetInput(f'{self.last_measurement.distance_m:.2f} m')
        label.GetTextProperty().SetColor(*getattr(self,'_display_color',(.1,1.,.25)));label.GetTextProperty().SetFontSize(14);label.SetDisplayOffset(6,6);label.PickableOff()
        a,b=line.GetPoint1(),line.GetPoint2();label.SetPosition(*[x/2+y/2 for x,y in zip(a,b)])
        self.renderer.AddActor(actor);self.renderer.AddViewProp(label)
        self._previous.append((self.last_measurement,self._display_origin,line,actor,label))

    def set_exaggeration(self, value):
        """Keep a complete metric measurement, but discard a half-finished pick."""
        if isinstance(value,bool) or not np.isfinite(value) or value<=0:
            raise SceneError('Invalid vertical display scale.')
        incomplete=self.first is not None
        self.first=None
        def update(result,origin,line,label=None):
            def display(point):
                x,y,z=point
                return (x,y,origin+(z-origin)*float(value))
            a,b=display(result.start_m),display(result.end_m)
            line.SetPoint1(*a);line.SetPoint2(*b);line.Update()
            if label is not None:label.SetPosition(*[x/2+y/2 for x,y in zip(a,b)])
        for result,origin,line,_,label in self._previous:update(result,origin,line,label)
        result=self.last_measurement
        if result is not None:
            update(result,self._display_origin,self.line)
        if incomplete:self.message('Unfinished measurement cancelled after vertical scale changed.')

    def _click(self, caller, event):
        if not self.enabled:return
        x,y=self.interactor.GetEventPosition()
        if not self.picker.Pick(x,y,0,self.renderer):
            self.message('No measurable 3D surface at this position.');return
        actor=self.picker.GetActor()
        frame=self.frame_for(actor)
        if not isinstance(frame,dict) or not frame.get('frame_id'):
            self.message('The selected layer has no verified measurement reference.');return
        point=tuple(float(v) for v in self.picker.GetPickPosition())
        if len(point)!=3 or not np.isfinite(point).all():
            self.message('Invalid 3D position.');return
        if self.first is None:
            self.first=(point,dict(frame));self.message('Select the second point in the same reference.');return
        start,first_frame=self.first
        keys=('frame_id','vertical_reference','vertical_exaggeration','vertical_origin_m')
        if any(first_frame.get(k)!=frame.get(k) for k in keys):
            self.message('Points use different references or display scales; select a matching second point.');return
        first_source=first_frame.get('provenance');second_source=frame.get('provenance')
        if any(not isinstance(value,str) or not value.strip() or value.strip().casefold() in ('unknown','unassigned','none')
               for value in (first_source,second_source)):
            self.message('Both endpoints require documented provenance.');return
        provenance=(first_source if first_source==second_source else
                    'Endpoint A: '+first_source+'; Endpoint B: '+second_source)
        try:
            result=measure_points(start,point,vertical_reference=frame.get('vertical_reference'),
                provenance=provenance,vertical_exaggeration=frame.get('vertical_exaggeration',1.),
                vertical_origin_m=frame.get('vertical_origin_m',0.),display_coordinates=True)
        except SceneError as exc:
            self.message(str(exc));return
        if len(self._previous)>=199:
            self.first=None;self.message('Measurement limit reached; clear measurements to continue.');return
        self._save_previous()
        self.first=None;self.last_measurement=result;self._display_origin=float(frame.get('vertical_origin_m',0.))
        self.line.SetPoint1(*start);self.line.SetPoint2(*point);self.line.Update()
        text=f'{result.distance_m:.2f} m  |  horizontal {result.horizontal_m:.2f} m  |  ΔZ {result.vertical_m:.2f} m'
        self.label.SetInput(text);self.actor.SetVisibility(True);self.label.SetVisibility(True)
        self.message(text+' — '+result.provenance)
        self.interactor.GetRenderWindow().Render()

    def close(self):
        self.interactor.RemoveObserver(self.observer)
        self.clear(scene_changed=False)
        self.renderer.RemoveActor(self.actor);self.renderer.RemoveViewProp(self.label)
        self.enabled=False;self.first=None
