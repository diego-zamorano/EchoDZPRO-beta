"""One palette selector, with gradient previews and independent reversal."""
import numpy as np
from PySide6.QtCore import QSize, QSignalBlocker, Qt
from PySide6.QtGui import QIcon, QImage, QPixmap
from PySide6.QtWidgets import QWidget, QVBoxLayout, QComboBox, QCheckBox, QWidgetAction, QSlider, QLabel, QToolButton, QHBoxLayout, QPushButton, QFileDialog, QInputDialog, QMessageBox
from .palettes import palette_names,palette
from .icons import tool_icon

def gradient_icon(name,inverse=False):
    a=np.ascontiguousarray(np.repeat(palette(name,inverse)[None,:,:],18,axis=0))
    image=QImage(a.data,256,18,a.strides[0],QImage.Format.Format_RGB888).copy()
    return QIcon(QPixmap.fromImage(image))

class ResetSlider(QSlider):
    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setValue(0)
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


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
        self.combo.setMaxVisibleItems(20)
        for name in palette_names():self.combo.addItem(gradient_icon(name),name)
        self.combo.setCurrentText(plot._palette)
        self.inverse=QCheckBox("Inverse",self)
        self.inverse.setObjectName("paletteInverse")
        self.inverse.setChecked(plot._palette_inverse)
        layout.addWidget(self.combo)
        self.import_button=QPushButton('Import palette...',self)
        self.import_button.setObjectName('paletteImport')
        self.import_button.setToolTip('Import a 256-color RGB palette from JSON or CSV.')
        self.import_button.clicked.connect(self.import_file)
        layout.addWidget(self.import_button)
        icon_row=QHBoxLayout();layout.addLayout(icon_row)
        self.lock_button=QToolButton(self);self.lock_button.setObjectName("paletteLock")
        self.lock_button.setCheckable(True);self.lock_button.setAccessibleName("Block Palette")
        self.lock_button.setIcon(tool_icon("unlock"));self.lock_button.setToolTip("Block Palette")
        self.select_range=QToolButton(self);self.select_range.setObjectName("paletteSelectIntensityArea")
        self.select_range.setIcon(tool_icon("palette_region"));self.select_range.setAccessibleName("Select intensity area")
        self.select_range.setToolTip("Select intensity area — drag a rectangle on SideVu; Esc cancels.")
        self.reset_button=QToolButton(self);self.reset_button.setObjectName("paletteReset")
        self.reset_button.setIcon(tool_icon("palette_reset"));self.reset_button.setAccessibleName("Reset palette")
        self.reset_button.setToolTip("Reset palette and visual adjustments to this profile's defaults")
        for button in (self.lock_button,self.select_range,self.reset_button):icon_row.addWidget(button)
        icon_row.addStretch(1)
        self.lock_button.toggled.connect(self.set_locked)
        self.select_range.clicked.connect(self.select_intensity_area)
        self.reset_button.clicked.connect(self.reset_palette)
        plot.intensity_selected.connect(self.apply_intensity_area)
        layout.addWidget(self.inverse)
        self.auto = QCheckBox("Auto contrast", self)
        self.auto.setObjectName("paletteAutoContrast")
        self.auto.setChecked(plot._auto_contrast_enabled)
        self.window_auto = QCheckBox("Adapt to visible window", self)
        self.window_auto.setObjectName("paletteWindowContrast")
        self.window_auto.setToolTip("Update contrast after navigation stops; the original samples are unchanged.")
        self.window_auto.setChecked(plot._window_contrast_enabled)
        self.window_auto.setEnabled(plot._auto_contrast_enabled)
        self.shadow_label = QLabel(f"Shadow clip: {plot._window_contrast_clip}%", self)
        self.shadow_clip = QSlider(Qt.Orientation.Horizontal, self)
        self.shadow_clip.setObjectName("paletteWindowShadowClip")
        self.shadow_clip.setRange(0, 25)
        self.shadow_clip.setValue(plot._window_contrast_clip)
        self.shadow_clip.setToolTip("Samples below this percentile are clipped to the lower palette limit. A larger value hides more shadow detail; source data are unchanged.")
        self.brightness = ResetSlider(Qt.Orientation.Horizontal, self)
        self.contrast = ResetSlider(Qt.Orientation.Horizontal, self)
        for name, slider in (("paletteBrightness", self.brightness), ("paletteContrast", self.contrast)):
            slider.setObjectName(name)
            slider.setRange(-100, 100)
            slider.setToolTip("Double-click to return to the neutral value")
        layout.addWidget(self.auto)
        layout.addWidget(self.window_auto)
        layout.addWidget(self.shadow_label); layout.addWidget(self.shadow_clip)
        layout.addWidget(QLabel("Brightness", self)); layout.addWidget(self.brightness)
        layout.addWidget(QLabel("Contrast", self)); layout.addWidget(self.contrast)
        self.combo.currentTextChanged.connect(self.apply)
        self.inverse.toggled.connect(self.reverse)
        self.auto.toggled.connect(self.set_auto)
        self.window_auto.toggled.connect(self.set_window)
        self.shadow_clip.valueChanged.connect(self.set_shadow_clip)
        self.brightness.valueChanged.connect(self.adjust)
        self.contrast.valueChanged.connect(self.adjust)
        self._sync_shadow_enabled()
    def sync(self):
        self._refresh_palettes()
        with QSignalBlocker(self.combo),QSignalBlocker(self.inverse),QSignalBlocker(self.auto),QSignalBlocker(self.window_auto),QSignalBlocker(self.shadow_clip),QSignalBlocker(self.brightness),QSignalBlocker(self.contrast):
            self.combo.setCurrentText(self.plot._palette)
            self.inverse.setChecked(self.plot._palette_inverse)
            self.auto.setChecked(self.plot._auto_contrast_enabled)
            self.window_auto.setChecked(self.plot._window_contrast_enabled)
            self.window_auto.setEnabled(self.plot._auto_contrast_enabled)
            self.shadow_clip.setValue(self.plot._window_contrast_clip)
            self.shadow_label.setText(f"Shadow clip: {self.plot._window_contrast_clip}%")
            self._sync_shadow_enabled()
            self.brightness.setValue(round(self.plot._brightness * 100))
            self.contrast.setValue(round(np.log2(self.plot._contrast) * 50))
            for i,name in enumerate(palette_names()):
                self.combo.setItemIcon(i,gradient_icon(name,self.plot._palette_inverse))
    def _refresh_palettes(self):
        names=palette_names()
        current=self.combo.currentText()
        if tuple(self.combo.itemText(i) for i in range(self.combo.count())) != names:
            with QSignalBlocker(self.combo):
                self.combo.clear()
                for name in names:self.combo.addItem(gradient_icon(name,self.inverse.isChecked()),name)
                self.combo.setCurrentText(current)

    def import_file(self):
        if self.plot._palette_locked:return
        from pathlib import Path
        from .palettes import import_palette
        path,_=QFileDialog.getOpenFileName(self,'Import palette','','RGB palettes (*.json *.csv)')
        if not path:return
        name,ok=QInputDialog.getText(self,'Import palette','Palette name:',text=Path(path).stem)
        if not ok:return
        try:
            imported=import_palette(path,name.strip())
            self._refresh_palettes()
            self.combo.setCurrentText(imported)
        except (OSError,ValueError,UnicodeError) as exc:
            QMessageBox.warning(self,'Palette import failed',str(exc))
    def set_locked(self, locked):
        self.plot.set_palette_locked(locked)
        label="Unblock Palette" if locked else "Block Palette"
        self.lock_button.setAccessibleName(label);self.lock_button.setToolTip(label)
        self.lock_button.setIcon(tool_icon("lock" if locked else "unlock"))
        self._sync_shadow_enabled()

    def reset_palette(self):
        from echodzpro.domain import Modality
        from .palettes import RSD_DEFAULT,SEISMIC_DEFAULT,RADAR_DEFAULT
        p=self.plot.profile
        if p is None or self.plot._palette_locked:return
        radar=p.modality in (Modality.GPR,Modality.AIRBORNE)
        name=RADAR_DEFAULT if radar else SEISMIC_DEFAULT if p.modality is Modality.SEISMICS else RSD_DEFAULT
        self.window_auto.setChecked(False)
        self.brightness.setValue(0);self.contrast.setValue(0)
        self.combo.setCurrentText(name);self.inverse.setChecked(radar)
        self.auto.setChecked(True);self.plot.auto_contrast()
        self.shadow_clip.setValue(5)
        self.window_auto.setChecked(p.modality is Modality.SIDEVU)
        self._sync_shadow_enabled()

    def select(self,name):
        self.combo.setCurrentText(name)
        self.apply()
    def apply(self,*args):
        self.plot.set_palette(self.combo.currentText(),self.inverse.isChecked())
    def adjust(self,*args):
        self.plot.set_display_adjustment(self.brightness.value()/100., 2.**(self.contrast.value()/50.))
    def set_auto(self, enabled):
        self.plot._auto_contrast_enabled = bool(enabled)
        self.window_auto.setEnabled(bool(enabled))
        if not enabled:
            self.window_auto.setChecked(False)
        if enabled:
            self.plot.auto_contrast()
        self._sync_shadow_enabled()
    def _sync_shadow_enabled(self):
        from echodzpro.domain import Modality
        p = self.plot.profile
        unlocked = not self.plot._palette_locked
        for control in (self.combo,self.inverse,self.auto,self.brightness,self.contrast,self.import_button):
            control.setEnabled(unlocked)
        self.window_auto.setEnabled(unlocked and self.plot._auto_contrast_enabled)
        enabled = bool(unlocked and self.plot._window_contrast_enabled and p is not None and
                       p.modality in (Modality.TRADITIONAL, Modality.CLEARVU, Modality.SIDEVU))
        self.shadow_label.setEnabled(enabled)
        self.shadow_clip.setEnabled(enabled)
        self.select_range.setEnabled(unlocked and p is not None and p.modality is Modality.SIDEVU)
        self.reset_button.setEnabled(unlocked and p is not None)
    def select_intensity_area(self):
        menu=self.parentWidget()
        if menu is not None:menu.close()
        self.plot.begin_intensity_selection()
    def apply_intensity_area(self, low, high):
        if self.plot._palette_locked:return
        self.auto.setChecked(False)
        self.brightness.setValue(0); self.contrast.setValue(0)
        self.plot._base_levels=(low,high)
        self.plot._levels=(low,high)
        self.plot.image.setLevels((low,high))
    def set_window(self, enabled):
        self.plot.set_window_contrast(enabled)
        self._sync_shadow_enabled()
    def set_shadow_clip(self, value):
        self.shadow_label.setText(f"Shadow clip: {value}%")
        self.plot.set_window_contrast_clip(value)
    def reverse(self,*args):
        with QSignalBlocker(self.combo):
            for i,name in enumerate(palette_names()):
                self.combo.setItemIcon(i,gradient_icon(name,self.inverse.isChecked()))
        self.apply()

def install_palette(menu,plot):
    action=QWidgetAction(menu)
    control=PaletteControl(plot,menu)
    action.setDefaultWidget(control)
    menu.addAction(action)
    return control
