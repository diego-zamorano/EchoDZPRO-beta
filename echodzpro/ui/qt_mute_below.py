"""Single, mutually exclusive reference form for the seismic Mute Below filter."""
from PySide6.QtWidgets import (QComboBox,QDialog,QDialogButtonBox,QFormLayout,
                               QLabel,QVBoxLayout)
from .qt_filter_form import ApplyScope,CompactNumber
from .qt_filter_info import filter_footer


class MuteBelowDialog(QDialog):
    def __init__(self,parent,catalog,selected_id,on_apply,*,scope=None,previous=None,above=False):
        super().__init__(parent)
        from .qt_filter_trace_range import install_filter_cursor_monitor
        install_filter_cursor_monitor(self,parent)
        name='Mute Above' if above else 'Mute Below'
        self.setObjectName('muteAboveParameters' if above else 'muteBelowParameters');self.setWindowTitle(name);self.setMinimumWidth(430)
        self.on_apply=on_apply
        layout=QVBoxLayout(self)
        note=QLabel('Choose one reference. Samples '+('before' if above else 'after')+' the limit are silenced; the source remains unchanged. '
                    'Editing keeps the current contrast for comparison; the Auto Contrast preference is unchanged.')
        note.setWordWrap(True);layout.addWidget(note)
        form=QFormLayout();layout.addLayout(form)
        self.mode=QComboBox();self.mode.setObjectName('muteBelowReference')
        self.mode.addItem('Picking','picking');self.mode.addItem('Fixed time','time')
        form.addRow('Reference',self.mode)
        self.horizon=QComboBox();self.horizon.setObjectName('muteBelowHorizon')
        for h in catalog.horizons:self.horizon.addItem(f'P{h.id} | {h.name}',h.id)
        ix=self.horizon.findData(selected_id)
        if ix>=0:self.horizon.setCurrentIndex(ix)
        self.horizon_label=QLabel('Picking');form.addRow(self.horizon_label,self.horizon)
        self.time=CompactNumber();self.time.setObjectName('muteBelowTimeMs');self.time.setDecimals(6)
        self.time.setRange(-1e9,1e9);self.time.setSuffix(' ms')
        axis=next(a for a in catalog.profile.sample_axes if str(a.kind)=='two_way_time')
        scale={'s':1000.,'ms':1.,'us':.001,'ns':.000001}[axis.unit]
        lo,hi=sorted((float(axis.values[0])*scale,float(axis.values[-1])*scale))
        self.time.setValue(min(max(400.,lo),hi))
        self.time_label=QLabel('Time');form.addRow(self.time_label,self.time)
        self.transition=QComboBox();self.transition.setObjectName('muteBelowTransition')
        for label,value in (('Direct','direct'),('Linear','linear'),('Cosine','cosine'),('Exponential','exponential')):
            self.transition.addItem(label,value)
        form.addRow('Transition',self.transition)
        self.width=CompactNumber();self.width.setObjectName('muteBelowWidthMs');self.width.setDecimals(6)
        self.width.setRange(0.,1e9);self.width.setValue(5.);self.width.setSuffix(' ms')
        self.width_label=QLabel('Transition width');form.addRow(self.width_label,self.width)
        self.scope=ApplyScope(*scope,self) if scope is not None else None
        if self.scope is not None:layout.addWidget(self.scope)
        self.error=QLabel();self.error.setObjectName('muteBelowError');self.error.setWordWrap(True)
        self.error.setStyleSheet('color:#ba452c');self.error.hide();layout.addWidget(self.error)
        self.buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Apply|QDialogButtonBox.StandardButton.Close)
        layout.addWidget(filter_footer(self.buttons,name,lambda:None,None))
        self.buttons.rejected.connect(self.reject)
        self.buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(self._apply)
        self.mode.currentIndexChanged.connect(self._sync);self.transition.currentIndexChanged.connect(self._sync)
        if previous is not None:
            fixed=getattr(previous,'fixed_time',None)
            self.mode.setCurrentIndex(self.mode.findData('time' if fixed is not None else 'picking'))
            if fixed is not None:self.time.setValue(fixed)
            elif previous.ids:
                ix=self.horizon.findData(previous.ids[0])
                if ix>=0:self.horizon.setCurrentIndex(ix)
            shape='direct' if previous.taper==0 else previous.shape
            self.transition.setCurrentIndex(max(0,self.transition.findData(shape)))
            if previous.taper>0:self.width.setValue(previous.taper)
        elif not any(h.picks for h in catalog.horizons):self.mode.setCurrentIndex(self.mode.findData('time'))
        self._sync()

    def _sync(self,*_):
        picking=self.mode.currentData()=='picking'
        self.horizon_label.setVisible(picking);self.horizon.setVisible(picking)
        self.time_label.setVisible(not picking);self.time.setVisible(not picking)
        gradual=self.transition.currentData()!='direct'
        self.width_label.setVisible(gradual);self.width.setVisible(gradual);self.width.setEnabled(gradual)

    def _apply(self):
        try:
            mode=self.mode.currentData();shape=self.transition.currentData()
            if mode=='picking' and self.horizon.currentData() is None:raise ValueError('Choose a picking.')
            width=0. if shape=='direct' else float(self.width.value())
            if shape!='direct' and width<=0:raise ValueError('A gradual transition requires a positive width.')
            settings={'mode':mode,'horizon':self.horizon.currentData() if mode=='picking' else None,
                      'time':float(self.time.value()) if mode=='time' else None,
                      'shape':shape,'width':width}
            ids=self.scope.selected() if self.scope else None
            from .qt_filter_progress import apply_with_progress
            apply_with_progress(self.parent(),lambda:self.on_apply(settings,ids),parent=self)
            self.error.hide()
        except (ValueError,TypeError,KeyError,RuntimeError) as exc:
            self.error.setText(str(exc));self.error.show()
