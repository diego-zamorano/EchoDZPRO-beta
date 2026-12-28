"""Sample a local georeferenced RGB(A) image on a terrain mesh.

This is a display texture, not a modification of the DEM or its elevations.
No geographic positions, colour bands, or missing pixels are interpolated.
"""
from numbers import Integral

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError

from .geometry import SceneError


def sample_terrain_imagery(path, terrain, scene, *, max_work_bytes=256 * 1024**2, check=None,
                           include_face_coverage=False):
    """Return read-only uint8 RGBA per terrain vertex, transparent outside imagery.

    The source must be an 8-bit RGB or RGBA GeoTIFF (bands 1-3 RGB, optional
    band 4 alpha) with an explicit horizontal CRS. Samples use the containing
    raster pixel (nearest neighbour), preserving masks, alpha, and raster gaps.
    A bounded full-image read avoids unpredictable I/O and allocations; users
    must crop oversized images externally. No vertical transform is performed.
    With include_face_coverage, also return a conservative boolean mask per
    terrain face. It uses projected corner, edge and centre samples and a
    padded source-pixel bounding box; it can leave valid imagery neutral and
    is a visual approximation under nonlinear CRS transformations.
    ``check`` is called around I/O and computation, and can raise to cancel.
    """
    if not isinstance(max_work_bytes, Integral) or isinstance(max_work_bytes, bool) or max_work_bytes < 4096:
        raise SceneError('Invalid imagery working-memory budget.')
    if scene.origin_lon is None or scene.origin_lat is None:
        raise SceneError('A geographic scene CRS is required for imagery.')
    vertices = np.asarray(terrain.vertices)
    if vertices.ndim != 2 or vertices.shape[1] != 3:
        raise SceneError('Terrain vertices must be an N by 3 array.')
    check = check or (lambda: None)
    check()
    try:
        with rasterio.open(path) as dataset:
            if not dataset.crs or dataset.count not in (3, 4):
                raise SceneError('Imagery requires an assigned CRS and three RGB or four RGBA bands.')
            if any(dtype != 'uint8' for dtype in dataset.dtypes):
                raise SceneError('Imagery bands must be 8-bit RGB or RGBA.')
            pixels = dataset.width * dataset.height
            faces=np.asarray(terrain.faces) if include_face_coverage else None
            if include_face_coverage and (faces.ndim!=2 or faces.shape[1]!=3 or faces.dtype.kind not in 'iu'
                    or (faces.size and (faces.min()<0 or faces.max()>=len(vertices)))):
                raise SceneError('Invalid terrain face indices.')
            face_bytes=0 if faces is None else len(faces)*16
            if pixels * (dataset.count * 2 + 2 + (9 if include_face_coverage else 0)) + len(vertices) * 128 + face_bytes > max_work_bytes:
                raise SceneError('Imagery exceeds the working-memory budget; use a smaller image.')
            transform = Transformer.from_crs(CRS.from_user_input(scene.local_crs),
                                             CRS.from_user_input(dataset.crs), always_xy=True,
                                             allow_ballpark=False, only_best=True)
            valid = np.isfinite(vertices[:, :2]).all(axis=1)
            x = np.full(len(vertices), np.nan)
            y = np.full(len(vertices), np.nan)
            x[valid], y[valid] = transform.transform(vertices[valid, 0], vertices[valid, 1], errcheck=False)
            inverse = ~dataset.transform
            col = inverse.a * x + inverse.b * y + inverse.c
            row = inverse.d * x + inverse.e * y + inverse.f
            valid &= np.isfinite(col) & np.isfinite(row)
            valid &= (col >= 0) & (col < dataset.width) & (row >= 0) & (row < dataset.height)
            idx = np.flatnonzero(valid)
            cols = np.floor(col[idx]).astype(np.intp)
            rows = np.floor(row[idx]).astype(np.intp)
            check()
            pixels_data = dataset.read(masked=True)
            check()
            rgb = np.zeros((len(vertices), 4), dtype=np.uint8)
            if len(idx):
                samples = pixels_data[:, rows, cols]
                pixel_valid = ~np.ma.getmaskarray(samples).any(axis=0)
                target = idx[pixel_valid]
                rgb[target, :3] = samples.data[:3, pixel_valid].T
                rgb[target, 3] = samples.data[3, pixel_valid] if dataset.count == 4 else 255
            rgb.setflags(write=False)
            if include_face_coverage:
                invalid=np.ma.getmaskarray(pixels_data).any(axis=0)
                if dataset.count==4:invalid |= pixels_data.data[3]!=255
                coverage=_face_coverage(vertices,faces,transform,inverse,invalid,check)
                return rgb,coverage
            check()
            return rgb
    except (rasterio.errors.RasterioError, ProjError) as exc:
        raise SceneError(f'Cannot read or project imagery: {exc}') from exc


def _face_coverage(vertices,faces,transform,inverse,invalid,check):
    """Reject faces whose conservative projected pixel box touches NoData."""
    height,width=invalid.shape
    # Summed-area table permits bounded O(1) NoData tests per projected box.
    integral=np.zeros((height+1,width+1),dtype=np.uint32)
    np.cumsum(invalid,axis=0,dtype=np.uint32,out=integral[1:,1:])
    check()
    np.cumsum(integral[1:,1:],axis=1,dtype=np.uint32,out=integral[1:,1:])
    safe=np.zeros(len(faces),dtype=bool)
    for start in range(0,len(faces),2048):
        check();end=min(start+2048,len(faces));xy=np.asarray(vertices[faces[start:end],:2],dtype=float)
        samples=np.concatenate((xy,(xy+np.roll(xy,-1,axis=1))/2,xy.mean(axis=1,keepdims=True)),axis=1)
        x,y=transform.transform(samples[:,:,0],samples[:,:,1],errcheck=False)
        x,y=np.asarray(x),np.asarray(y)
        cols=inverse.a*x+inverse.b*y+inverse.c;rows=inverse.d*x+inverse.e*y+inverse.f
        finite=(np.isfinite(cols).all(axis=1)&np.isfinite(rows).all(axis=1)
                &(cols>=0).all(axis=1)&(cols<width).all(axis=1)
                &(rows>=0).all(axis=1)&(rows<height).all(axis=1))
        curvature=np.maximum(np.max(np.abs(cols[:,3:6]-(cols[:,:3]+np.roll(cols[:,:3],-1,axis=1))/2),axis=1),
                             np.max(np.abs(rows[:,3:6]-(rows[:,:3]+np.roll(rows[:,:3],-1,axis=1))/2),axis=1))
        ids=np.flatnonzero(finite)
        if not len(ids):continue
        pad=np.ceil(2*curvature[ids]).astype(np.int64)+1
        x0=np.floor(np.min(cols[ids],axis=1)).astype(np.int64)-pad
        y0=np.floor(np.min(rows[ids],axis=1)).astype(np.int64)-pad
        x1=np.floor(np.max(cols[ids],axis=1)).astype(np.int64)+pad+1
        y1=np.floor(np.max(rows[ids],axis=1)).astype(np.int64)+pad+1
        inside=(x0>=0)&(y0>=0)&(x1<=width)&(y1<=height)
        k=np.flatnonzero(inside)
        if len(k):
            counts=(integral[y1[k],x1[k]].astype(np.int64)-integral[y0[k],x1[k]].astype(np.int64)
                    -integral[y1[k],x0[k]].astype(np.int64)+integral[y0[k],x0[k]].astype(np.int64))
            safe[start+ids[k]]=counts==0
    check();safe.setflags(write=False);return safe
