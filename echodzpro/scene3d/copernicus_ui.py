"""User-selected bounded Copernicus terrain acquisition and visualization."""
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox,QComboBox,QDialog,QDialogButtonBox,QDoubleSpinBox,
                               QFileDialog,QFormLayout,QHBoxLayout,QLabel,QLineEdit,QPushButton,QVBoxLayout)

class CopernicusOptionsDialog(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent);self.settings=None
        self.setWindowTitle('Copernicus DEM');self.setMinimumWidth(520)
        layout=QVBoxLayout(self)
        note=QLabel('Download terrain around the loaded tracks. Copernicus is a surface model in EGM2008, not bathymetry. Relative seismic/radar profiles require an explicitly labeled visual alignment.')
        note.setWordWrap(True);layout.addWidget(note)
        licence=QLabel('Applying downloads geographic tile IDs from AWS and accepts the <a href="https://dataspace.copernicus.eu/sites/default/files/media/files/2025-06/copernicus_contributing_mission_data_access_v2_cop_dem_licenses.pdf">Copernicus DEM licence terms</a>. Satellite imagery requests are sent to Esri.')
        licence.setWordWrap(True);licence.setOpenExternalLinks(True);layout.addWidget(licence)
        form=QFormLayout();layout.addLayout(form)
        self.radius=QDoubleSpinBox();self.radius.setObjectName('copernicusRadiusKm');self.radius.setRange(.1,100.);self.radius.setDecimals(1);self.radius.setValue(5.);self.radius.setSuffix(' km')
        self.radius.setToolTip('Margin added around the bounding box of all loaded GPS tracks.')
        form.addRow('Margin around tracks',self.radius)
        self.resolution=QComboBox();self.resolution.setObjectName('copernicusResolution')
        self.resolution.addItem('30 m; use 90 m where 30 m is unavailable',(30,True))
        self.resolution.addItem('30 m only',(30,False));self.resolution.addItem('90 m only',(90,False))
        form.addRow('Resolution',self.resolution)
        self.style=QComboBox();self.style.setObjectName('copernicusStyle')
        self.style.addItem('Satellite imagery','satellite');self.style.addItem('Elevation colours','elevation');self.style.addItem('Triangle mesh','wireframe')
        form.addRow('Display',self.style)
        self.visual_overlay=QCheckBox('Show seismic profiles in approximate visual overlay')
        self.visual_overlay.setObjectName('copernicusVisualOverlay');self.visual_overlay.setChecked(True)
        form.addRow(self.visual_overlay)
        overlay_note=QLabel('Profiles are shifted from their relative zero to a representative DEM plane for visualization only. This is not a measured elevation or common vertical datum; 3D measurements are disabled while this overlay is visible.')
        overlay_note.setWordWrap(True);layout.addWidget(overlay_note)
        self.water=QCheckBox('Exclude lakes and sea using the Copernicus water mask');self.water.setObjectName('copernicusWaterMask')
        form.addRow(self.water)
        self.mask_source=QComboBox();self.mask_source.setObjectName('copernicusWaterSource')
        self.mask_source.addItem('Copernicus WBM (automatic)','copernicus')
        self.mask_source.addItem('Local classified GeoTIFF','local')
        form.addRow('Water-mask source',self.mask_source)
        maskrow=QHBoxLayout();self.mask=QLineEdit();self.mask.setObjectName('copernicusWaterPath');self.mask.setReadOnly(True)
        self.browse=QPushButton('Choose mask…');self.browse.clicked.connect(self._choose_mask)
        maskrow.addWidget(self.mask,1);maskrow.addWidget(self.browse);form.addRow('Water mask',maskrow)
        self.mask_help=QLabel('The official mask excludes classes ocean and lake, while rivers remain. A local mask must be a georeferenced integer GeoTIFF: 0 = land; positive values = water. It must cover the DEM. No water is inferred from elevation. Cells near water may also be hidden.')
        self.mask_help.setWordWrap(True);layout.addWidget(self.mask_help)
        self.error=QLabel();self.error.setStyleSheet('color:#b3261e');self.error.setWordWrap(True);layout.addWidget(self.error)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Apply|QDialogButtonBox.StandardButton.Cancel)
        self.buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self._accept)
        self.buttons.rejected.connect(self.reject);layout.addWidget(self.buttons)
        self.water.toggled.connect(self._sync);self.mask_source.currentIndexChanged.connect(self._sync);self._sync()

    def _sync(self,*_):
        value=self.water.isChecked();local=value and self.mask_source.currentData()=='local'
        self.mask_source.setEnabled(value);self.mask.setEnabled(local);self.browse.setEnabled(local);self.mask_help.setVisible(value)

    def _choose_mask(self):
        filename,_=QFileDialog.getOpenFileName(self,'Select water mask','','GeoTIFF (*.tif *.tiff)')
        if filename:self.mask.setText(filename)

    def _accept(self):
        if self.water.isChecked() and self.mask_source.currentData()=='local':
            path=Path(self.mask.text()) if self.mask.text() else None
            if path is None or not path.is_file() or path.suffix.lower() not in ('.tif','.tiff'):
                self.error.setText('Select an existing georeferenced water-mask GeoTIFF.');return
        elif self.water.isChecked():path='copernicus'
        else:path=None
        resolution,fallback=self.resolution.currentData()
        self.settings={'radius_km':float(self.radius.value()),'resolution_m':resolution,'fallback':fallback,
                       'style':self.style.currentData(),'water_mask_path':None if path is None else str(path),
                       'visual_overlay':self.visual_overlay.isChecked()}
        self.accept()
