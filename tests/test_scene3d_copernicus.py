import io
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError

import numpy as np
import pytest
import rasterio
from rasterio.io import MemoryFile
from rasterio.transform import from_bounds

from echodzpro.readers.io import CancellationToken, Cancelled
from echodzpro.scene3d.copernicus import (
    DEMError, DEMLimits, VERTICAL_REFERENCE, acquire, extract_terrain, tile_name, tile_url,
    tiles_for_bounds,
)
from echodzpro.scene3d.terrain import load_terrain


def tile_bytes(south=-51, west=-73):
    with MemoryFile() as mem:
        with mem.open(driver="GTiff", height=8, width=8, count=1,
                      dtype="float32", crs="EPSG:4326",
                      transform=from_bounds(west, south, west + 1, south + 1, 8, 8)) as dst:
            dst.write(np.ones((1, 8, 8), dtype="float32"))
        return mem.read()


class Response(io.BytesIO):
    def __init__(self, content, length=None):
        super().__init__(content)
        self.headers = {} if length is None else {"Content-Length": str(length)}


class Opener:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    def open(self, request, timeout):
        self.calls.append((request.full_url, timeout))
        value = self.outcomes.pop(0)
        if isinstance(value, Exception):
            raise value
        return Response(value, len(value))


BOUNDS = (-72.8, -50.9, -72.1, -50.1)


def test_coverage_edges_and_antimeridian():
    assert tiles_for_bounds(BOUNDS) == ((-51, -73),)
    assert tiles_for_bounds((179.5, -1, -179.5, 0)) == ((-1, 179), (-1, -180))
    assert tiles_for_bounds((0, 0, 1, 1)) == ((0, 0),)
    with pytest.raises(DEMError):
        tiles_for_bounds((-100, -50, -90, -40), 16)
    with pytest.raises(ValueError):
        tiles_for_bounds((0, 0, 1, float("nan")))


def test_tile_naming():
    assert tile_name(-51, -73, 30) == "Copernicus_DSM_COG_10_S51_00_W073_00_DEM"
    assert tile_name(0, 0, 90) == "Copernicus_DSM_COG_30_N00_00_E000_00_DEM"
    assert tile_url(-51, -73, 30).startswith("https://copernicus-dem-30m.s3.amazonaws.com/")


def test_download_and_cache_hit(tmp_path):
    data = tile_bytes()
    opener = Opener([data])
    calls = []
    result = acquire(BOUNDS, tmp_path, opener=opener, progress=lambda *a: calls.append(a))
    assert not result.missing and len(result.tiles) == 1
    assert result.vertical_reference == VERTICAL_REFERENCE
    assert result.tiles[0].path.read_bytes() == data
    assert not result.tiles[0].from_cache
    assert calls == [(1, 1, "Copernicus DEM")]
    assert acquire(BOUNDS, tmp_path, opener=Opener([])).tiles[0].from_cache


def test_missing_30_falls_back_to_90_and_both_missing_reported(tmp_path):
    missing = lambda: HTTPError("https://example.org", 404, "missing", {}, None)
    opener = Opener([missing(), tile_bytes()])
    result = acquire(BOUNDS, tmp_path / "one", opener=opener)
    assert result.tiles[0].resolution_m == 90
    assert len(opener.calls) == 2
    result = acquire(BOUNDS, tmp_path / "two", opener=Opener([missing(), missing()]))
    assert result.tiles == () and result.missing == ((-51, -73),)


def test_oversize_and_bad_geotiff_never_installed(tmp_path):
    data = tile_bytes()
    limits = DEMLimits(max_tile_bytes=100, max_total_bytes=100)
    with pytest.raises(DEMError):
        acquire(BOUNDS, tmp_path, opener=Opener([data]), limits=limits)
    with pytest.raises(DEMError):
        acquire(BOUNDS, tmp_path, opener=Opener([b"not a TIFF"]))
    assert list(tmp_path.iterdir()) == []


def test_invalid_existing_cache_is_not_overwritten(tmp_path):
    target = tmp_path / (tile_name(-51, -73, 30) + ".tif")
    target.write_bytes(b"keep")
    with pytest.raises(DEMError):
        acquire(BOUNDS, tmp_path, opener=Opener([tile_bytes()]))
    assert target.read_bytes() == b"keep"


