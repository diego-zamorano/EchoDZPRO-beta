"""Parameters for a real, time-referenced vertical profile cut."""
import math
import numpy as np
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QVBoxLayout)
from echodzpro.domain import AxisKind, Modality
from .qt_filter_form import CompactNumber
from .qt_filter_info import bulb_icon

_TO_SECONDS={'s':1.,'ms':1e-3,'us':1e-6,'ns':1e-9}
HELP_TEXT=(
    'Keep sample centres between the start and end times, including centres exactly '
    'on either boundary. No temporal interpolation is performed. At least two samples '
    'are required. The displayed actual bounds are the first and last retained centres.\n\n'
    'Times are the original instrument two-way travel time, not a surface-relative '
    'display or a new zero. Cropping the start preserves its original time reference. '
    'The current visible processing is incorporated into a new profile; the original '
    'file remains unchanged. The editable filter stack, annotations and waypoints are '
    'not transferred. Compatible pickings are preserved where supported. '
    'Choose a destination when prompted.'
)


class VerticalCutDialog(QDialog):
    """Collect inclusive instrumental time limits without modifying the source."""
    def __init__(self,parent,profile):
        super().__init__(parent)
        if profile.modality not in (Modality.SEISMICS,Modality.GPR,Modality.AIRBORNE):
            raise ValueError('Vertical time cut requires a seismic or radar profile.')
        axis=next((axis for axis in profile.sample_axes if axis.kind==AxisKind.TWO_WAY_TIME),None)
        if axis is None or axis.unit not in _TO_SECONDS:
            raise ValueError('A calibrated instrument time axis is required.')
        values=np.asarray(axis.values,dtype=np.float64)
        if values.ndim!=1 or values.size<2 or not np.isfinite(values).all():
            raise ValueError('At least two finite time samples are required.')
        delta=np.diff(values)
        if np.any(delta<=0) or not np.allclose(delta,delta[0],rtol=1e-8,atol=0):
            raise ValueError('A uniformly increasing instrument time axis is required.')
        self.axis=axis; self.values=values; self.settings=None
        self.display_unit='ms' if profile.modality is Modality.SEISMICS else 'ns'
        self.scale=_TO_SECONDS[axis.unit]/_TO_SECONDS[self.display_unit]
        self.setObjectName('verticalCutParameters')
        self.setWindowTitle('Cut vertical time range')
        self.setMinimumWidth(460)
        layout=QVBoxLayout(self)
        note=QLabel('Create a new profile from the visible processing. The original file is not changed. '
                    'Times use the original instrument reference; cropping does not reset time zero.')
        note.setWordWrap(True);layout.addWidget(note)
        form=QFormLayout();layout.addLayout(form)
        self.start=CompactNumber();self.end=CompactNumber()
        self.start.setObjectName('verticalCutStart');self.end.setObjectName('verticalCutEnd')
        lo,hi=float(values[0]*self.scale),float(values[-1]*self.scale)
        for field in (self.start,self.end):
            field.setDecimals(9);field.setRange(lo,hi);field.setSuffix(' '+self.display_unit)
        self.start.setValue(lo)
        preferred=400. if profile.modality is Modality.SEISMICS and lo<400.<hi else hi
        self.end.setValue(preferred)
        form.addRow('Start time',self.start);form.addRow('End time',self.end)
        self.actual=QLabel();self.actual.setObjectName('verticalCutActualBounds');self.actual.setWordWrap(True)
        form.addRow('Retained samples',self.actual)
        self.error=QLabel();self.error.setObjectName('verticalCutError');self.error.setStyleSheet('color:#ba452c');self.error.setWordWrap(True)
        layout.addWidget(self.error)
        footer=QHBoxLayout();self.info=QPushButton('Info');self.info.setIcon(bulb_icon())
        self.info.clicked.connect(lambda:QMessageBox.information(self,'Cut vertical time range',HELP_TEXT))
        footer.addWidget(self.info);footer.addStretch(1)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Apply|QDialogButtonBox.StandardButton.Cancel)
        self.apply_button=self.buttons.button(QDialogButtonBox.StandardButton.Apply)
        self.apply_button.setStyleSheet('QPushButton:enabled {background:#e4f3e7; border:1px solid #8ab796; padding:4px 12px;}')
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setStyleSheet('QPushButton:enabled {background:#f9e6e6; border:1px solid #ba8888; padding:4px 12px;}')
        self.apply_button.clicked.connect(self._apply);self.buttons.rejected.connect(self.reject)
        footer.addWidget(self.buttons);layout.addLayout(footer)
        self.start.valueChanged.connect(self._sync);self.end.valueChanged.connect(self._sync)
        self._sync()

    def _selection(self):
        first=self._snap_roundoff(float(self.start.value())/self.scale)
        last=self._snap_roundoff(float(self.end.value())/self.scale)
        if not all(math.isfinite(v) for v in (first,last)) or first>last:
            raise ValueError('Start time must not be later than end time.')
        start=int(np.searchsorted(self.values,first,side='left'))
        stop=int(np.searchsorted(self.values,last,side='right'))
        if stop-start<2:
            raise ValueError('Select at least two sample centres.')
        return first,last,start,stop

    def _snap_roundoff(self,value):
        """Remove unit-conversion floating error only, never interpolate time."""
        i=int(np.searchsorted(self.values,value))
        candidates=[k for k in (i-1,i) if 0<=k<len(self.values)]
        if not candidates:return value
        nearest=min(candidates,key=lambda k:abs(float(self.values[k])-value))
        centre=float(self.values[nearest])
        step=abs(float(self.values[1]-self.values[0]))
        tol=min(step*1e-6,8*np.finfo(float).eps*max(abs(value),abs(centre),step,np.finfo(float).tiny))
        return centre if abs(value-centre)<=tol else value

    def _sync(self,*_):
        try:
            _,_,start,stop=self._selection()
        except ValueError as exc:
            self.actual.setText('None');self.error.setText(str(exc));self.apply_button.setEnabled(False);return
        self.actual.setText(f'{stop-start:,} | {self.values[start]*self.scale:.9g} to {self.values[stop-1]*self.scale:.9g} {self.display_unit} (inclusive)')
        self.error.clear();self.apply_button.setEnabled(True)

    def _apply(self):
        try:first,last,start,stop=self._selection()
        except ValueError as exc:self.error.setText(str(exc));return
        self.settings={'start':first,'end':last,'unit':self.axis.unit,
                       'start_index':start,'stop_index':stop,
                       'actual_start':float(self.values[start]),'actual_end':float(self.values[stop-1])}
        self.accept()
