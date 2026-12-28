import csv
import hashlib
import json
import os
from pathlib import Path
import struct

import numpy as np
import pytest
from PIL import Image

from echodzpro import radar_filters, radar_products
from echodzpro.domain import Axis, Modality, NativeCoordinates, Profile, SourceIdentity
from echodzpro.picking import Pick, PickingCatalog
from echodzpro.processing import Stack
from echodzpro.products import export_interpretation
from echodzpro.readers.io import Cancelled, CancellationToken


@pytest.fixture
def section(tmp_path):
    source = tmp_path / "line.ad2.bin"
    raw = np.array([[0, -7, 1], [6, 400, 2], [10, -3, 3], [16, 5, 4]], dtype="<f4")
    raw.T.tofile(source)
    valid = np.ones(raw.shape, dtype=bool)
    valid[1, 1] = False
    profile = Profile(source=SourceIdentity(hashlib.sha256(source.read_bytes()).hexdigest(), "air:ad2"),
                      modality=Modality.AIRBORNE, amplitudes=raw, valid_mask=valid,
                      record_ids=[3, 11, 15], amplitude_unit="native Float32",
                      sample_axes=[Axis("two_way_time", [-5., -2.5, 0., 2.5], "ns", "instrument start")],
                      coordinates=NativeCoordinates([12., 14., 15.], [31., 41., 57.], x_unit="m", y_unit="m",
                                                    z=[125., 123., 130.], z_unit="m"),
                      navigation_sha256="a" * 64)
    return source, profile


def test_airborne_segy_preserves_navigation_and_rejects_nonuniform_time(section, tmp_path):
    from echodzpro.layer_export import export_layer
    from echodzpro.projects.model import Entry
    from echodzpro.readers.rsd_project import import_recording

    source, profile = section
    entry = Entry("test", source, profile, PickingCatalog(profile))
    sgy = export_layer(entry, 0, tmp_path / "airborne.sgy", source_crs="EPSG:32718")
    restored = import_recording(sgy).project.entries[0].profile
    assert restored.navigation_sha256 == profile.navigation_sha256
    assert restored.coordinates.crs == "EPSG:32718"
    np.testing.assert_array_equal(restored.coordinates.z, profile.coordinates.z)
    irregular = Profile(
        source=profile.source, modality=profile.modality, amplitudes=profile.amplitudes,
        valid_mask=profile.valid_mask, record_ids=profile.record_ids,
        amplitude_unit=profile.amplitude_unit, coordinates=profile.coordinates,
        sample_axes=[Axis("two_way_time", [12.5, 15., 17.500001, 20.000001], "ns")],
    )
    entry = Entry("test", source, irregular, PickingCatalog(irregular))
    with pytest.raises(ValueError, match="uniform native time sampling"):
        export_layer(entry, 0, tmp_path / "irregular.sgy")
    assert not (tmp_path / "irregular.sgy").exists()


