import numpy as np
from PySide6.QtWidgets import QApplication, QDialog
from PySide6.QtCore import QThread, QTimer
class Worker(QThread):
 def run(self):
  for _ in range(10000):
   np.finfo(np.float32); np.finfo(np.float64); np.arange(20000,dtype=np.float64).astype(np.float32)
def test_modal_worker(qtbot):
 w=Worker(); w.start()
 try:
  for _ in range(100):
   d=QDialog(); QTimer.singleShot(2,d.accept); d.exec()
 finally:
  w.wait()
