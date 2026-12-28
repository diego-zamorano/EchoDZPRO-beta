"""Nonmodal preview and CSV export for a sampled surface section."""
import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QFileDialog,QHBoxLayout,QLabel,QMessageBox,QPushButton,QVBoxLayout


def plot_values(section):
    x=[];y=[]
    for i in range(len(section.distance_m)):
        x.append(section.distance_m[i]);y.append(section.z_m[i])
        if i<len(section.connected) and not section.connected[i]:x.append(np.nan);y.append(np.nan)
    return np.asarray(x),np.asarray(y)


class SectionDialog(QDialog):
    def __init__(self,section,*,horizontal_reference,vertical_reference,provenance,default_name='section_3D.csv',
                 primary_name='Surface 1',comparisons=(),parent=None):
        super().__init__(parent);self.setWindowTitle('3D surface section');self.resize(850,500)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.section=section;self.horizontal_reference=horizontal_reference
        self.vertical_reference=vertical_reference;self.provenance=provenance
        self.default_name=default_name
        if len(comparisons)>1:raise ValueError('At most two surface sections can be compared.')
        self.curves=[{'section':section,'name':primary_name,'vertical_reference':vertical_reference,'provenance':provenance},*comparisons]
        layout=QVBoxLayout(self)
        references='; '.join(c['name']+': '+c['vertical_reference'] for c in self.curves)
        label=QLabel('Interpolated on existing surface faces; blank intervals are not connected. '
                     'Vertical references: '+references+'. '+('No datum conversion is performed.' if comparisons else ''))
        label.setToolTip('Horizontal reference: '+horizontal_reference+'\n'+'\n'.join(
            c['name']+': '+c['vertical_reference']+'; '+c['provenance'] for c in self.curves))
        label.setWordWrap(True);layout.addWidget(label)
        plot=pg.PlotWidget();plot.setLabel('bottom','Distance along section',units='m')
        plot.setLabel('left','Vertical coordinate',units='m');plot.showGrid(x=True,y=True,alpha=.2)
        if comparisons:plot.addLegend()
        for index,curve in enumerate(self.curves):
            x,y=plot_values(curve['section']);plot.plot(x,y,pen=pg.mkPen(('#00bcd4','#ff9f1c')[index],width=2),
                                                        connect='finite',name=curve['name'] if comparisons else None)
        layout.addWidget(plot,1);self.plot=plot
        summaries=[]
        for curve in self.curves:
            s=curve['section'];valid=int(np.count_nonzero(s.quality==1));ambiguous=int(np.count_nonzero(s.quality==2))
            summaries.append(f"{curve['name']}: {valid}/{len(s.quality)} covered, {ambiguous} ambiguous, {int(np.count_nonzero(~s.connected))} unconnected intervals")
        info=QLabel('; '.join(summaries)+'. This preview does not add measurements. CSV export requires a new filename.')
        info.setWordWrap(True);layout.addWidget(info)
        row=QHBoxLayout();save=QPushButton('Export CSV…');save.setObjectName('exportSectionCSV')
        close=QPushButton('Close');save.clicked.connect(self._save);close.clicked.connect(self.close)
        row.addWidget(save);row.addStretch();row.addWidget(close);layout.addLayout(row)

    def _save(self):
        path,_=QFileDialog.getSaveFileName(self,'Export 3D section',self.default_name,'CSV (*.csv)')
        if not path:return
        if not path.lower().endswith('.csv'):path+='.csv'
        from .section_export import export_section,export_comparison
        try:
            if len(self.curves)==1:
                export_section(self.section,path,horizontal_reference=self.horizontal_reference,
                               vertical_reference=self.vertical_reference,provenance=self.provenance)
            else:export_comparison(self.curves,path,horizontal_reference=self.horizontal_reference)
        except (OSError,ValueError,TypeError) as exc:QMessageBox.warning(self,'Export 3D section',str(exc));return
        QMessageBox.information(self,'Export 3D section','Section exported with references and quality flags.')
