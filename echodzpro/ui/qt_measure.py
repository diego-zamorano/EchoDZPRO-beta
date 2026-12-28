"""Non-modal measurement interaction with session-local A–B measurements."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from echodzpro.measurements import endpoint,measure_ab,point_depth,shadow_height
from .viewer import native_value


def _segment_in_rect(a,b,rect):
    """Whether a segment intersects an axis-aligned visible rectangle."""
    (xmin,xmax),(ymin,ymax)=rect
    dx,dy=b[0]-a[0],b[1]-a[1]
    lo,hi=0.,1.
    for p,q in ((-dx,a[0]-xmin),(dx,xmax-a[0]),(-dy,a[1]-ymin),(dy,ymax-a[1])):
        if p==0:
            if q<0:return False
        elif p<0:lo=max(lo,q/p)
        else:hi=min(hi,q/p)
        if lo>hi:return False
    return True


class MeasurementTool:
    def __init__(self,plot):
        self.plot=plot
        self._source_crs=None
        self.mode=None
        self.mode_changed = lambda: None
        self.record_change = lambda label, undo, redo: None
        self.points=[]
        self.native_profile=None
        self.result=None
        self.line=pg.PlotDataItem(pen=pg.mkPen("#00e0e0",width=2),symbol="o",symbolBrush="#00e0e0")
        self.text=pg.TextItem(color="#ffffff",fill=pg.mkBrush("#174950"),anchor=(.5,.5))
        self.guide=pg.InfiniteLine(angle=0,pen=pg.mkPen("#00e0e0",style=Qt.PenStyle.DotLine))
        for item in (self.line,self.text,self.guide):
            plot.addItem(item,ignoreBounds=True)
            item.setZValue(30); item.hide()
        plot.scene().sigMouseClicked.connect(self.click)
        self.completed={}
        self.dragging=None
        self.hovering=False
        plot.viewport().setMouseTracking(True)
        plot.getViewBox().sigRangeChanged.connect(self._place_labels)

    def _key(self):
        if self.plot.profile is None:return None
        pair=self.plot.pair
        return (self.plot.profile.source, None if pair is None else pair.starboard.source)

    @property
    def source_crs(self):return self._source_crs

    @source_crs.setter
    def source_crs(self,value):
        if value != self._source_crs:
            self._source_crs=value
            if hasattr(self,'completed'):self.recalculate()

    def _current(self):
        return self.completed.get(self._key(),[])

    def _place_labels(self,*_):
        box=self.plot.getViewBox()
        if self.plot.display_geometry is None:return
        (xmin,xmax),(ymin,ymax)=box.viewRange()
        dx,dy=map(abs,box.viewPixelSize())
        for record in self._current():
            xy=[self.plot.displayed_annotation(point[1:]) for point in record['points']]
            if not np.isfinite(xy).all():
                record['line'].hide();record['text'].hide();continue
            record['line'].setData(*zip(*xy));record['line'].show()
            label=record['text']
            if not _segment_in_rect(xy[0],xy[1],((xmin,xmax),(ymin,ymax))):
                label.hide();continue
            label.show()
            bounds=label.textItem.boundingRect()
            padx=min((xmax-xmin)/2,dx*(bounds.width()/2+5))
            pady=min((ymax-ymin)/2,dy*(bounds.height()/2+5))
            x=np.clip((xy[0][0]+xy[1][0])/2,xmin+padx,xmax-padx)
            y=np.clip((xy[0][1]+xy[1][1])/2,ymin+pady,ymax-pady)
            label.setPos(float(x),float(y))

    def sync_completed(self):
        active=self._key()
        for key,records in self.completed.items():
            if key != active:
                for record in records:record['line'].hide();record['text'].hide()
        self._place_labels()

    def clear_session(self):
        for records in self.completed.values():
            for record in records:
                for item in (record['line'],record['text']):self.plot.removeItem(item)
        self.completed.clear()

    def recalculate(self):
        """Refresh values when distance, depth model or source CRS changes."""
        for record in self._current():
            p=record['profile'];a,b=(point[0] for point in record['points'])
            try:
                if str(p.modality)=='Seismics':
                    from .seismic_display import seismic_measure
                    result=seismic_measure(p,self.plot.seismic_display,a,b,
                        bottom=self.plot._reference_bottom,distance=self.plot._distance,vertical_fallback=True)
                else:
                    result=measure_ab(p,a,b,source_crs=self.source_crs)
                record['result']=result
                record['text'].setText(f'{result.value_m:.1f} m')
            except (ValueError,TypeError,IndexError):
                record['result']=None
                record['text'].setText('A–B unavailable')
        self._place_labels()

    def _keep_ab(self,p,result):
        line=pg.PlotDataItem(pen=pg.mkPen('#00e0e0',width=2),symbol='o',symbolBrush='#00e0e0')
        text=pg.TextItem(color='#ffffff',fill=pg.mkBrush('#174950'),anchor=(.5,.5))
        text.setText(f'{result.value_m:.1f} m')
        for item in (line,text):self.plot.addItem(item,ignoreBounds=True);item.setZValue(30)
        points=[(point[0],*self.plot.canonical_annotation(point[1:])) for point in self.points]
        key=self._key()
        records=self.completed.setdefault(key,[])
        record=dict(profile=p,points=points,result=result,line=line,text=text)
        index=len(records)
        records.append(record)
        self.record_change('Add A–B measurement',
            lambda:self._set_record_present(key,record,index,False),
            lambda:self._set_record_present(key,record,index,True))
        self.points=[];self.native_profile=None;self.line.hide();self.text.hide();self.guide.hide()
        self.result=result
        self._place_labels()

    def _set_record_present(self,key,record,index,present):
        records=self.completed.setdefault(key,[])
        existing=next((i for i,item in enumerate(records) if item is record),None)
        if present and existing is None:
            records.insert(min(index,len(records)),record)
            for item in (record['line'],record['text']):
                self.plot.addItem(item,ignoreBounds=True);item.setZValue(30);item.hide()
        elif not present and existing is not None:
            records.pop(existing)
            for item in (record['line'],record['text']):item.hide();self.plot.removeItem(item)
        self.sync_completed()

    def erase_at(self,x,y):
        """Erase an A–B line close to a cursor point, using pixel distances."""
        dx,dy=map(abs,self.plot.getViewBox().viewPixelSize())
        if dx<=0 or dy<=0:return False
        cursor=np.array((x/dx,y/dy))
        for record in reversed(self._current()):
            points=np.array([self.plot.displayed_annotation(point[1:]) for point in record['points']])
            if not np.isfinite(points).all():continue
            a,b=points/np.array((dx,dy)); segment=b-a
            denominator=float(segment@segment)
            factor=0. if denominator==0 else float(np.clip((cursor-a)@segment/denominator,0,1))
            if np.linalg.norm(cursor-(a+factor*segment))<=9:
                key=self._key()
                index=next(i for i,item in enumerate(self._current()) if item is record)
                self._set_record_present(key,record,index,False)
                self.record_change('Erase A–B measurement',
                    lambda:self._set_record_present(key,record,index,True),
                    lambda:self._set_record_present(key,record,index,False))
                self.say('A–B measurement erased.')
                return True
        return False

    def say(self,s):
        if self.plot.measure_notice is not None: self.plot.measure_notice(s)

    def clear(self):
        self.mode=None; self.points=[]; self.result=None; self.native_profile=None
        if self.dragging is not None:self.plot.viewport().unsetCursor()
        self.dragging=None
        if self.hovering:self.plot.viewport().unsetCursor();self.hovering=False
        for item in (self.line,self.text,self.guide): item.hide()
        self.plot.unsetCursor()
        self.mode_changed()

    def _drag_hit(self, event):
        box=self.plot.getViewBox()
        scene=self.plot.mapToScene(event.position().toPoint())
        if not box.sceneBoundingRect().contains(scene):return None
        point=box.mapSceneToView(scene)
        dx,dy=map(abs,box.viewPixelSize())
        if dx<=0 or dy<=0:return None
        best=None
        for record in self._current():
            for i,p in enumerate(record['points']):
                x,y=self.plot.displayed_annotation(p[1:])
                distance=np.hypot((point.x()-x)/dx,(point.y()-y)/dy)
                if np.isfinite(distance) and distance<=10 and (best is None or distance<best[0]):
                    best=(distance,record,i)
        return best

    def begin_drag(self,event):
        if event.button()!=Qt.MouseButton.LeftButton or self.points:return False
        if self.plot.picking_tool.mode is not None:return False
        hit=self._drag_hit(event)
        if hit is None:return False
        self.dragging=(hit[1],hit[2])
        self._drag_before=(list(hit[1]['points']),hit[1]['result'])
        self.plot.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
        return True

    def hover(self,event):
        if (self.dragging is not None or self.plot.picking_tool.mode is not None or
                (self.plot.annotation_tool and self.plot.annotation_tool.mode is not None)):
            if self.hovering:self.plot.viewport().unsetCursor();self.hovering=False
            return
        hit=self._drag_hit(event) is not None
        if hit != self.hovering:
            self.hovering=hit
            if hit:self.plot.viewport().setCursor(Qt.CursorShape.SizeAllCursor)
            else:self.plot.viewport().unsetCursor()

    def move_drag(self,event):
        if self.dragging is None:return False
        box=self.plot.getViewBox()
        scene=self.plot.mapToScene(event.position().toPoint())
        if not box.sceneBoundingRect().contains(scene):return True
        v=box.mapSceneToView(scene)
        record,index=self.dragging
        p,g=self.plot.profile,self.plot.display_geometry
        try:
            if self.plot.pair is not None:
                hit=self.plot.pair.point(v.x(),v.y())
                if hit is None or hit[0] is not record['profile']:return True
                p=hit[0];native=hit[1:]
            else:
                native=native_value(p,g,v.x(),v.y())
                if native is None or p is not record['profile']:return True
            j,i,_,_=native
            if str(p.modality)=='Seismics':
                value=(j,i);px=float(g.x.coordinate(j));py=g.y.origin+i*g.y.step
            else:
                value=endpoint(p,j,i)
                sa,ta=(g.x,g.y) if g.side else (g.y,g.x)
                scale={'m':1.,'km':1000.,'ft':.3048}
                unit=sa.label.rsplit('(',1)[-1].rstrip(')')
                r=value.range_m/scale.get(unit,1.);t=float(ta.coordinate(j))
                px,py=((-r if g.port else r),t) if g.side else (t,r)
                if self.plot.pair is not None:
                    px,py=(-value.range_m if p is self.plot.pair.port else value.range_m),self.plot.pair.row_for(p,j)
            point=(value,*self.plot.canonical_annotation((px,py)))
            points=list(record['points']);points[index]=point
            if str(p.modality)=='Seismics':
                from .seismic_display import seismic_measure
                result=seismic_measure(p,self.plot.seismic_display,points[0][0],points[1][0],
                    bottom=self.plot._reference_bottom,distance=self.plot._distance,vertical_fallback=True)
            else:
                result=measure_ab(p,points[0][0],points[1][0],source_crs=self.source_crs)
            record['points']=points;record['result']=result
            record['text'].setText(f'{result.value_m:.1f} m')
            self.result=result;self._place_labels()
        except (ValueError,TypeError,IndexError) as exc:
            self.say(str(exc))
        return True

    def end_drag(self,event):
        if self.dragging is None or event.button()!=Qt.MouseButton.LeftButton:return False
        self.move_drag(event)
        record=self.dragging[0]
        before=self._drag_before
        after=(list(record['points']),record['result'])
        if before[0] != after[0]:
            def apply(state):
                record['points']=list(state[0]);record['result']=state[1]
                record['text'].setText(f'{state[1].value_m:.1f} m' if state[1] is not None else 'A–B unavailable')
                self.sync_completed()
            self.record_change('Move A–B endpoint',lambda:apply(before),lambda:apply(after))
        self.dragging=None
        self.plot.viewport().unsetCursor()
        return True

    def start(self,mode):
        if self.mode == mode:
            self.clear()
            return
        if self.plot.annotation_tool:self.plot.annotation_tool.clear()
        self.plot.picking_tool.clear()
        self.clear()
        if self.plot.profile is None: return
        self.mode=mode
        self.mode_changed()
        self.plot.setFocus()
        self.plot.setCursor(Qt.CursorShape.CrossCursor)
        self.say({"ab":"Select A and B; repeat for more. A–B measurements are kept for this session.",
                  "depth":"Select a depth sample; Esc cancels.",
                  "shadow":"Select echo edge, then shadow end on same ping; Esc cancels."}[mode])

    def click(self,event):
        if self.mode is None or event.button()!=Qt.MouseButton.LeftButton: return
        vb=self.plot.getViewBox()
        if not vb.sceneBoundingRect().contains(event.scenePos()): return
        v=vb.mapSceneToView(event.scenePos())
        event.accept()
        self.select(v.x(),v.y())

    def select(self,x,y):
        if self.mode is None: return None
        p,g=self.plot.profile,self.plot.display_geometry
        if self.mode=="shadow" and self.points:
            y=self.points[0][2]  # lock to first ping as MATLAB does
        try:
            pair=self.plot.pair
            if pair is not None:
                hit=pair.point(x,y)
                if hit is None:raise ValueError("Select a valid native sample.")
                p=hit[0];native=hit[1:]
                if self.native_profile is not None and p is not self.native_profile:
                    raise ValueError("Measurement must stay on one native SideVu side.")
            else:native=native_value(p,g,x,y)
            if native is None: raise ValueError("Select a valid native sample inside the recorded range.")
            j,i,_,_=native
            if str(p.modality)=="Seismics":
                return self._select_seismic(p,g,j,i)
            a=endpoint(p,j,i)
            sa,ta=(g.x,g.y) if g.side else (g.y,g.x)
            # Display location at native sample centre; non-metric display axes
            # are disabled by the MainWindow action gate.
            unit_scale={"m":1.,"km":1000.,"ft":.3048}
            unit=sa.label.rsplit("(",1)[-1].rstrip(")")
            r=a.range_m/unit_scale.get(unit,1.)
            t=float(ta.coordinate(j))
            px,py=((-r if g.port else r),t) if g.side else (t,r)
            if pair is not None:
                px,py=(-a.range_m if p is pair.port else a.range_m),pair.row_for(p,j)
            self.native_profile=p
            if not self.points and self.mode!="depth":
                self.points=[(a,px,py)]
                self.line.setData([px],[py]); self.line.show()
                if self.mode=="shadow": self.guide.setValue(py); self.guide.show()
                self.say("Select endpoint B; Esc cancels.")
                return None
            first=self.points[0][0] if self.points else None
            result=point_depth(p,a) if self.mode=="depth" else (measure_ab(p,first,a,source_crs=self.source_crs) if self.mode=="ab" else shadow_height(p,first,a))
            self.points.append((a,px,py))
            if self.mode=='ab':
                self._keep_ab(p,result)
                self.say(f'{result.kind}: {result.value_m:.2f} m | {result.method} | Select A for another measurement.')
                return result
            self.line.setData([q[1] for q in self.points],[q[2] for q in self.points]); self.line.show()
            label=f"{result.kind}: {result.value_m:.2f} m"
            self.text.setText(label); self.text.setPos(px,py); self.text.show()
            self.guide.hide(); self.mode=None; self.result=result; self.plot.unsetCursor(); self.mode_changed()
            self.say(label+" | "+result.method)
            return result
        except (ValueError,TypeError,IndexError) as e:
            self.say(str(e)+" | Retry or Esc.")
            return None

    def _select_seismic(self,p,g,j,i):
        from .seismic_display import seismic_measure
        if self.mode=="shadow":raise ValueError("Shadow height is a SideVu tool.")
        a=(j,i)
        px=float(g.x.coordinate(j))
        py=g.y.origin+i*g.y.step
        cfg=self.plot.seismic_display
        args=dict(bottom=self.plot._reference_bottom,distance=self.plot._distance,vertical_fallback=True)
        if not self.points and self.mode=="ab":
            seismic_measure(p,cfg,a,**args)
            self.points=[(a,px,py)]
            self.line.setData([px],[py]);self.line.show()
            self.say("Select endpoint B; Esc cancels.")
            return None
        result=seismic_measure(p,cfg,a,**args) if self.mode=="depth" else seismic_measure(p,cfg,self.points[0][0],a,**args)
        self.points.append((a,px,py))
        if self.mode=='ab':
            self._keep_ab(p,result)
            self.say(f'{result.kind}: {result.value_m:.2f} m | {result.method} | Select A for another measurement.')
            return result
        self.line.setData([q[1] for q in self.points],[q[2] for q in self.points]);self.line.show()
        label=f"{result.kind}: {result.value_m:.2f} m"
        self.text.setText(label);self.text.setPos(px,py);self.text.show()
        self.guide.hide();self.mode=None;self.result=result;self.plot.unsetCursor()
        self.say(label+" | "+result.method)
        return result