def test_airborne_section_round_trip(section, tmp_path, monkeypatch):
    source, p = section
    stack = Stack().add(radar_filters.MANUAL, (2,))
    export = radar_products.export_radar
    monkeypatch.setattr(radar_products, "BLOCK_CELLS", 4)
    arrays = export(p, tmp_path / "section.npz", stack=stack)
    expected = np.where(p.valid_mask, 2. * p.amplitudes, np.nan)
    with np.load(arrays, allow_pickle=False) as product:
        np.testing.assert_array_equal(product["original"], p.amplitudes)
        assert product["original"].dtype == p.amplitudes.dtype
        np.testing.assert_array_equal(product["valid"], p.valid_mask)
        np.testing.assert_array_equal(product["processed"], expected)
        np.testing.assert_array_equal(product["processed_valid"], p.valid_mask)
        np.testing.assert_array_equal(product["record_id"], [3, 11, 15])
        np.testing.assert_array_equal(product["time_ns"], [-5., -2.5, 0., 2.5])
        np.testing.assert_array_equal(product["x"], p.coordinates.x)
        np.testing.assert_array_equal(product["y"], p.coordinates.y)
        np.testing.assert_array_equal(product["z"], p.coordinates.z)
        assert product["horizontal_valid"].all() and product["z_valid"].all()
        info = json.loads(product["metadata_json"].item())
        assert info["processing"] == stack.dump()
        assert info["navigation_sha256"] == p.navigation_sha256
        assert info["source_crs"] is None and info["vertical_reference"] is None
    png = export(p, tmp_path / "section.png", stack=stack, levels=(-16., 32.), inverse=False)
    with Image.open(png) as image:
        assert image.size == (3, 4)
        np.testing.assert_array_equal(np.asarray(image)[..., 3] != 0, p.valid_mask)
        png_info = json.loads(image.info["EchoDZPRO"])
        assert png_info["records"] == [3, 11, 15]
        assert png_info["t0_ns"] == -5. and png_info["dt_ns"] == 2.5
        assert png_info["source_sha256"] == p.source.sha256 and png_info["stream"] == "air:ad2"
    assert hashlib.sha256(source.read_bytes()).hexdigest() == p.source.sha256
    with pytest.raises(FileExistsError):
        export(p, arrays)


def test_airborne_cancelled_export_keeps_source(section, tmp_path):
    source, p = section
    token = CancellationToken()
    dest = tmp_path / "section.npz"
    with pytest.raises(Cancelled):
        radar_products.export_radar(p, dest, token=token, progress=lambda *_: token.cancel())
    assert list(tmp_path.iterdir()) == [source]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == p.source.sha256


def test_reflexw_section_preserves_delay_metadata(section, tmp_path):
    _, p = section
    delays = [447.5, 0., 1367.5]
    headers = bytearray(154 * p.shape[1])
    for column, delay in enumerate(delays):
        struct.pack_into("<ii", headers, column * 154, int(p.record_ids[column]), p.shape[0] - 1)
        struct.pack_into("<f", headers, column * 154 + 34, delay)
    reflex = Profile(
        source=SourceIdentity(p.source.sha256, "air:reflex:99"),
        modality=p.modality, amplitudes=p.amplitudes, valid_mask=p.valid_mask,
        record_ids=p.record_ids, amplitude_unit=p.amplitude_unit, sample_axes=p.sample_axes,
        trace_headers=bytes(headers), companion_sha256="b" * 64,
    )
    npz = radar_products.export_radar(reflex, tmp_path / "reflex.npz")
    with np.load(npz, allow_pickle=False) as product:
        np.testing.assert_array_equal(product["time_ns"], p.sample_axes[0].values)
        np.testing.assert_array_equal(product["record_id"], p.record_ids)
        np.testing.assert_array_equal(product["original"], p.amplitudes)
        np.testing.assert_array_equal(product["valid"], p.valid_mask)
        np.testing.assert_array_equal(product["reflexw_delay_ns"], delays)
        assert product["reflexw_trace_headers"].shape == (3, 154)
        assert product["reflexw_trace_headers"].tobytes() == headers
        info = json.loads(product["metadata_json"].item())
    assert info["companion_sha256"] == reflex.companion_sha256
    assert info["vertical"].startswith("ReflexW stored sample time")
    assert info["reflexw_per_trace_delays_applied"] is False
    assert "No padding interpretation" in info["reflexw_padding"]
    png = radar_products.export_radar(reflex, tmp_path / "reflex.png", levels=(-16., 32.))
    with Image.open(png) as image:
        np.testing.assert_array_equal(np.asarray(image)[..., 3] != 0, p.valid_mask)
        png_info = json.loads(image.info["EchoDZPRO"])
    for key in ("vertical", "reflexw_per_trace_delays_applied", "reflexw_padding", "companion_sha256"):
        assert png_info[key] == info[key]


