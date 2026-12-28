"""Opt-in real-source processing regression; recorded depth is not truth."""
import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

from echodzpro.picking.rsd import Detection, depths, smart_anchors
from echodzpro.picking.unified import SeismicDetection
from echodzpro.processing import Operation, Stack
from echodzpro.readers.traditional import import_rsd
from echodzpro.ui.qt_picking import SmartPreviewWorker
from echodzpro.ui.qt_viewer import ProfilePlot
from echodzpro.ui.sidevu import display_counts


def test_real_clearvu_processed_smart_matches_native_layer(qtbot):
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name or Path(name).name.upper()!='12MAR24-1523-01.RSD':
        pytest.skip('Requires 12MAR24-1523-01.RSD as ECHODZPRO_TEST_RSD')
    path=Path(name)
    def digest():
        with path.open('rb') as source:return hashlib.file_digest(source,'sha256').digest()
    before=digest()
    p=next(e.profile for e in import_rsd(path).project.entries if str(e.profile.modality)=='ClearVu')
    anchors=[(j,int(np.argmin(abs(depths(p,j)-p.ping_depth.bottom[j])))) for j in (8000,8200,8400)]
    columns=np.arange(8000,8401)
    indices=np.arange(p.shape[0])[:,None]
    raw=display_counts(p,indices,columns)
    stack=Stack().add(Operation.SONAR_MEAN,(3,))
    stack.validate_profile(p)
    # Evaluate the full native block directly, independently of the worker's
    # chunking and display resampling; no external geological truth is implied.
    filtered=stack.evaluate(raw,p.valid_mask[:,columns])
    expected=smart_anchors(p,anchors,config=Detection(),
                           read_columns=lambda selected:filtered[:,selected-columns[0]])
    plot=ProfilePlot();qtbot.addWidget(plot);plot.set_profile(p,processing=stack)
    worker=SmartPreviewWorker(plot,anchors,None,SeismicDetection(),None,Detection())
    worker.run()
    assert worker.error is None and worker.result==expected
    assert all(worker.result[j-8000][1] is not None for j,_ in anchors)
    assert digest()==before
