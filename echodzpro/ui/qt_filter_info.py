"""Interactive reference on a synthetic grid. No project or processing history."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import (QDialog,QComboBox,QLabel,QPushButton,QWidget,QHBoxLayout,
                               QVBoxLayout,QFormLayout,QScrollArea,QSpinBox,QCheckBox,QDialogButtonBox)
from echodzpro.filter_examples import CHOICES,Op,example,settings,radar,migration
from echodzpro.filter_guide import GUIDE,explain


def info_button(buttons,op,read,fs=None):
    if op not in CHOICES:
        return
    button = buttons.addButton("Info",QDialogButtonBox.HelpRole)
    button.setObjectName("filterInfo")
    button.setToolTip("Explore a synthetic example without changing your layer")
    def open_info():
        try: initial=read()
        except (ValueError,TypeError): initial=None
        show_info(buttons.window(),op,initial,fs)
    button.clicked.connect(open_info)


def show_info(parent,op=Op.FFT_BP,values=None,fs=None):
    dialog = FilterInfo(parent,op,values,fs)
    try:dialog.exec()
    finally:dialog.deleteLater()


class FilterInfo(QDialog):
    def __init__(self,parent=None,op=Op.FFT_BP,values=None,fs=None):
        super().__init__(parent)
        self.setWindowTitle("Filter Info")
        self.setObjectName("filterInfoDialog")
        self.resize(1090,710)
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.draw)
        self.finished.connect(lambda *_:self.timer.stop())
        outer=QVBoxLayout(self)
        top=QHBoxLayout()
        self.choice=QComboBox()
        self.choice.addItems(sorted(str(o) for o in CHOICES))
        self.choice.setCurrentText(str(op))
        top.addWidget(self.choice)
        top.addWidget(QLabel("Synthetic example   /   Changes stay in this window"),1)
        reset=QPushButton("Reset example")
        reset.clicked.connect(lambda:self.configure())
        top.addWidget(reset)
        close=QPushButton("Close")
        close.clicked.connect(self.accept)
        top.addWidget(close)
        for b in (reset,close):b.setAutoDefault(False)
        outer.addLayout(top)
        middle=QHBoxLayout()
        outer.addLayout(middle,1)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setMinimumWidth(330)
        self.scroll.setMaximumWidth(400)
        middle.addWidget(self.scroll)
        right=QVBoxLayout()
        middle.addLayout(right,1)
        self.graph=pg.GraphicsLayoutWidget()
        self.graph.setBackground("#102038")
        right.addWidget(self.graph,1)
        self.images=[]
        self.cursors=[]
        self.panels=[]
        for col,title in enumerate(("Before","After")):
            plot=self.graph.addPlot(row=0,col=col,title=title)
            plot.invertY()
            plot.setLabel("bottom","Trace position")
            image=pg.ImageItem(axisOrder="row-major")
            plot.addItem(image)
            line=pg.InfiniteLine(angle=90,pen=pg.mkPen("#1bdfbd",width=1.5),movable=True,bounds=(.5,24.5))
            line.setZValue(10)
            line.sigPositionChangeFinished.connect(lambda obj:self.trace.setValue(int(obj.value())))
            plot.addItem(line,ignoreBounds=True)
            self.cursors.append(line)
            self.images.append(image)
            self.panels.append(plot)
        for axis in ("X","Y"):
            getattr(self.panels[1],"set"+axis+"Link")(self.panels[0])
        self.lines=[]
        self.plots=[]
        for row in (1,2):
            plot=self.graph.addPlot(row=row,col=0,colspan=2)
            plot.showGrid(x=True,y=True,alpha=.2)
            self.plots.append(plot)
            self.lines.append([plot.plot(pen=pg.mkPen(color,width=1.5),connect="finite")
                               for color in ("#73d4ff","#ffc46b")])
        self.response=self.plots[1].plot(pen=pg.mkPen("#38dfbd",width=1.8))
        self.plots[0].setLabel("left","Amplitude")
        self.plots[1].setLabel("left","Magnitude")
        controls=QHBoxLayout()
        controls.addWidget(QLabel("Trace"))
        self.trace=QSpinBox()
        self.trace.setRange(0,24)
        self.trace.setValue(12)
        self.trace.valueChanged.connect(self.draw_lines)
        controls.addWidget(self.trace)
        controls.addWidget(QLabel("Blue = input    Gold = output"),1)
        self.difference=QCheckBox("Show output − input")
        self.difference.toggled.connect(self.draw)
        controls.addWidget(self.difference)
        right.addLayout(controls)
        self.status=QLabel()
        self.status.setWordWrap(True)
        right.addWidget(self.status)
        self.choice.currentTextChanged.connect(lambda *_:self.configure())
        self.configure(values,fs)

    def configure(self,values=None,fs=None):
        from .qt_filter_form import CompactNumber
        self.timer.stop()
        self.op=self.choice.currentText()
        self.fs=fs
        self.readers=[]
        labels,defaults=settings(self.op)
        if values is None or len(values)!=len(labels):values=defaults
        card=QWidget()
        layout=QVBoxLayout(card)
        def text(s):
            label=QLabel(s)
            label.setWordWrap(True)
            label.setTextInteractionFlags(Qt.TextSelectableByMouse)
            layout.addWidget(label)
        text("<b>How it works</b>")
        text(GUIDE[self.op])
        text("<b>Try the parameters</b>" if labels else "This filter has no adjustable parameters.")
        combos={"Transition":("linear","exponential","cosine"),"Model":("Zero offset","Absolute time","Relative to direct arrival"),
                "Anti-alias":("Off","On"),"Destination bottom horizon":("Shallow","Deep"),
                "Lower horizon":("Deep","Deeper")}
        for label,v in zip(labels,values):
            form=QFormLayout()
            form.setRowWrapPolicy(QFormLayout.WrapLongRows)
            layout.addLayout(form)
            if label in combos:
                field=QComboBox()
                for i,display in enumerate(combos[label]):
                    data = display if label=="Transition" else i+1 if label=="Destination bottom horizon" else i+2 if label=="Lower horizon" else i
                    field.addItem(display,data)
                field.setCurrentIndex(max(0,field.findData(v)))
                self.readers.append(field.currentData)
                field.currentIndexChanged.connect(self.schedule)
            else:
                field=CompactNumber()
                integer=label.startswith(("Order","Odd","Trace position","Neighbours","Maximum gap","Window (traces)","Edge (traces)"))
                field.setDecimals(0 if integer else 6)
                field.setRange(-1e6,1e6)
                field.setSingleStep(2 if label.startswith("Odd") else .05 if label.startswith("Minimum correlation") or label=="Minimum signed correlation" else 1 if integer or abs(v)>=1 else .05)
                field.setValue(v)
                self.readers.append(field.value)
                field.valueChanged.connect(self.schedule)
            if self.op==Op.EXPERIMENTAL and label in migration.FIELDS[3:7]:
                field.setEnabled(False)
            field.setAccessibleName(label)
            form.addRow(label,field)
            text(explain(self.op,label))
        text("<b>Reading the plots</b>")
        text("The sections share a colour scale. Drag the green line to compare another trace. Dark gaps are missing samples. Compare the selected trace and its Fourier magnitude below. Reset restores the teaching example.")
        layout.addStretch()
        self.scroll.setWidget(card)
        self.draw()

    def schedule(self,*args):
        self.timer.start()

    def draw(self):
        try:
            args=tuple(read() for read in self.readers)
            a,b,rate=example(self.op,args,self.fs)
            if not np.isfinite(b).any():raise ValueError("All samples were masked. Reduce the threshold or change the example.")
        except (ValueError,IndexError,ArithmeticError,RuntimeError) as exc:
            self.graph.hide()
            self.status.setText(f"Example unavailable. {exc}")
            self.data=None
            return
        self.graph.show()
        self.data=(a,b,rate)
        self.args=args
        diff=self.difference.isChecked()
        result=b-a if diff else b
        self.panels[1].setTitle("Output − input" if diff else "After")
        limit=max(float(np.nanpercentile(np.abs(x),99.5)) for x in (a,result)) or 1.
        for panel,image,x in zip(self.panels,self.images,(a,result)):
            image.setImage(x,autoLevels=False,levels=(-limit,limit))
            panel.setLabel("left","Sample")
            panel.autoRange()
        if self.op in migration.PARAMS:
            self.panels[0].setYRange(0,230,padding=0)
        self.status.setText(f"1024 samples × 25 traces   |   {rate:g} Hz   |   {np.count_nonzero(~np.isfinite(b))} missing output samples")
        self.draw_lines()

    def draw_lines(self,*args):
        if self.data is None:return
        a,b,rate=self.data
        j=self.trace.value()
        for line in self.cursors:line.setValue(j+.5)
        ground=self.op in radar.PARAMS
        self.plots[0].setLabel("bottom","Time (ns)" if ground else "Time (ms)")
        self.plots[1].setLabel("bottom","Frequency (MHz)" if ground else "Frequency (Hz)")
        complete=True
        for k,x in enumerate((a[:,j],b[:,j])):
            self.lines[0][k].setData(np.arange(len(x))*(1e9 if ground else 1000)/rate,x)
            if np.isfinite(x).all():
                self.lines[1][k].setData(np.fft.rfftfreq(len(x),1/rate)/(1e6 if ground else 1),abs(np.fft.rfft(x))/len(x))
            else:
                self.lines[1][k].clear()
                complete=False
        self.response.clear()
        title = "" if complete else "Spectrum omitted for incomplete traces"
        if self.op in (Op.FFT_BP,Op.FFT_HP,Op.FFT_LP,Op.BUTTER_BP,Op.BUTTER_LP,Op.BUTTER_HP,
                       Op.NOTCH,Op.RADAR_BAND,Op.RADAR_BUTTER):
            from echodzpro import filters1d
            freq=np.linspace(0,rate/(2e6 if ground else 2),8193)
            weight=(radar.spectral_weight(self.op,self.args,freq) if ground else
                    filters1d.spectral_weight(self.op,self.args,freq,rate/2))
            scale=max(np.max(np.abs(np.fft.rfft(x[:,j])))/len(x) for x in (a,b))
            self.response.setData(freq,weight*scale)
            title="Green = filter gain scaled to the largest spectral peak"
        self.plots[1].setTitle(title)
        for plot in self.plots:plot.autoRange()