def test_real_processed_reflexw_delays_survive_export(tmp_path):
    root = os.environ.get("ECHODZPRO_AIR")
    if not root:
        pytest.skip("Requires the processed Cipreses T08 recording")
    from echodzpro.readers.radar_reflex import read_radar

    path = Path(root) / "Cipreses procesados reflex" / "CIPRE_T08_162732.99T"
    profile = read_radar(path).profile
    positions = [profile.shape[1] - 1, 0, profile.shape[1] // 2]
    subset = profile.take_traces(positions)
    expected_headers = []
    expected_delays = []
    with path.open("rb") as stream:
        for position in positions:
            stream.seek(position * (154 + 4 * profile.shape[0]))
            header = stream.read(154)
            expected_headers.append(header)
            expected_delays.append(struct.unpack_from("<f", header, 34)[0])
    assert any(expected_delays)
    dest = radar_products.export_radar(subset, tmp_path / "t08.npz")
    with np.load(dest, allow_pickle=False) as product:
        assert product["reflexw_trace_headers"].tobytes() == b"".join(expected_headers)
        np.testing.assert_array_equal(product["reflexw_delay_ns"], expected_delays)
        np.testing.assert_array_equal(product["time_ns"], profile.sample_axes[0].values)
        np.testing.assert_array_equal(product["record_id"], profile.record_ids[positions])


def test_airborne_interpretation_round_trip(section, tmp_path):
    _, p = section
    catalog = PickingCatalog(p).edit(1, [(p.key_at(0), Pick.for_profile(p,-2.5)), (p.key_at(2), Pick(2.5))])
    exported = export_interpretation(p, tmp_path / "horizons.csv", catalog=catalog)
    with exported.open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["record_id"] for row in rows] == ["3", "11", "15"]
    assert [row["value"] for row in rows] == ["-2.5", "", "2.5"]
    assert {row["unit"] for row in rows} == {"ns"}
    assert {row["source_crs"] for row in rows} == {""}
    assert {row["t0_ns"] for row in rows} == {"-5.0"}
    with pytest.raises(ValueError, match="verified CRS"):
        export_interpretation(p, tmp_path / "horizons.kmz", catalog=catalog)


def test_airborne_export_menu_with_surface_relative_view(tmp_path, qtbot, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
    from echodzpro.airborne_surface import SurfaceReference
    from echodzpro.readers.rsd_project import import_recording
    from echodzpro.ui.main import MainWindow

    source = tmp_path / "line.ad1.bin"
    np.arange(24, dtype="<f4").tofile(source)
    project = import_recording(source, dat_options={"samples": 8, "dt_ns": 2.5}).project
    entry = project.entries[0]
    project.set_surface_reference(entry.id, SurfaceReference(
        [entry.profile.key_at(i) for i in range(3)], [2.5, 5., 7.5]))
    window = MainWindow()
    qtbot.addWidget(window, before_close_func=lambda widget: setattr(widget, "_dirty", False))
    window.track_plot.set_provider("none")
    window.show()
    window.attach_project(project)
    window.actions["show_surface_relative"].trigger()
    assert window.plot.airborne_surface_active
    assert window.actions["export"].isEnabled()
    dest = tmp_path / "section.npz"

    def choose(parent, title, label, items, *args):
        assert title == "Export Airborne radar"
        assert "Airborne radar PNG (native grid)" in items
        assert "Acoustic display PNG" not in items
        return "Airborne radar arrays (NPZ)", True

    def warning(*args):
        pytest.fail(str(args[1:]))

    monkeypatch.setattr(QInputDialog, "getItem", choose)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(dest), ""))
    monkeypatch.setattr(QMessageBox, "warning", warning)
    window.actions["export"].trigger()
    with np.load(dest, allow_pickle=False) as arrays:
        np.testing.assert_array_equal(arrays["time_ns"], np.arange(8) * 2.5)
        np.testing.assert_array_equal(arrays["original"], entry.profile.amplitudes)
    assert window.plot.airborne_surface_active
