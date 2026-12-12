"""Non-modal measurement interaction, one temporary result per active profile."""
import pyqtgraph as pg
from PySide6.QtCore import Qt
from echodzpro.measurements import endpoint,measure_ab,point_depth,shadow_height
from .viewer import native_value

class MeasurementTool:
    def __init__(self,plot):
        self.plot=plot
        self.source_crs=None
        self.mode=None
        self.points=[]
        self.native_profile=None
        self.result=None
        self.line=pg.PlotDataItem(pen=pg.mkPen("#00e0e0",width=2),symbol="o",symbolBrush="#00e0e0")
        self.text=pg.TextItem(color="#ffffff",fill=pg.mkBrush("#174950"),anchor=(0,1))
        self.guide=pg.InfiniteLine(angle=0,pen=pg.mkPen("#00e0e0",style=Qt.PenStyle.DotLine))
        for item in (self.line,self.text,self.guide):
            plot.addItem(item,ignoreBounds=True)
            item.setZValue(30); item.hide()
        plot.scene().sigMouseClicked.connect(self.click)

    def say(self,s):
        if self.plot.measure_notice is not None: self.plot.measure_notice(s)

    def clear(self):
        self.mode=None; self.points=[]; self.result=None; self.native_profile=None
        for item in (self.line,self.text,self.guide): item.hide()
        self.plot.unsetCursor()

    def start(self,mode):
        if self.plot.annotation_tool:self.plot.annotation_tool.clear()
        self.plot.picking_tool.clear()
        self.clear()
        if self.plot.profile is None: return
        self.mode=mode
        self.plot.setFocus()
        self.plot.setCursor(Qt.CursorShape.CrossCursor)
        self.say({"ab":"Select A and B; Esc cancels.",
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
            t=ta.origin+j*ta.step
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
            self.line.setData([q[1] for q in self.points],[q[2] for q in self.points]); self.line.show()
            label=f"{result.kind}: {result.value_m:.2f} m"
            self.text.setText(label); self.text.setPos(px,py); self.text.show()
            self.guide.hide(); self.mode=None; self.result=result; self.plot.unsetCursor()
            self.say(label+" | "+result.method)
            return result
        except (ValueError,TypeError,IndexError) as e:
            self.say(str(e)+" | Retry or Esc.")
            return None

    def _select_seismic(self,p,g,j,i):
        from .seismic_display import seismic_measure
        if self.mode=="shadow":raise ValueError("Shadow height is a SideVu tool.")
        a=(j,i)
        px=g.x.origin+j*g.x.step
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
        self.line.setData([q[1] for q in self.points],[q[2] for q in self.points]);self.line.show()
        label=f"{result.kind}: {result.value_m:.2f} m"
        self.text.setText(label);self.text.setPos(px,py);self.text.show()
        self.guide.hide();self.mode=None;self.result=result;self.plot.unsetCursor()
        self.say(label+" | "+result.method)
        return result
