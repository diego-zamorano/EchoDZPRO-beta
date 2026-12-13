import hashlib
import os
from pathlib import Path
import re

import numpy as np
import pytest

from echodzpro.readers.gpr_txt import read_gpr_txt
from echodzpro.readers.io import BudgetExceeded, CancellationToken, Cancelled, InvalidRecording


def test_words_identity_gaps_and_gps(tmp_path):
    p = tmp_path/"test.txt"
    header = b"TRAZA T235959.25 S3430.000 W07015.000 Z-2.3 0x"
    p.write_bytes(header+b"7FFFFFFF80000000FFFFFFFF\nBATT 0xBA\nTRAZA wrong\n"+
                  header+b"00000000AAA"+header+b"01000001")
    progress = []
    result = read_gpr_txt(p,samples=3,dt_ns=12.5,progress=lambda i,n:progress.append(i/n))
    assert progress == sorted(progress) and progress[-1] == 1
    q = result.profile
    assert result.rejected == (2,) and result.battery_lines == 1 and result.joined == 1
    assert result.partial == ((3,1,3),(4,1,0))
    np.testing.assert_array_equal(q.record_ids,[1,3,4])
    np.testing.assert_array_equal(q.amplitudes[:,0],[2147483647,-2147483648,-1])
    assert q.amplitudes[0,2] == 16777217 and not q.amplitudes.flags.writeable
    assert q.valid_mask[0,1] and q.amplitudes[0,1] == 0
    assert np.isnan(q.amplitudes[1:,1:]).all() and not q.valid_mask[1:,1:].any()
    assert q.coordinates.crs is None and q.coordinates.vertical_reference is None
    assert (q.coordinates.x[0],q.coordinates.y[0]) == (-70.25,-34.5)
    assert q.trace_axes[0].values[0] == 86399.25
    assert q.sample_axes[0].unit == "ns" and q.sample_axes[0].values[-1] == 25
    with pytest.raises(InvalidRecording):
        read_gpr_txt(p,samples=2,dt_ns=12.5)
    with pytest.raises(BudgetExceeded):
        read_gpr_txt(p,samples=3,dt_ns=12.5,max_profile_bytes=1)
    token = CancellationToken()
    with pytest.raises(Cancelled):
        read_gpr_txt(p,samples=3,dt_ns=12.5,token=token,progress=lambda *_:token.cancel())


def test_cipreses_independent(tmp_path):
    if not os.getenv("ECHODZPRO_GPR_TXT"):
        pytest.skip("Requires the original Cipreses A1 TXT")
    path = Path(os.environ["ECHODZPRO_GPR_TXT"])
    before = path.read_bytes()
    assert hashlib.sha256(before).hexdigest() == "52f7bdebb2b41ee0e1355d45d7f50f70bc4dcbe837539e152d6a6ea55e57358b"
    result = read_gpr_txt(path,samples=1024,dt_ns=12.5,gps_crs="EPSG:4326")
    q = result.profile
    assert q.shape == (1024,1002) and result.rejected == ()
    assert result.partial == ((326,968,0),(631,742,3),(963,504,0),(980,447,1),(1001,505,3))
    assert result.joined == 4 and result.battery_lines == 394
    assert q.valid_mask.sum() == 1024094
    assert q.sample_axes[0].values[-1] == 12787.5
    np.testing.assert_array_equal(q.record_ids,np.arange(1,1003))
    payloads = re.findall(rb"0x([a-fA-F0-9]{8,})",before)
    assert len(payloads) == 1002
    for j,payload in enumerate(payloads):
        words = [int(payload[k:k+8],16) for k in range(0,len(payload)-7,8)]
        expected = [n if n < 2**31 else n-2**32 for n in words]
        np.testing.assert_array_equal(q.amplitudes[:len(words),j],expected)
        assert np.isnan(q.amplitudes[len(words):,j]).all()
    assert path.read_bytes() == before


def test_cipreses_window_and_project(tmp_path,qtbot,monkeypatch):
    from PySide6.QtWidgets import QDialog,QFileDialog,QMessageBox,QPushButton
    from echodzpro.ui.main import MainWindow
    from echodzpro.projects import save_project
    from echodzpro.readers.rsd_project import reopen_rsd
    if not os.getenv("ECHODZPRO_GPR_TXT"):
        pytest.skip("Requires the original Cipreses A1 TXT")
    path = Path(os.environ["ECHODZPRO_GPR_TXT"])
    window = MainWindow()
    qtbot.addWidget(window,before_close_func=lambda w:setattr(w,"_dirty",False))
    window.track_plot.set_provider("none")
    window.show()
    qtbot.waitExposed(window)
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *a: ([str(path)],""))
    def unexpected(*args):
        raise AssertionError(str(args[1:]))
    monkeypatch.setattr(QMessageBox,"warning",unexpected)
    monkeypatch.setattr(QMessageBox,"critical",unexpected)
    monkeypatch.setattr(QMessageBox,"information",lambda *a: QMessageBox.StandardButton.Ok)
    execute = QDialog.exec
    def accept(dialog):
        if dialog.windowTitle() != "Ground radar acquisition":
            return execute(dialog)
        buttons = {b.text():b for b in dialog.findChildren(QPushButton)}
        buttons["Use Cipreses 2024 settings"].click()
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(QDialog,"exec",accept)
    window.open_rsd()
    profile = window.session.active.profile
    assert profile.modality == "GPR"
    assert window.session.capabilities.picking
    assert window.plot.profile is profile
    assert "ns" in window.plot.display_geometry.y.label
    assert not window.plot.grab().isNull()
    out = save_project(window.session.project,tmp_path/"a1.echo")
    restored = reopen_rsd(out,mixed=True).project.entries[0].profile
    assert restored.source == profile.source
    assert restored.coordinates.crs is None
    assert window.track_plot.source_reference(restored) == "EPSG:4326"
    assert window.actions["save_project"].isEnabled()
    np.testing.assert_array_equal(restored.amplitudes,profile.amplitudes)
    np.testing.assert_array_equal(restored.sample_axes[0].values,profile.sample_axes[0].values)
