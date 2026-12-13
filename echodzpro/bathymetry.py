"""SideVu ground sampling with explicitly transducer-relative bathymetry."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import numpy as np
from pyproj import CRS


@dataclass(frozen=True)
class DepthGrid:
    values: np.ndarray
    inverse: object
    sha256: str

    def depth(self,x,y):
        u,v = self.inverse * (x,y)
        inside = (u>=0)&(v>=0)&(u<self.values.shape[1])&(v<self.values.shape[0])
        z = np.full(u.shape,np.nan)
        z[inside] = self.values[v[inside].astype(int),u[inside].astype(int)]
        return z


def load_depth_grid(path,target,token):
    import rasterio
    path = Path(path).resolve(strict=True)
    stat = path.stat()
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1024**2),b""):
            token.check()
            digest.update(block)
    with rasterio.open(path,driver="GTiff") as src:
        if src.count != 1 or src.width*src.height > 16_777_216:
            raise ValueError("Use a single-band depth GeoTIFF of at most 16,777,216 cells.")
        if not src.crs or not CRS.from_user_input(src.crs).equals(target):
            raise ValueError("Bathymetry must use the plan's projected CRS.")
        if src.tags().get("DEPTH_REFERENCE") != "TRANSDUCER" or src.units[0] != "m":
            raise ValueError("Expected DEPTH_REFERENCE=TRANSDUCER and band units m.")
        if not np.isfinite(tuple(src.transform)).all() or src.transform.is_degenerate or src.transform.is_identity:
            raise ValueError("Missing or invalid bathymetry transform.")
        if src.dtypes[0].startswith("complex"):
            raise ValueError("Depth values must be real.")
        values = np.empty(src.shape,dtype=float)
        for start in range(0,src.height,128):
            token.check()
            end = min(start+128,src.height)
            a = src.read(1,window=((start,end),(0,src.width)),masked=True,out_dtype="float64")
            values[start:end] = a.filled(np.nan)*src.scales[0]+src.offsets[0]
        inverse = ~src.transform
    after = path.stat()
    if (stat.st_size,stat.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):
        raise ValueError("Bathymetry changed while reading.")
    values[~np.isfinite(values)|(values<=0)] = np.nan
    values.setflags(write=False)
    return DepthGrid(values,inverse,digest.hexdigest())
