"""One palette selector, with gradient previews and independent reversal."""
import numpy as np
from PySide6.QtCore import QSize, QSignalBlocker
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import QWidget, QVBoxLayout, QComboBox, QCheckBox, QWidgetAction
from .palettes import PALETTE_NAMES,palette

def gradient_icon(name,inverse=False):
    a=np.ascontiguousarray(np.repeat(palette(name,inverse)[None,:,:],18,axis=0))
    image=QImage(a.data,256,18,a.strides[0],QImage.Format.Format_RGB888).copy()
    return QIcon(QPixmap.fromImage(image))

class PaletteControl(QWidget):
    def __init__(self,plot,parent=None):
        super().__init__(parent)
        self.plot=plot
        layout=QVBoxLayout(self)
        layout.setContentsMargins(9,7,9,7)
        self.combo=QComboBox(self)
        self.combo.setObjectName("paletteSelector")
        self.combo.setIconSize(QSize(104,18))
        self.combo.setMinimumWidth(235)
        self.combo.setMaxVisibleItems(len(PALETTE_NAMES))
        for name in PALETTE_NAMES:self.combo.addItem(gradient_icon(name),name)
        self.combo.setCurrentText(plot._palette)
        self.inverse=QCheckBox("Inverse",self)
        self.inverse.setObjectName("paletteInverse")
        self.inverse.setChecked(plot._palette_inverse)
        layout.addWidget(self.combo);layout.addWidget(self.inverse)
        self.combo.currentTextChanged.connect(self.apply)
        self.inverse.toggled.connect(self.reverse)
    def sync(self):
        with QSignalBlocker(self.combo),QSignalBlocker(self.inverse):
            self.combo.setCurrentText(self.plot._palette)
            self.inverse.setChecked(self.plot._palette_inverse)
            for i,name in enumerate(PALETTE_NAMES):
                self.combo.setItemIcon(i,gradient_icon(name,self.plot._palette_inverse))
    def select(self,name):
        self.combo.setCurrentText(name)
        self.apply()
    def apply(self,*args):
        self.plot.set_palette(self.combo.currentText(),self.inverse.isChecked())
    def reverse(self,*args):
        with QSignalBlocker(self.combo):
            for i,name in enumerate(PALETTE_NAMES):
                self.combo.setItemIcon(i,gradient_icon(name,self.inverse.isChecked()))
        self.apply()

def install_palette(menu,plot):
    action=QWidgetAction(menu)
    control=PaletteControl(plot,menu)
    action.setDefaultWidget(control)
    menu.addAction(action)
    return control
