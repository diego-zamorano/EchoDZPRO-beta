import os
from pathlib import Path
import struct

import pytest

from echodzpro.readers.io import (InvalidRecording, UnsupportedFormat, BudgetExceeded,
                                  CancellationToken, Cancelled)
from echodzpro.readers.radar_reflex import radar_info, trace_blocks, trace_geometry, read_radar


@pytest.mark.parametrize("modern", [False, True])
@pytest.mark.parametrize("processed", [False, True])
def test_radar_header_and_geometry(tmp_path, modern, processed):
    data = tmp_path / ("line.00T" if processed else "line.DAT")
    header = data.with_suffix(".00R" if processed else ".PAR")
    raw = bytearray(3568 if modern else 2196)
    for index, value in ((13, b"METER"), (14, b"ns")):
        offset = (index - 1) * 21
        raw[offset] = len(value)
        raw[offset + 1:offset + 1 + len(value)] = value
    integers = [0] * 16
    integers[0], integers[8] = 4, 3
    floats = [0.] * 20
    floats[1], floats[2] = 2.5, 10.
    struct.pack_into("<16i2i20d" if modern else "<16h2i20f", raw, 420,
                     *integers, 3, 0, *floats)
    header.write_bytes(raw)
    records = bytearray()
    for i in range(3):
        trace = bytearray(154)
        struct.pack_into("<ii", trace, 0, i+1, 4)
        struct.pack_into("<f", trace, 34, i*2.5)
        struct.pack_into("<dd", trace, 70, 930000+i, 6160000+i)
        records.extend(trace)
        records.extend(struct.pack("<5f", *(i*10+j for j in range(5))))
    data.write_bytes(records)
    info = radar_info(header)
    assert (info["samples"], info["traces"], info["dt_ns"]) == (5, 3, 2.5)
    headers, samples = next(trace_blocks(data))
    assert headers.shape == (3, 154)
    assert samples.tolist() == [[0.,1.,2.,3.,4.],[10.,11.,12.,13.,14.],[20.,21.,22.,23.,24.]]
    geometry = trace_geometry(headers)
    assert geometry["delay_ns"].tolist() == [0.,2.5,5.]
    assert geometry["receiver_x"].tolist() == [930000.,930001.,930002.]
    assert geometry["receiver_y"].tolist() == [6160000.,6160001.,6160002.]
    recording = read_radar(data)
    assert recording.profile.amplitudes[:,2].tolist() == [20.,21.,22.,23.,24.]
    assert recording.profile.coordinates.x.tolist() == [930000.,930001.,930002.]
    assert recording.profile.sample_axes[0].values.tolist() == [0.,2.5,5.,7.5,10.]
    assert recording.trace_headers == headers.tobytes()
    subset = recording.profile.take_traces([2,0])
    assert subset.trace_headers == headers[2].tobytes() + headers[0].tobytes()
    assert subset.companion_sha256 == recording.header_sha256
    with pytest.raises(BudgetExceeded):
        read_radar(data,max_profile_bytes=1024)
    token = CancellationToken()
    token.cancel()
    with pytest.raises(Cancelled):
        read_radar(data,token=token)
    from echodzpro.readers.rsd_project import import_recording, reopen_rsd
    from echodzpro.projects import save_project
    project = import_recording(data).project
    target = tmp_path / "radar.echo"
    save_project(project,target)
    restored = reopen_rsd(target,mixed=True).project.entries[0].profile
    assert restored.trace_headers == recording.trace_headers
    assert restored.companion_sha256 == recording.header_sha256
    from echodzpro.projects.storage import ProjectError
    altered = bytearray(raw)
    altered[-1] ^= 1
    before = target.read_bytes()

    def progress(stage, done, total):
        if done == total - 1:
            header.write_bytes(altered)

    with pytest.raises(ProjectError, match="SHA-256|changed during save"):
        save_project(project, target, progress=progress)
    assert target.read_bytes() == before
    assert not list(tmp_path.glob(".echo-*.tmp"))

    with pytest.raises(ProjectError):
        save_project(project,target)
    with pytest.raises(ProjectError):
        reopen_rsd(target,mixed=True)
    header.write_bytes(raw)
    data.write_bytes(data.read_bytes()[:-1])
    with pytest.raises(InvalidRecording):
        radar_info(data)
    raw[13 * 21 + 1:13 * 21 + 3] = b"ms"
    header.write_bytes(raw)
    with pytest.raises(UnsupportedFormat):
        radar_info(data)


