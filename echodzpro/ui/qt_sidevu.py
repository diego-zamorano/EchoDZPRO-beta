"""Separate bounded paired overview, without creating a combined scientific profile."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import QRectF
from PySide6.QtWidgets import QDialog,QVBoxLayout,QLabel,QDialogButtonBox
from .sidevu import paired_preview
from .viewer import levels
from .palettes import palette

class SideVuOverview(QDialog):
    def __init__(self,port,starboard,parent=None,*,palette_name="Grayscale",inverse=False):
        super().__init__(parent)
        count,frames=paired_preview(port,starboard)
        self.setWindowTitle("SideVu — paired overview")
        self.resize(950,700)
        layout=QVBoxLayout(self)
        notice=QLabel(f"Unique exact timestamp pairs: {count:,} | Port excluded: {port.shape[1]-count:,} | "
                      f"Starboard excluded: {starboard.shape[1]-count:,}\\n"
                      "Unpaired/ambiguous pings remain in individual channels. 3-byte layout: provisional legacy 16-bit view. "
                      "Cyan: recorded bottom, not picking. Along-track axis: paired order, not distance.")
        notice.setWordWrap(True); layout.addWidget(notice)
        plot=pg.PlotWidget(background="k");layout.addWidget(plot)
        plot.setLabel("bottom","Signed slant range (m)")
        plot.setLabel("left","Matched pair order")
        plot.getViewBox().invertY(False)
        lo=min(levels(data)[0] for data,_,_ in frames)
        hi=max(levels(data)[1] for data,_,_ in frames)
        for k,(data,(left,right),bottom) in enumerate(frames):
            # Retain metric pixel edges; at nadir a half-cell can overlap.
            if right<=left:continue
            item=pg.ImageItem(axisOrder="row-major")
            item.setImage(data,autoLevels=False,levels=(lo,hi))
            item.setLookupTable(palette(palette_name,inverse))
            plot.addItem(item);item.setRect(QRectF(left,-.5,right-left,count))
            y=(np.arange(len(bottom))+.5)*count/len(bottom)-.5
            plot.plot(bottom,y,pen=pg.mkPen("#00cbd4",width=1),connect="finite")
        plot.addItem(pg.InfiniteLine(pos=0,angle=90,pen=pg.mkPen("#bfc5cc")))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject);layout.addWidget(buttons)
