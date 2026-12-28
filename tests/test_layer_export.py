from dataclasses import replace
import json
import struct

import numpy as np
import pytest

from echodzpro.layer_export import export_layer
from echodzpro.processing import Operation
from echodzpro.readers.bubbles_txt import read_bubbles_txt
from echodzpro.readers.rsd_project import import_recording
from echodzpro.readers.seismic_extended import read_extended, reflex_header
from echodzpro.trace_qc import Selection
from test_bubbles_txt import make
from test_qt_main import window
from test_seismic_extended import reflex


def test_export_stops_at_selected_layer_and_preserves_geometry(tmp_path):
    source = make(tmp_path)
    original = source.read_bytes()
    entry = import_recording(source).project.entries[0]
    stack = entry.processing.add("Gain", .5).add("Gain", .5).add("Gain", .25)
    stack = stack.properties(1, visible=False).properties(2, visible=False)
    entry = replace(entry, processing=stack)

    output = export_layer(entry, 2, tmp_path / "layer.txt")
    result = read_bubbles_txt(output).profile
    np.testing.assert_array_equal(result.amplitudes, entry.profile.amplitudes * .5)
    np.testing.assert_array_equal(result.trace_axes[0].values, entry.profile.trace_axes[0].values)
    np.testing.assert_array_equal(result.record_ids, entry.profile.record_ids)
    assert source.read_bytes() == original
    with pytest.raises(FileExistsError):
        export_layer(entry, 0, source)
    with pytest.raises(ValueError, match="CRS"):
        export_layer(entry, 2, tmp_path / "referenced.txt", source_crs="EPSG:4326")
    sgy = export_layer(entry, 2, tmp_path / "layer.sgy", source_crs="EPSG:4326")
    result = read_extended(sgy)
    assert result.coordinates.crs == "EPSG:4326"
    np.testing.assert_array_equal(result.amplitudes, entry.profile.amplitudes * .5)


def test_reflex_pair_roundtrip_and_existing_partner_protection(tmp_path):
    source, param = reflex(tmp_path)
    entry = import_recording(source).project.entries[0]
    entry = replace(entry, processing=entry.processing.add("Gain", 2))
    before = source.read_bytes(), param.read_bytes()
    output = export_layer(entry, 1, tmp_path / "layer.DAT")
    result = read_extended(output)
    np.testing.assert_array_equal(result.amplitudes, entry.profile.amplitudes * 2)
    assert reflex_header(output).read_bytes() == before[1]
    assert (source.read_bytes(), param.read_bytes()) == before
    existing = tmp_path / "occupied.PAR"
    existing.write_bytes(b"keep me")
    with pytest.raises(FileExistsError):
        export_layer(entry, 1, tmp_path / "occupied.DAT")
    assert existing.read_bytes() == b"keep me"
    assert not (tmp_path / "occupied.DAT").exists()


def test_qc_mask_requires_segy(tmp_path):
    source, _ = reflex(tmp_path)
    entry = import_recording(source).project.entries[0]
    exclusion = Selection.select(entry.profile, "Exclude record", 0, example=1)
    entry = replace(entry, processing=entry.processing.add(Operation.EXCLUDE, exclusion))
    output = export_layer(entry, 1, tmp_path / "masked.sgy")
    result = read_extended(output)
    assert not result.valid_mask[:, 1].any()
    assert result.valid_mask[:, (0, 2)].all()
    with pytest.raises(ValueError, match="NoData"):
        export_layer(entry, 1, tmp_path / "masked.DAT")
    assert not (tmp_path / "masked.DAT").exists()
    assert not (tmp_path / "masked.PAR").exists()


