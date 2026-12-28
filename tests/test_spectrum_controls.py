from types import SimpleNamespace
from zipfile import ZipFile
import xml.etree.ElementTree as ET
import numpy as np
import pytest
import pyqtgraph as pg
from PySide6.QtWidgets import QCheckBox, QDialog, QVBoxLayout
from echodzpro.spectrum import Spectrum
from echodzpro.ui.qt_spectrum_controls import SpectrumControls,write_xlsx


def example():
 return Spectrum(np.array([0.,10.,20.]),np.array([0.,1.,4.]),'Hz',2,0,2,4)

def test_xlsx_numeric_values_and_metadata(tmp_path):
 path=tmp_path/'spectrum.xlsx'; write_xlsx(path,example(),{'File':'A & B','Range':'Selection'})
 with ZipFile(path) as z:
  assert z.testzip() is None
  for n in z.namelist(): ET.fromstring(z.read(n))
  sheet=z.read('xl/worksheets/sheet1.xml').decode()
  assert '<v>10</v>' in sheet and '<v>4</v>' in sheet and 'A &amp; B' in sheet

def test_spectrum_limits_linear_log_and_zoom(qtbot):
 d=QDialog();qtbot.addWidget(d);layout=QVBoxLayout(d)
 d.graph=pg.PlotWidget();layout.addWidget(d.graph);d.log_scale=QCheckBox()
 controls=SpectrumControls(d,layout);d.show();controls.update_result(example())
 vb=d.graph.getViewBox();x,y=vb.viewRange()
 assert x==pytest.approx([0,20]) and y==pytest.approx([0,4])
 controls.zoom(0,.8); assert vb.viewRange()[0][1]-vb.viewRange()[0][0]==pytest.approx(16)
 vb.setRange(xRange=(-100,100),yRange=(-100,100),padding=0)
 x,y=vb.viewRange();assert x[0]>=-1e-10 and x[1]<=20+1e-10 and y[0]>=-1e-10 and y[1]<=4+1e-10
 d.log_scale.setChecked(True);x,y=vb.viewRange()
 assert x==pytest.approx([0,20]) and y==pytest.approx([0,np.log10(4)])
 d.log_scale.setChecked(False); assert vb.viewRange()[1]==pytest.approx([0,4])

def test_exports_png_xlsx_with_metadata_and_without_overwriting_source(qtbot,tmp_path,monkeypatch):
 from PySide6.QtWidgets import QFileDialog,QMessageBox
 from PySide6.QtGui import QImage
 source=tmp_path/'profile.txt';source.write_text('unchanged',encoding='utf-8')
 p=object();e=SimpleNamespace(profile=p,path=source,processing=object())
 d=QDialog();qtbot.addWidget(d);layout=QVBoxLayout(d)
 d.graph=pg.PlotWidget();layout.addWidget(d.graph);d.log_scale=QCheckBox();d.info=SimpleNamespace(setText=lambda x:None)
 d.window=SimpleNamespace(session=SimpleNamespace(active=e,entries=[e]));d.profile=p
 result=example();d.last_result=result;d.last_context={'scope':'Selection','samples':(12,120),'data':'Visible processing'}
 d.graph.plot(result.frequency,result.power);controls=SpectrumControls(d,layout);controls.result_stack=e.processing;controls.update_result(result);d.show()
 errors=[];monkeypatch.setattr(QMessageBox,'warning',lambda *args:errors.append(args))
 for suffix,selection in [('xlsx','Excel workbook (*.xlsx)'),('png','PNG image (*.png)')]:
  target=tmp_path/('result.'+suffix)
  monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args,**kwargs:(str(target),selection))
  controls.export_result();assert target.is_file() and not errors
  if suffix=='xlsx':
   with ZipFile(target) as z:
    sheet=z.read('xl/worksheets/sheet1.xml').decode();assert 'Selection' in sheet and 'Visible processing' in sheet
  else:
   img=QImage(str(target));assert not img.isNull() and img.width()>=1800
 assert source.read_text(encoding='utf-8')=='unchanged'


def test_wheel_modifiers_zoom_only_requested_axis(qtbot):
 from PySide6.QtCore import QPoint,QPointF,Qt
 from PySide6.QtGui import QWheelEvent
 from PySide6.QtWidgets import QApplication
 d=QDialog();qtbot.addWidget(d);layout=QVBoxLayout(d);d.graph=pg.PlotWidget();layout.addWidget(d.graph);d.log_scale=QCheckBox()
 controls=SpectrumControls(d,layout);d.show();controls.update_result(example());qtbot.wait(50)
 vb=d.graph.getViewBox();before=vb.viewRange()
 event=QWheelEvent(QPointF(100,100),QPointF(100,100),QPoint(),QPoint(0,120),Qt.MouseButton.NoButton,Qt.KeyboardModifier.ControlModifier,Qt.ScrollPhase.ScrollUpdate,False)
 QApplication.sendEvent(d.graph.viewport(),event)
 after=vb.viewRange();assert after[0][1]-after[0][0] < before[0][1]-before[0][0]
 assert after[1]==pytest.approx(before[1])
 event=QWheelEvent(QPointF(100,100),QPointF(100,100),QPoint(),QPoint(0,120),Qt.MouseButton.NoButton,Qt.KeyboardModifier.ShiftModifier,Qt.ScrollPhase.ScrollUpdate,False)
 QApplication.sendEvent(d.graph.viewport(),event)
 final=vb.viewRange();assert final[0]==pytest.approx(after[0])
 assert final[1][1]-final[1][0] < after[1][1]-after[1][0]
