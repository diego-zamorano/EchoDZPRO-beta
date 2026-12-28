"""Interactive reference on a synthetic grid. No project or processing history."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt,QTimer,QRectF,QPointF
from PySide6.QtGui import QColor,QIcon,QPainter,QPen,QPixmap
from PySide6.QtWidgets import (QDialog,QComboBox,QLabel,QPushButton,QWidget,QHBoxLayout,
                               QVBoxLayout,QFormLayout,QScrollArea,QSpinBox,QCheckBox,QDialogButtonBox)
from echodzpro.filter_examples import CHOICES,Op,example,settings,radar,migration
from echodzpro.filter_guide import GUIDE,explain
from echodzpro import sonar_filters


class AntennaGeometry(QWidget):
    """Illustration of common-offset travel times for one ideal point target."""
    def __init__(self, read, parent=None):
        super().__init__(parent)
        self.read = read
        self.setObjectName("antennaGeometryDiagram")
        self.setMinimumHeight(205)
        self.setAccessibleName("Zero and finite antenna separation travel paths")

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.fillRect(self.rect(), QColor("#f1f6fb"))
            width = self.width()
            p.setPen(QColor("#182c42"))
            p.drawText(QRectF(0, 4, width, 20), Qt.AlignCenter, "Same target and velocity")
            try:
                velocity, separation = float(self.read[0]()), float(self.read[2]())
                valid = np.isfinite(velocity) and 0 < velocity <= .299792458 and np.isfinite(separation) and separation >= 0
            except (ValueError, TypeError, OverflowError):
                valid = False
            for index, title in enumerate(("Antennas together", "Antennas separated")):
                x = width*(.25 if index == 0 else .75)
                top, bottom = 60., 130.
                p.setPen(QColor("#182c42"))
                p.drawText(QRectF(x-width*.23, 28, width*.46, 20), Qt.AlignCenter, title)
                p.setPen(QPen(QColor("#64798c"), 2))
                p.drawLine(QPointF(x-width*.19, top), QPointF(x+width*.19, top))
                half = 0 if index == 0 else min(width*.15, (separation if valid else 1)*24)
                tx, rx, target = QPointF(x-half, top), QPointF(x+half, top), QPointF(x, bottom)
                p.setPen(QPen(QColor("#e56c26"), 2))
                p.drawLine(tx, target)
                p.setPen(QPen(QColor("#2676c9"), 2, Qt.DashLine))
                p.drawLine(target, rx)
                p.setPen(QPen(QColor("#182c42"), 1))
                p.setBrush(QColor("#e56c26")); p.drawEllipse(tx, 4, 4)
                p.setBrush(QColor("#2676c9")); p.drawEllipse(rx, 4, 4)
                p.setBrush(QColor("#1e986b")); p.drawEllipse(target, 4, 4)
                p.drawText(QRectF(x-width*.22, 140, width*.44, 18), Qt.AlignCenter,
                           "d = 0 m" if index == 0 else (f"d = {separation:g} m" if valid else "Check d and v"))
                if valid:
                    distance = 0. if index == 0 else separation
                    travel = 2*np.hypot(1., distance/2)/velocity
                    p.drawText(QRectF(x-width*.22, 158, width*.44, 18), Qt.AlignCenter, f"TWT = {travel:.2f} ns")
            p.setPen(QColor("#182c42"))
            p.drawText(QRectF(4, 182, width-8, 18), Qt.AlignCenter, "Example: target depth 1 m; orange = Tx, blue = Rx")


def bulb_icon():
    pixmap = QPixmap(32, 32)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#8c6512"), 1))
        painter.setBrush(QColor("#ffd24d"))
        painter.drawEllipse(QRectF(4.5, 2.5, 7, 8))
        painter.fillRect(QRectF(6.5, 9.5, 3, 2.5), QColor("#ffd24d"))
        painter.drawLine(6, 12, 10, 12)
        painter.drawLine(7, 14, 9, 14)
        painter.drawLine(1, 6, 2, 6)
        painter.drawLine(14, 6, 15, 6)
        painter.drawLine(8, 0, 8, 1)
    return QIcon(pixmap)


def info_button(parent,op,read,fs=None):
    if op not in CHOICES:
        return
    button = QPushButton(bulb_icon(), "Info", parent)
    button.setObjectName("filterInfo")
    button.setAutoDefault(False)
    button.setToolTip("Explore a synthetic example without changing your layer")
    def open_info():
        try: initial=read()
        except (ValueError,TypeError): initial=None
        show_info(button.window(),op,initial,fs)
    button.clicked.connect(open_info)
    return button


def filter_footer(buttons, op, read, fs=None):
    footer = QWidget()
    row = QHBoxLayout(footer)
    row.setContentsMargins(0, 0, 0, 0)
    help_button = info_button(footer, op, read, fs)
    if help_button is not None:
        row.addWidget(help_button)
    row.addStretch()
    row.addWidget(buttons)
    for role, background, border, hover in (
        (QDialogButtonBox.Apply, "#e1f2e5", "#70a67c", "#cde9d3"),
        (QDialogButtonBox.Close, "#f9e6e6", "#ba8888", "#f2d4d4"),
    ):
        buttons.button(role).setStyleSheet(
            f"QPushButton:enabled {{ color: #202020; background: {background}; "
            f"border: 1px solid {border}; border-radius: 4px; padding: 4px 12px; }} "
            f"QPushButton:hover {{ background: {hover}; }} "
            "QPushButton:focus { border: 2px solid #42618a; padding: 3px 11px; } "
            f"QPushButton:pressed {{ background: {border}; }}"
        )
    return footer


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
        def name(operation):
            if operation in radar.DISPLAY_NAMES:
                return radar.DISPLAY_NAMES[operation] + " (radar)"
            if operation in radar.SUPERSEDED:
                return str(operation) + " (legacy)"
            return str(operation)
        for operation in sorted(CHOICES, key=name):
            self.choice.addItem(name(operation), str(operation))
        self.choice.setCurrentIndex(max(0, self.choice.findData(str(op))))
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
        self.choice.currentIndexChanged.connect(lambda *_:self.configure())
        self.configure(values,fs)

    def configure(self,values=None,fs=None):
        from .qt_filter_form import CompactNumber
        self.timer.stop()
        self.op=self.choice.currentData()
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
        if self.op == Op.GPR_KIRCHHOFF:
            text("<b>Antenna separation and travel time</b>")
            text("Greater Tx–Rx separation lengthens the travel path to the same target. "
                 "This changes the migration trajectory and can affect focus. The sketch uses the "
                 "velocity and separation below, a flat surface and a target 1 m below the midpoint.")
            self.antenna_diagram = AntennaGeometry(self.readers, card)
            layout.addWidget(self.antenna_diagram)
            text("TWT = 2 / v × √(z² + (d / 2)²). This is propagation time, excluding system delay. "
                 "Confirm whether the acquisition time zero is absolute or relative to the direct arrival; "
                 "do not correct the same delay twice. Schematic geometry is not to scale.")
            text("<b>After a vertical crop</b><br>Keep the original instrument time of the first retained "
                 "sample. Cropping does not make that sample the acquisition time zero. Use the system "
                 "delay in the same time reference as the retained samples. If an external crop reset the "
                 "axis to zero without recording the offset, the original timing is unknown. This migration is for "
                 "ground GPR; airborne radar needs a separate propagation model.")
        text("<b>Try the parameters</b>" if labels else "This filter has no adjustable parameters.")
        combos={"Transition":("linear","exponential","cosine"),"Model":("Zero offset","Absolute time","Relative to direct arrival"),
                "Anti-alias":("Off","On"),"Destination bottom horizon":("Shallow","Deep"),
                "Lower horizon":("Deep","Deeper")}
        for label,v in zip(labels,values):
            form=QFormLayout()
            form.setRowWrapPolicy(QFormLayout.WrapLongRows)
            layout.addLayout(form)
            if label.startswith("Geographic EPSG"):
                from .coordinate_settings import named_crs_options
                field = QComboBox()
                field.addItem("Native metric coordinates / unassigned", 0)
                for name, code in named_crs_options("geographic", include_unassigned=False):
                    if code and code.startswith("EPSG:"):
                        field.addItem(name, int(code.split(":", 1)[1]))
                field.setCurrentIndex(max(0, field.findData(int(v))))
                self.readers.append(field.currentData)
                field.currentIndexChanged.connect(self.schedule)
            elif label in combos:
                field=QComboBox()
                for i,display in enumerate(combos[label]):
                    data = display if label=="Transition" else i+1 if label=="Destination bottom horizon" else i+2 if label=="Lower horizon" else i
                    field.addItem(display,data)
                field.setCurrentIndex(max(0,field.findData(v)))
                self.readers.append(field.currentData)
                field.currentIndexChanged.connect(self.schedule)
            else:
                field=CompactNumber()
                integer=label.startswith(("Order","Odd","Trace position","Neighbours","Maximum gap","Window (traces)","Window (samples)","Edge (traces)"))
                field.setDecimals(0 if integer else 6)
                field.setRange(-1e6,1e6)
                field.setSingleStep(2 if label.startswith("Odd") else .05 if label.startswith("Minimum correlation") or label=="Minimum signed correlation" else 1 if integer or abs(v)>=1 else .05)
                field.setValue(v)
                self.readers.append(field.value)
                field.valueChanged.connect(self.schedule)
            if self.op==Op.EXPERIMENTAL and label in migration.FIELDS[3:7]:
                field.setEnabled(False)
            field.setAccessibleName(label)
            form.addRow("Geographic coordinate system" if label.startswith("Geographic EPSG") else label,field)
            text(explain(self.op,label))
        text("<b>Reading the plots</b>")
        text("The sections share a colour scale. Drag the green line to compare another trace. Dark gaps are missing samples. Compare the selected trace and its Fourier magnitude below. Reset restores the teaching example.")
        layout.addStretch()
        self.scroll.setWidget(card)
        self.draw()

    def schedule(self,*args):
        if self.op == Op.GPR_KIRCHHOFF and hasattr(self, "antenna_diagram"):
            self.antenna_diagram.update()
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
        rate_note = "native sample units" if self.op in sonar_filters.PARAMS else f"{rate:g} Hz"
        self.status.setText(f"1024 samples × 25 traces   |   {rate_note}   |   {np.count_nonzero(~np.isfinite(b))} missing output samples")
        self.draw_lines()

    def draw_lines(self,*args):
        if self.data is None:return
        a,b,rate=self.data
        j=self.trace.value()
        for line in self.cursors:line.setValue(j+.5)
        ground=self.op in radar.PARAMS or self.op in migration.GPR_OPERATIONS
        sonar=self.op in sonar_filters.PARAMS
        self.plots[0].setLabel("bottom","Native sample" if sonar else "Time (ns)" if ground else "Time (ms)")
        self.plots[1].setLabel("bottom","Spatial frequency (cycles/sample)" if sonar else "Frequency (MHz)" if ground else "Frequency (Hz)")
        complete=True
        for k,x in enumerate((a[:,j],b[:,j])):
            self.lines[0][k].setData(np.arange(len(x)) if sonar else np.arange(len(x))*(1e9 if ground else 1000)/rate,x)
            if np.isfinite(x).all():
                self.lines[1][k].setData(np.fft.rfftfreq(len(x),1 if sonar else 1/rate)/(1e6 if ground else 1),abs(np.fft.rfft(x))/len(x))
            else:
                self.lines[1][k].clear()
                complete=False
        self.response.clear()
        title = "" if complete else "Spectrum omitted for incomplete traces"
        spectral = (Op.FFT_BP,Op.FFT_HP,Op.FFT_LP,Op.BUTTER_BP,Op.BUTTER_LP,Op.BUTTER_HP,Op.NOTCH)
        shared = radar.SHARED_FILTERS.get(self.op)
        if self.op in (*spectral,Op.RADAR_BAND,Op.RADAR_BUTTER) or (shared and shared[0] in spectral):
            from echodzpro import filters1d
            freq=np.linspace(0,rate/(2e6 if ground else 2),8193)
            if shared:
                operation, scales = shared
                values = tuple(v * s for v, s in zip(self.args, scales, strict=True))
                weight = filters1d.spectral_weight(operation, values, freq * 1e6, rate / 2)
            elif ground:
                weight = radar.spectral_weight(self.op,self.args,freq)
            else:
                weight = filters1d.spectral_weight(self.op,self.args,freq,rate/2)
            scale=max(np.max(np.abs(np.fft.rfft(x[:,j])))/len(x) for x in (a,b))
            self.response.setData(freq,weight*scale)
            title="Green = filter gain scaled to the largest spectral peak"
        self.plots[1].setTitle(title)
        for plot in self.plots:plot.autoRange()