def test_supplied_cipreses_pairs():
    root = os.environ.get("ECHODZPRO_AIR")
    if not root:
        pytest.skip("Requires real airborne reference recordings")
    directory = Path(root) / "Cipreses procesados reflex"
    paths = sorted(p for p in directory.iterdir()
                   if len(p.suffix) == 4 and p.suffix[1:3].isdigit()
                   and p.suffix[-1].lower() == "t")
    assert len(paths) == 18
    for path in paths:
        info = radar_info(path)
        expected = 3866 if path.suffix.lower() == ".99t" else (
            3963 if path.suffix.lower() in (".10t", ".11t", ".12t") else 4045)
        assert info["samples"] == expected
        assert info["dt_ns"] == 2.5
        assert info["traces"] > 0


def test_supplied_cipreses_trace_samples():
    root = os.environ.get("ECHODZPRO_AIR")
    if not root:
        pytest.skip("Requires real airborne reference recordings")
    directory = Path(root) / "Cipreses procesados reflex"
    for pattern in ("*T08*.99T", "*T14*.00T", "*T14*.10T"):
        path = next(directory.glob(pattern))
        info = radar_info(path)
        total = 0
        for headers, samples in trace_blocks(path):
            with path.open("rb") as source:
                source.seek(total * (154 + 4 * info["samples"]))
                independent = source.read(154 + 4 * info["samples"])
            assert bytes(headers[0]) == independent[:154]
            assert samples[0].tobytes() == independent[154:]
            geometry = trace_geometry(headers)
            assert geometry["receiver_x"][0] == struct.unpack_from("<d",independent,70)[0]
            assert geometry["delay_ns"][0] == struct.unpack_from("<f",independent,34)[0]
            total += len(samples)
        assert total == info["traces"]


def test_supplied_cipreses_profile(tmp_path):
    root = os.environ.get("ECHODZPRO_AIR")
    if not root:
        pytest.skip("Requires real airborne reference recordings")
    path = next((Path(root) / "Cipreses procesados reflex").glob("*T08*.99T"))
    result = read_radar(path,cache_directory=str(tmp_path))
    assert result.profile.shape == (3866,790)
    assert len(result.trace_headers) == 154*790
    assert result.profile.coordinates.crs is None
    assert result.profile.sample_axes[0].values[-1] == 9662.5
    assert trace_geometry(__import__("numpy").frombuffer(result.trace_headers,dtype="u1")
                          .reshape(-1,154))["delay_ns"].max() == 1367.5


def test_gui_cipreses_import(qtbot,monkeypatch,tmp_path):
    root = os.environ.get("ECHODZPRO_AIR")
    if not root:
        pytest.skip("Requires real airborne reference recordings")
    from PySide6.QtCore import QSettings
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    from echodzpro.ui import utm_compare
    path = next((Path(root) / "Cipreses procesados reflex").glob("*T08*.99T"))
    monkeypatch.setattr(TileLayer,"schedule",lambda *args:None)
    monkeypatch.setattr(utm_compare,"choose",lambda *a,**kw:("EPSG:32718",False))
    monkeypatch.setattr(QFileDialog,"getOpenFileNames",lambda *a:([str(path)],""))
    def unexpected(*args):
        raise AssertionError(str(args[1:]))
    monkeypatch.setattr(QMessageBox,"warning",unexpected)
    window = MainWindow()
    window.track_plot.map_settings = QSettings(str(tmp_path/"map.ini"),QSettings.Format.IniFormat)
    qtbot.addWidget(window,before_close_func=lambda w:setattr(w,"_dirty",False))
    window.show()
    window.open_rsd()
    p = window.plot.profile
    assert p.source.stream == "air:reflex:99"
    assert window.track_plot.source_reference(p) == "EPSG:32718"
    assert "time shifts not applied" in window.plot._base_notice
    assert "No GPS attached" not in window.plot._base_notice
    assert not window.plot.grab().isNull()
