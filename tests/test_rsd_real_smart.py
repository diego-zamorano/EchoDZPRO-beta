"""Optional real-file regression; recorded bottom is not ground truth."""
import os
from pathlib import Path
import hashlib
import numpy as np
import pytest
from echodzpro.picking.rsd import depths,smart_anchors
from echodzpro.readers.traditional import import_rsd


def test_real_clearvu_recorded_bottom_does_not_invent_echoes():
    name=os.environ.get('ECHODZPRO_TEST_RSD')
    if not name or Path(name).name.upper()!='12MAR24-1523-01.RSD':
        pytest.skip('Requires 12MAR24-1523-01.RSD as ECHODZPRO_TEST_RSD')
    path=Path(name)
    with path.open('rb') as f:before=hashlib.file_digest(f,'sha256').digest()
    p=next(e.profile for e in import_rsd(path).project.entries if str(e.profile.modality)=='ClearVu')
    recorded=p.ping_depth.bottom
    anchors=[(j,int(np.argmin(np.abs(depths(p,j)-recorded[j])))) for j in (8000,8200,8400)]
    picks=smart_anchors(p,anchors)
    assert all(picks[j-8000][1] is not None for j in (8000,8200,8400))
    for j in (8300,8350):
        i=int(np.argmin(abs(depths(p,j)-recorded[j])))
        assert np.all(p.amplitudes[i-8:i+9,j]==0)
        assert picks[j-8000][1] is None
    with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').digest()==before
