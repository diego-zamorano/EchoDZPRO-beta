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