def test_radar_text_is_self_describing_and_preserves_missing_samples(tmp_path):
    source = tmp_path / "radar.txt"
    source.write_bytes(
        b"TRAZA T180025.00 S3435.69895 W07021.55442 Z3199.5 0x000000010000000200000003\n"
        b"TRAZA T180027.00 S3435.69894 W07021.55441 Z3199.5 0xFFFFFFFE00000004\n")
    entry = import_recording(source, dat_options={"samples": 3, "dt_ns": 12.5}).project.entries[0]
    entry = replace(entry, processing=entry.processing.add("Gain", .5))
    path = export_layer(entry, 1, tmp_path / "table.txt", source_crs="EPSG:4326")
    with path.open(encoding="utf-8") as stream:
        header = json.loads(stream.readline().removeprefix("# "))
        rows = [line.split("\t") for line in stream]
    assert header["format"] == "EchoDZPRO radar trace table"
    assert header["modality"] == "GPR"
    assert header["time_ns"] == [0, 12.5, 25]
    assert header["geometry"]["coordinates"]["crs"] == "EPSG:4326"
    assert header["geometry"]["coordinates"]["x"] == entry.profile.coordinates.x.tolist()
    assert [int(row[0]) for row in rows] == entry.profile.record_ids.tolist()
    decoded = np.array([[float(value) for value in row[1:]] for row in rows]).T
    np.testing.assert_array_equal(decoded, entry.profile.amplitudes * .5)
    npz = export_layer(entry, 1, tmp_path / "table.npz", source_crs="EPSG:4326")
    with np.load(npz, allow_pickle=False) as data:
        np.testing.assert_array_equal(data["time_ns"], header["time_ns"])
        np.testing.assert_array_equal(data["processed"], decoded)
        np.testing.assert_array_equal(data["processed_valid"], np.isfinite(decoded))
        assert json.loads(data["metadata_json"].item())["source_crs"] == "EPSG:4326"
    sgy = export_layer(entry, 1, tmp_path / "radar.sgy", source_crs="EPSG:4326")
    with sgy.open("rb") as stream:
        # Independent SEG-Y field check using the published one-based offsets.
        stream.seek(3273 - 1)
        assert struct.unpack(">d", stream.read(8))[0] == .0125
        stream.seek(3225 - 1)
        assert struct.unpack(">H", stream.read(2))[0] == 6
        stream.seek(3501 - 1)
        assert stream.read(2) == b"\x02\x01"
        stream.seek(3505 - 1)
        records, = struct.unpack(">h", stream.read(2))
        assert records >= 2
        stream.seek(3521 - 1)
        first_trace = struct.unpack(">Q", stream.read(8))[0]
        assert first_trace == 3600 + 3200 * records
        stream.seek(first_trace - 3200)
        end_text = stream.read(3200)
        assert end_text[:80].strip() == b"((SEG: EndText))"
        assert not end_text[80:].strip()
        stream.seek(first_trace + 240 + 145 - 1)
        assert struct.unpack(">d", stream.read(8))[0] == .0125
        stream.seek(first_trace + 480)
        assert struct.unpack(">3d", stream.read(24)) == (.5, 1., 1.5)
    result = import_recording(sgy).project.entries[0].profile
    assert result.modality == "GPR" and result.coordinates.crs == "EPSG:4326"
    np.testing.assert_array_equal(result.sample_axes[0].values, header["time_ns"])
    np.testing.assert_array_equal(result.valid_mask, np.isfinite(decoded))
    np.testing.assert_array_equal(result.amplitudes[result.valid_mask], decoded[result.valid_mask])


def test_radar_reflex_preserves_complete_trace_headers_and_time(tmp_path):
    from echodzpro.readers.radar_reflex import read_radar

    path, header = reflex(tmp_path, modern=True, processed=True)
    raw = bytearray(header.read_bytes())
    raw[13 * 21 + 1:13 * 21 + 3] = b"ns"
    struct.pack_into("<dd", raw, 420 + 18 * 4 + 8, 2.5, 10.)
    header.write_bytes(raw)
    with path.open("wb") as data:
        for j in range(3):
            trace_header = bytearray(154)
            struct.pack_into("<ii", trace_header, 0, j + 1, 4)
            struct.pack_into("<f", trace_header, 34, (j + 1) * 2.5)
            data.write(trace_header)
            data.write(np.arange(j, j + 5, dtype="<f4").tobytes())
    entry = import_recording(path).project.entries[0]
    original = path.read_bytes()
    result = read_radar(export_layer(entry, 0, tmp_path / "copy.01T"))
    assert result.trace_headers == entry.profile.trace_headers
    assert result.header_sha256 == entry.profile.companion_sha256
    np.testing.assert_array_equal(result.profile.amplitudes, entry.profile.amplitudes)
    np.testing.assert_array_equal(result.profile.sample_axes[0].values, [0, 2.5, 5, 7.5, 10])
    assert path.read_bytes() == original
    from echodzpro.projects import save_project
    from echodzpro.readers.rsd_project import reopen_rsd
    merged = export_layer(entry, 0, tmp_path / "embedded.sgy")
    project = import_recording(merged).project
    saved = save_project(project, tmp_path / "embedded.echo")
    reopened = reopen_rsd(saved, mixed=True).project.entries[0].profile
    assert reopened.trace_headers == entry.profile.trace_headers
    assert reopened.companion_sha256 == entry.profile.companion_sha256
    np.testing.assert_array_equal(reopened.sample_axes[0].values, entry.profile.sample_axes[0].values)


def test_layer_menu_targets_clicked_row(window, qtbot, monkeypatch):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QMenu

    window.open_demo()
    window.profiles.setCurrentRow(4)
    panel = window.processing_panel
    panel.command(lambda stack: stack.add("Gain", .5).add("Gain", 2.))
    qtbot.wait(10)
    selected = panel.widget.item(1)
    assert panel.widget.currentItem() is not selected
    expected = panel.history().current.layers[0].id
    called = []
    monkeypatch.setattr(panel, "export_layer", lambda entry, layer: called.append((entry.id, layer)))
    def invoke():
        menu = panel.widget.findChild(QMenu)
        menu.close()
        action, = menu.actions()
        assert action.isEnabled() and action.text() == "Export"
        action.trigger()
    QTimer.singleShot(50, invoke)
    panel.widget.customContextMenuRequested.emit(panel.widget.visualItemRect(selected).center())
    assert called == [(window.session.active.id, expected)]
