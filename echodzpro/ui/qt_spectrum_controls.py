"""Bounded spectrum navigation and lossless numerical export."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape
import math
import numpy as np
from PySide6.QtCore import QObject, QEvent, Qt, QPointF
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox, QPushButton, QToolButton
from .icons import tool_icon
from .qt_overwrite import confirm_outputs, publish_outputs
from echodzpro.readers.io import CancellationToken


def write_xlsx(path, result, metadata):
    """Write numeric PSD as OOXML; units and assumptions are explicit."""
    rows=[]
    def text_cell(ref, value):
        return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(str(value))}</t></is></c>'
    header=[f'Frequency ({result.unit})','Power spectral density (source units²/Hz)']
    rows.append(f'<row r="1">{text_cell("A1",header[0])}{text_cell("B1",header[1])}</row>')
    for i,(f,p) in enumerate(zip(result.frequency,result.power,strict=True),2):
        if not np.isfinite([f,p]).all() or f<0 or p<0: raise ValueError('Invalid spectrum values.')
        rows.append(f'<row r="{i}"><c r="A{i}"><v>{float(f):.17g}</v></c><c r="B{i}"><v>{float(p):.17g}</v></c></row>')
    for key,value in metadata.items():
        i=len(rows)+1; rows.append(f'<row r="{i}">{text_cell("D"+str(i),key)}{text_cell("E"+str(i),value)}</row>')
    sheet='<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+''.join(rows)+'</sheetData></worksheet>'
    files={
      '[Content_Types].xml':'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
      '_rels/.rels':'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
      'xl/workbook.xml':'<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Spectrum" sheetId="1" r:id="rId1"/></sheets></workbook>',
      'xl/_rels/workbook.xml.rels':'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
      'xl/worksheets/sheet1.xml':sheet,
    }
    with ZipFile(path,'w',ZIP_DEFLATED) as z:
        for name,content in files.items():z.writestr(name,content)


class SpectrumControls(QObject):
    def __init__(self,dialog,layout):
        super().__init__(dialog); self.dialog=dialog; self.graph=dialog.graph; self.result=None; self.result_stack=None
        self.graph.getViewBox().setLimits(xMin=0,yMin=0)
        self.viewport=self.graph.viewport(); self.viewport.installEventFilter(self)
        row=QHBoxLayout()
        for key,title,axis,factor in [('stretch_h','Stretch horizontal',0,.8),('shrink_h','Contract horizontal',0,1.25),('stretch_v','Stretch vertical',1,.8),('shrink_v','Contract vertical',1,1.25)]:
            b=QToolButton(); b.setIcon(tool_icon(key)); b.setToolTip(title); b.clicked.connect(lambda _,a=axis,f=factor:self.zoom(a,f)); row.addWidget(b)
        self.reset=QPushButton('Fit'); self.reset.clicked.connect(self.fit); row.addWidget(self.reset)
        row.addStretch(1); self.export=QPushButton('Export...'); self.export.setEnabled(False); self.export.clicked.connect(self.export_result); row.addWidget(self.export)
        layout.addLayout(row)
        dialog.log_scale.toggled.connect(self.set_log)

    def update_result(self,result):
        self.result=result; self.export.setEnabled(result is not None)
        self._set_bounds(fit=True)

    def _set_bounds(self,fit=False):
        if self.result is None:return
        f=np.asarray(self.result.frequency); p=np.asarray(self.result.power)
        good=p[np.isfinite(p)&(p>0)]
        xmax=float(np.max(f)) if f.size else 0.
        if xmax<=0:return
        log=self.dialog.log_scale.isChecked()
        if log:
            if good.size: ymin=math.log10(float(np.min(good))); ymax=math.log10(float(np.max(good)))
            else:ymin,ymax=-12.,0.
            if ymin==ymax:ymin-=1
        else:
            ymin=0.; ymax=float(np.max(good)) if good.size else 1.
        vb=self.graph.getViewBox(); vb.setLimits(xMin=0,xMax=xmax,yMin=ymin,yMax=ymax)
        if fit:vb.setRange(xRange=(0,xmax),yRange=(ymin,ymax),padding=0,disableAutoRange=True)

    def set_log(self,checked):
        self.graph.setLogMode(x=False,y=checked)
        self._set_bounds(fit=True)

    def fit(self):self._set_bounds(fit=True)

    def zoom(self,axis,factor,center=None):
        if self.result is None:return
        vb=self.graph.getViewBox(); point=center if center is not None else QPointF(*[(v[0]+v[1])/2 for v in vb.viewRange()])
        vb.scaleBy((factor,1.) if axis==0 else (1.,factor),center=point)

    def eventFilter(self,watched,event):
        if event.type()==QEvent.Type.Wheel and watched is self.viewport:
            mods=event.modifiers()
            if mods in (Qt.KeyboardModifier.ControlModifier,Qt.KeyboardModifier.ShiftModifier):
                delta=event.angleDelta(); ticks=(delta.y() or delta.x())/120
                if not ticks:
                    d=event.pixelDelta();ticks=(d.y() or d.x())/120
                if ticks:
                    vb=self.graph.getViewBox(); point=vb.mapSceneToView(self.graph.mapToScene(event.position().toPoint()))
                    self.zoom(0 if mods==Qt.KeyboardModifier.ControlModifier else 1,1.25**(-float(np.clip(ticks,-20,20))),point)
                event.accept();return True
        return super().eventFilter(watched,event)

    def export_result(self):
        if self.result is None:return
        entry=self.dialog.window.session.active
        if entry is None or entry.profile is not self.dialog.profile:
            QMessageBox.warning(self.dialog,'Export spectrum','The active profile changed. Calculate again before exporting.');return
        if self.dialog.last_result is not self.result or (self.result_stack is not None and entry.processing is not self.result_stack):
            QMessageBox.warning(self.dialog,'Export spectrum','The selection or processing changed. Calculate again before exporting.');return
        path,selected=QFileDialog.getSaveFileName(self.dialog,'Export spectrum',str(entry.path.with_name(entry.path.stem+'_spectrum')), 'PNG image (*.png);;Excel workbook (*.xlsx)',options=QFileDialog.Option.DontConfirmOverwrite)
        if not path:return
        suffix='.xlsx' if 'xlsx' in selected else '.png'
        dest=Path(path)
        if not dest.suffix:dest=dest.with_suffix(suffix)
        if dest.suffix.lower()!=suffix:
            QMessageBox.warning(self.dialog,'Export spectrum','The extension does not match the selected format.');return
        try:
            sources=[e.path for e in self.dialog.window.session.entries]
            state=confirm_outputs(self.dialog,[dest],sources)
            if state is None:return
            with TemporaryDirectory(prefix='.echodz_spectrum_',dir=dest.parent) as temp:
                staged=Path(temp)/('spectrum'+suffix)
                if suffix=='.png':
                    from pyqtgraph.exporters import ImageExporter
                    exporter=ImageExporter(self.graph.plotItem); exporter.parameters()['width']=max(1800,self.graph.width())
                    exporter.export(str(staged))
                else:
                    r=self.result
                    metadata={'Source file':entry.path.name,'Frequency axis unit':r.unit,'PSD unit':'source units²/Hz', 'Windows':r.windows,'Rejected windows':r.rejected,'Traces':r.traces,'Samples per window':r.nfft,'Method':'Welch; Hann; 50% overlap; mean removed'}
                    metadata.update(self.dialog.last_context or {})
                    write_xlsx(staged,r,metadata)
                publish_outputs([(staged,dest)],state,temp,CancellationToken())
            self.dialog.info.setText(f'Exported: {dest.name}')
        except (OSError,ValueError,RuntimeError) as exc:QMessageBox.warning(self.dialog,'Export spectrum',str(exc))
