from pathlib import Path
from types import SimpleNamespace
import numpy as np
from PySide6.QtWidgets import QMainWindow
from echodzpro.domain import Axis, Modality, NativeCoordinates, Profile, SourceIdentity
from echodzpro.processing import Stack, Operation
from echodzpro.ui.qt_file_info import describe_entry, sample_intensities, FileInfoDialog
from echodzpro.ui.seismic_display import SeismicDisplay


def make_entry():
    a=np.arange(300.,dtype='f4').reshape(100,3)
    mask=np.ones_like(a,dtype=bool); mask[0,0]=False
    p=Profile(source=SourceIdentity('a'*64,'bubbles:txt'),modality=Modality.SEISMICS,
        amplitudes=a,valid_mask=mask,record_ids=np.arange(3),amplitude_unit='counts',
        sample_axes=[Axis('two_way_time',np.arange(100)*0.125,'ms')],
        coordinates=NativeCoordinates([1,2,np.nan],[3,4,np.nan],x_unit='m',y_unit='m',crs='EPSG:32718'))
    return SimpleNamespace(path=Path('test.txt'), profile=p, processing=Stack().add(Operation.GAIN,2.))


def test_info_metadata_and_bounded_raw_intensity():
    e=make_entry(); text=describe_entry(e,settings=SeismicDisplay())
    assert 'Sampling frequency: 8000 Hz' in text
    assert 'Modality: Acoustic Seismics' in text
    assert 'Located traces: 2 / 3' in text
    assert 'EPSG:32718' in text and 'Display settings (session' in text
    assert 'not necessarily recorded in file' in text and 'unparsed file headers' in text
    values, count, stride=sample_intensities(e.profile, limit=30)
    assert count<=30 and stride>1 and 0 not in values
    assert np.array_equal(e.profile.amplitudes, np.arange(300.).reshape(100,3))


def test_file_info_dialog_displays_histogram_and_refresh(qtbot):
    e=make_entry(); window=QMainWindow(); qtbot.addWidget(window)
    window.session=SimpleNamespace(active=e,frequency_label=lambda entry:'')
    window.plot=SimpleNamespace(seismic_display=SeismicDisplay())
    d=FileInfoDialog(window); qtbot.addWidget(d); d.show()
    assert '8000 Hz' in d.details.toPlainText()
    assert d.graph.listDataItems()
    assert '299 valid of 300 examined' in d.notice.text()
    assert 'original values' in d.notice.text()
    d.close()
