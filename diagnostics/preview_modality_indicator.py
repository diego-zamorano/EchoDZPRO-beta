"""Render a compact preview of the main selector's six modalities."""
import sys
from PySide6.QtWidgets import QApplication,QComboBox,QHBoxLayout,QLabel,QVBoxLayout,QWidget
from echodzpro.ui.modality_indicator import MODALITY_ICONS,modality_icon,set_modality_indicator,style_recording_selector

app=QApplication([])
panel=QWidget();panel.setStyleSheet('QWidget { background: #f2f4f7; }')
layout=QVBoxLayout(panel);layout.addWidget(QLabel('EchoDZPRO — file type selector'))
rows=[('Traditional','Traditional — Ch. 1','50 kHz'),('Traditional','Traditional — Ch. 2','200 kHz'),
      ('ClearVu','ClearVu','245–275 kHz'),('SideVu','SideVu','245–275 kHz'),
      ('Seismics','Seismics',''),('GPR','GPR',''),('Airborne radar','Airborne radar','')]
for name,label,frequency in rows:
    combo=QComboBox();combo.setObjectName('channelSelector')
    combo.addItem(modality_icon(name),label);set_modality_indicator(combo,name)
    combo.setMinimumWidth(155)
    row=QHBoxLayout();row.addWidget(combo)
    filename=QComboBox();filename.setObjectName('fileSelector')
    filename.addItem('profile.rsd' if frequency else 'profile');style_recording_selector(filename)
    row.addWidget(filename)
    row.addWidget(QLabel(frequency));row.addStretch();layout.addLayout(row)
panel.show();app.processEvents();panel.grab().save(sys.argv[1]);panel.close()
