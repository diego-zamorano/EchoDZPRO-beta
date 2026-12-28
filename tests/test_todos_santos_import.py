import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

from test_qt_main import window


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TODOS_SANTOS'),reason='Real Todos los Santos data not configured')
def test_real_batch_import_keeps_traces_and_reports_failed_file(window,monkeypatch,qtbot):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    base=Path(os.environ['ECHODZPRO_TODOS_SANTOS'])
    target=base/'bp_trz_2024-01-19_10-37-00.txt'
    invalid=base/'bp_trz_2024-01-19_12-36-09.txt'
    good=base/'bp_trz_2024-01-19_10-42-32.txt'
    def digest(path):
        with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
    before={p:digest(p) for p in (target,invalid,good)}
    source=read_bubbles_txt(target)
    assert source.profile.shape==(7920,331)
    assert source.invalid_utc_record_ids==(240,)
    assert not source.profile.valid_mask[:,239].any()
    assert np.isnan(source.profile.trace_axes[0].values[239])
    assert source.headers[239].utc_seconds==49267
    # Compare each retained trace against an independent decode of the TXT.
    with target.open('rb') as stream:
        next(stream)
        for record,line in enumerate(stream,1):
            payload=line.strip().split(b'0x',1)[1]
            expected=np.frombuffer(bytes.fromhex(payload.decode('ascii')),dtype='>i4').astype(np.float32)/65536
            position=int(np.flatnonzero(source.profile.record_ids==record)[0])
            np.testing.assert_array_equal(source.profile.amplitudes[:,position],expected)
    messages=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda parent,title,message:messages.append((title,message)))
    window._import_transaction([str(invalid),str(target),str(good)],'many')
    entries=window.session.entries
    assert {e.path for e in entries}=={target.resolve(),good.resolve()}
    item=next(e.profile for e in entries if e.path==target.resolve())
    np.testing.assert_array_equal(item.amplitudes,source.profile.amplitudes)
    np.testing.assert_array_equal(item.record_ids,source.profile.record_ids)
    assert not item.valid_mask[:,239].any()
    assert np.isnan(item.trace_axes[0].values[239])
    assert len(messages)==1 and invalid.name in messages[0][1] and 'out-of-order UTC' in messages[0][1]
    from PySide6.QtCore import QPointF
    window.session.select(next(e.id for e in entries if e.path==target.resolve()))
    window.refresh();window.plot.setBackground('w')
    geom=window.plot.display_geometry
    x=float(geom.x.coordinate(239)); y=float(geom.y.coordinate(2000))
    window.plot.getViewBox().setRange(xRange=(x-2,x+2),yRange=(y-20,y+20),padding=0)
    qtbot.waitUntil(lambda: window.plot.frame is not None and 239 in window.plot.frame.trace_indices,timeout=10000)
    qtbot.wait(150)
    point=window.plot.mapFromScene(window.plot.getViewBox().mapViewToScene(QPointF(x,y)))
    color=window.plot.grab().toImage().pixelColor(point)
    assert max(color.red(),color.green(),color.blue())<10, color.name()
    assert {p:digest(p) for p in before}==before
