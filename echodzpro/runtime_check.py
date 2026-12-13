"""Offline checks for the scientific libraries bundled with Windows builds."""


def check_runtime():
    import numpy as np
    from pyproj import Transformer
    from rasterio.io import MemoryFile
    from rasterio.transform import from_origin
    from echodzpro.filters1d import apply

    x, y = Transformer.from_crs(4326, 32718, always_xy=True).transform(-75, 0)
    if abs(x - 500000) > .001 or abs(y - 10000000) > .001 or not np.isfinite([x,y]).all():
        raise RuntimeError("UTM zone 18S projection check failed")
    t = np.arange(8000) / 8000
    tones = np.cos(2*np.pi*t[:,None]*[40,400,1200])
    signal = apply("FFT Band-pass", (100,700,10), 8000, tones)
    if not np.allclose(signal[800:-800], tones[800:-800]*[0,1,0], atol=.02):
        raise RuntimeError("Band-pass check failed")
    transform = from_origin(x, y, 1, 1)
    with MemoryFile() as mem:
        with mem.open(driver="GTiff", width=3, height=len(t), count=1,
                      crs="EPSG:32718", transform=transform, dtype="float64") as dst:
            dst.write(signal, 1)
        with mem.open() as src:
            if (src.crs.to_epsg() != 32718 or src.transform != transform
                    or not np.array_equal(src.read(1), signal)):
                raise RuntimeError("GeoTIFF round trip failed")
    print("Band-pass, UTM 18S and GeoTIFF OK")
    from pathlib import Path
    from tempfile import TemporaryDirectory
    import rasterio
    from pyproj import CRS
    from echodzpro import filter_presets
    from echodzpro.bathymetry import load_depth_grid
    from echodzpro.processing import Stack, Operation
    from echodzpro.readers.io import CancellationToken
    with TemporaryDirectory(prefix="EchoDZPRO check ") as folder:
        preset = Path(folder) / "test.efilters.json"
        stack = Stack().add(Operation.FFT_BP, (100, 700, 10))
        preset.write_bytes(filter_presets.encode(stack))
        if filter_presets.read(preset) != stack:
            raise RuntimeError("Filter preset round trip failed")
        path = Path(folder) / "depth.tif"
        with rasterio.open(path, "w", driver="GTiff", width=2, height=1, count=1,
                           crs="EPSG:32718", transform=transform, dtype="float32", nodata=-1) as dst:
            dst.write(np.array([[3, -1]], dtype="float32"), 1)
            dst.set_band_unit(1, "m")
            dst.update_tags(DEPTH_REFERENCE="TRANSDUCER")
        grid = load_depth_grid(path, CRS.from_epsg(32718), CancellationToken())
        depths = grid.depth(x + np.array([.5, 1.5, 2.5]), np.full(3, y-.5))
        if not np.array_equal(depths, [3, np.nan, np.nan], equal_nan=True):
            raise RuntimeError("Bathymetry coverage check failed")
    print("Filter preset and bathymetry OK")
    from echodzpro import radar_filters as radar
    traces = np.sin(2*np.pi*np.arange(4096)[:,None]*np.array([1.,10.,30.])/80)
    result = radar.apply(radar.BAND,(3,20,1),80e6,traces)
    if not np.allclose(result[512:-512],traces[512:-512]*[0,1,0],atol=.005):
        raise RuntimeError("GPR passband failed")
    raw = np.array([2.,2.,np.nan,-3.,-3.])[:,None]
    result = radar.apply(radar.DEWOW,(200,),80e6,raw)
    if not np.array_equal(result[:,0],[0.,0.,np.nan,0.,0.],equal_nan=True):
        raise RuntimeError("GPR missing-sample check failed")
    print("GPR MHz passband and Dewow OK")

    from echodzpro.domain import Profile, SourceIdentity, Axis
    from echodzpro.picking.catalog import PickingCatalog
    from echodzpro.picking.unified import radar_smart
    a = np.zeros((64,21),dtype=np.float32)
    a[20,:] = -5
    a[40,:] = 25
    a[18:,10] = np.nan
    p = Profile(source=SourceIdentity("a"*64,"gpr:txt"),modality="GPR",amplitudes=a,
                record_ids=np.arange(1,22),amplitude_unit="count",
                sample_axes=[Axis("two_way_time",np.arange(64)*12.5,"ns")])
    c = PickingCatalog(p).edit(1,radar_smart(p,[(0,20),(20,20)]))
    values = c.project(1)[0]
    if c.unit != "ns" or not np.isnan(values[10]) or not np.allclose(np.delete(values,10),250):
        raise RuntimeError("Radar picking failed")
    print("Radar picking in ns OK")

    from pathlib import Path
    from tempfile import TemporaryDirectory
    from echodzpro.radar_products import export_radar
    with TemporaryDirectory() as tmp:
        path = export_radar(p, Path(tmp)/"grid.npz")
        with np.load(path, allow_pickle=False) as archive:
            if not np.array_equal(archive["original"],a,equal_nan=True) or archive["time_ns"][20]!=250:
                raise RuntimeError("GPR array readback failed")
    print("GPR NPZ readback OK")

    from echodzpro.filter_examples import CHOICES,example,settings
    from echodzpro.filter_guide import GUIDE,explain
    for op in CHOICES:
        if not GUIDE[op] or not all(explain(op,label) for label in settings(op)[0]):
            raise RuntimeError(f"Incomplete guide for {op}")
        a,b,_ = example(op)
        if a.shape!=b.shape or not np.isfinite(b).any() or np.allclose(a,b,equal_nan=True):
            raise RuntimeError(f"Filter example failed for {op}")
    print("Interactive filter examples OK",len(CHOICES))