def test_cancel_during_transfer_cleans_temporary_file(tmp_path):
    token = CancellationToken()

    class CancelResponse(Response):
        def read1(self, size=-1):
            data = super().read1(size)
            token.cancel()
            return data

    class CancelOpener:
        def open(self, request, timeout):
            return CancelResponse(tile_bytes())

    with pytest.raises(Cancelled):
        acquire(BOUNDS, tmp_path, opener=CancelOpener(), token=token)
    assert list(tmp_path.iterdir()) == []


def test_wrong_tile_bounds_rejected(tmp_path):
    with pytest.raises(DEMError, match="bounds"):
        acquire(BOUNDS, tmp_path, opener=Opener([tile_bytes(-52, -73)]))
    assert list(tmp_path.iterdir()) == []


def test_extract_bounded_tile_preserves_nodata_and_source(tmp_path):
    data = tile_bytes()
    tile = acquire(BOUNDS, tmp_path / "cache", opener=Opener([data])).tiles[0]
    # Introduce a single known void into a synthetic cached tile.
    with rasterio.open(tile.path, "r+") as src:
        array = src.read(1)
        array[1, 1] = -9999
        src.write(array, 1)
        src.nodata = -9999
    original = tile.path.read_bytes()
    extract = extract_terrain(tile, BOUNDS, tmp_path / "work", output_shape=(3, 3))
    assert tile.path.read_bytes() == original
    with rasterio.open(extract.path) as result:
        assert result.shape == (3, 3)
        assert result.crs.to_epsg() == 4326
        assert result.units == ("m",)
        assert result.read(1, masked=True).mask.any()
        assert result.tags()["VERTICAL_REFERENCE"] == VERTICAL_REFERENCE
    assert extract.shape == (3, 3)
    assert all(value > 0 for value in extract.pixel_size_degrees)


def test_extract_rejects_upsampling_and_nonoverlap(tmp_path):
    tile = acquire(BOUNDS, tmp_path / "cache", opener=Opener([tile_bytes()])).tiles[0]
    with pytest.raises(DEMError, match="upsample"):
        extract_terrain(tile, BOUNDS, tmp_path / "work", output_shape=(100, 100))
    with pytest.raises(DEMError, match="overlap"):
        extract_terrain(tile, (10, 10, 11, 11), tmp_path / "work", output_shape=(2, 2))
    assert not (tmp_path / "work").exists()


def test_extract_cancelled_without_output(tmp_path):
    tile = acquire(BOUNDS, tmp_path / "cache", opener=Opener([tile_bytes()])).tiles[0]
    token = CancellationToken()
    token.cancel()
    with pytest.raises(Cancelled):
        extract_terrain(tile, BOUNDS, tmp_path / "work", output_shape=(2, 2), token=token)
    assert not (tmp_path / "work").exists()


def test_extract_is_compatible_with_terrain_mesh(tmp_path):
    tile = acquire(BOUNDS, tmp_path / "cache", opener=Opener([tile_bytes()])).tiles[0]
    extract = extract_terrain(tile, BOUNDS, tmp_path / "work", output_shape=(3, 3))
    scene = SimpleNamespace(origin_lon=-72.5, origin_lat=-50.5, local_crs="EPSG:32718")
    mesh = load_terrain(extract.path, scene, vertical_unit="m")
    assert mesh.shape == (3, 3)
    assert len(mesh.faces) == 8
    np.testing.assert_allclose(mesh.vertices[:, 2], 1)


def test_transfer_deadline_cleans_incomplete_file(tmp_path, monkeypatch):
    clock = iter([0.0, 0.1, 2.0])
    monkeypatch.setattr("echodzpro.scene3d.copernicus.time.monotonic", lambda: next(clock))
    with pytest.raises(DEMError, match="deadline"):
        acquire(BOUNDS, tmp_path, opener=Opener([tile_bytes()]),
                limits=DEMLimits(max_transfer_seconds=1))
    assert list(tmp_path.iterdir()) == []
