"""One settings dialog and an illustrative interpolation comparison."""
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QLabel, QVBoxLayout, QWidget)

from echodzpro.picking.interpolation import MODES, guide, smooth_smart


def _example_curves():
    """Use the production interpolation functions for the illustration."""
    from echodzpro.domain import Axis, Profile, SourceIdentity
    from echodzpro.picking.catalog import Pick
    x=np.arange(81,dtype=float);anchors=np.array([0,40,80]);y=np.array([3.,7.,4.])
    manual={mode:guide(x,anchors,y,mode) for mode in MODES}
    raw=np.interp(x,anchors,y)+.42*np.sin(x*.75)
    raw[anchors]=y
    profile=Profile(source=SourceIdentity('a'*64,'diagram'),modality='Seismics',
                    amplitudes=np.ones((101,len(x)),dtype=np.float32),
                    record_ids=np.arange(1,len(x)+1),amplitude_unit='counts',
                    sample_axes=[Axis('two_way_time',np.arange(101,dtype=float)/10,'ms')])
    picks=tuple((profile.key_at(i),Pick.for_profile(profile,float(v))) for i,v in enumerate(raw))
    smart={mode:np.array([pick.value for _,pick in smooth_smart(profile,picks,
                 [(int(a),int(round(v*10))) for a,v in zip(anchors,y)],mode)]) for mode in MODES}
    return x,anchors,y,manual,raw,smart


class InterpolationDiagram(QWidget):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName('pickingInterpolationDiagram')
        self.setMinimumHeight(210)
        self.x,self.anchors,self.anchor_values,self.manual,self.raw,self.smart=_example_curves()
        self.manual_mode=self.smart_mode='Linear'

    def set_modes(self,manual,smart):
        self.manual_mode,self.smart_mode=manual,smart
        self.update()

    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(),QColor('#ffffff'))
        width=max(40.,(self.width()-44.)/2.)
        for column,(title,baseline,curve,color) in enumerate((
                ('Manual picking',self.manual['Linear'],self.manual[self.manual_mode],'#1565c0'),
                ('Smart picking',self.raw,self.smart[self.smart_mode],'#008c72'))):
            rect=QRectF(18.+column*(width+8.),30.,width,max(60.,self.height()-65.))
            painter.setPen(QPen(QColor('#d5dce4'),1));painter.drawRect(rect)
            painter.setPen(QColor('#233044'));painter.drawText(QRectF(rect.left(),4.,rect.width(),22.),
                                                                  Qt.AlignmentFlag.AlignCenter,title)
            def point(x,y):
                return QPointF(rect.left()+6+(rect.width()-12)*x/80.,
                               rect.bottom()-6-(rect.height()-12)*(y-1.)/8.)
            def draw(values,pen):
                path=QPainterPath();path.moveTo(point(0,values[0]))
                for i in range(1,len(values)):path.lineTo(point(i,values[i]))
                painter.setPen(pen);painter.setBrush(Qt.BrushStyle.NoBrush);painter.drawPath(path)
            dashed=QPen(QColor('#aab2bd'),1);dashed.setStyle(Qt.PenStyle.DashLine)
            draw(baseline,dashed);draw(curve,QPen(QColor(color),2.4))
            painter.setPen(QPen(QColor('#9a5000'),1));painter.setBrush(QColor('#ffb02e'))
            for pos,val in zip(self.anchors,self.anchor_values):painter.drawEllipse(point(pos,val),3.5,3.5)
        painter.setPen(QColor('#526170'))
        painter.drawText(QRectF(10.,self.height()-28.,self.width()-20.,23.),Qt.AlignmentFlag.AlignCenter,
                         '● Anchors     — Selected result     - - Reference (illustrative)')
        painter.end()


class PickingInterpolationDialog(QDialog):
    def __init__(self,manual,smart,parent=None):
        super().__init__(parent)
        if manual not in MODES or smart not in MODES:raise ValueError('Invalid interpolation setting.')
        self.setWindowTitle('Picking interpolation')
        self.resize(720,390)
        layout=QVBoxLayout(self)
        note=QLabel('Manual controls the curve between anchors. Smart smooths detected picks; '
                    'anchors and missing intervals are preserved. The drawing is illustrative.')
        note.setWordWrap(True);layout.addWidget(note)
        form=QFormLayout();layout.addLayout(form)
        self.manual_combo=QComboBox();self.manual_combo.setObjectName('manualInterpolation')
        self.smart_combo=QComboBox();self.smart_combo.setObjectName('smartInterpolation')
        for combo,value in ((self.manual_combo,manual),(self.smart_combo,smart)):
            combo.addItems(MODES);combo.setCurrentText(value)
        form.addRow('Manual picking',self.manual_combo);form.addRow('Smart picking',self.smart_combo)
        self.diagram=InterpolationDiagram();layout.addWidget(self.diagram,1)
        def update():self.diagram.set_modes(self.manual_combo.currentText(),self.smart_combo.currentText())
        self.manual_combo.currentTextChanged.connect(update);self.smart_combo.currentTextChanged.connect(update);update()
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)

    def values(self):return self.manual_combo.currentText(),self.smart_combo.currentText()
