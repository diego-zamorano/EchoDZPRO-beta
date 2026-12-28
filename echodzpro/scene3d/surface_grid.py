"""Sample an existing triangular surface on a bounded, georeferenced grid.

Pixel centres are sampled; this is not a new measurement or a terrain model.
"""
import math
import os
from pathlib import Path
import shutil
import tempfile

import numpy as np
from .geometry import SceneError


def sample_grid(vertices, faces, resolution, *, check=None, max_pixels=1_000_000,
                max_candidates=8_000_000, tolerance=1e-6):
    """Return Z and QC (0 uncovered, 1 valid, 2 conflicting), in raster order."""
    v=np.asarray(vertices, dtype=np.float64)
    f=np.asarray(faces)
    if (v.ndim!=2 or v.shape[1]!=3 or not len(v) or not np.isfinite(v).all()
            or f.ndim!=2 or f.shape[1]!=3 or not len(f)
            or not np.issubdtype(f.dtype,np.integer) or np.min(f)<0 or np.max(f)>=len(v)):
        raise SceneError('Invalid triangular surface geometry.')
    if isinstance(resolution,bool) or not np.isfinite(resolution) or resolution<=0:
        raise SceneError('Grid resolution must be a positive number of metres.')
    if type(max_pixels) is not int or max_pixels<1 or type(max_candidates) is not int or max_candidates<1:
        raise SceneError('Invalid grid budget.')
    check=check or (lambda:None);check()
    left=math.floor(float(v[:,0].min())/resolution)*resolution
    top=math.ceil(float(v[:,1].max())/resolution)*resolution
    width=max(1,math.ceil((float(v[:,0].max())-left)/resolution))
    height=max(1,math.ceil((top-float(v[:,1].min()))/resolution))
    if width*height>max_pixels:raise SceneError('Grid exceeds the pixel budget; use a coarser resolution.')
    z=np.full((height,width),np.nan,dtype=np.float64)
    qc=np.zeros((height,width),dtype=np.uint8)
    candidates=0
    for i,face in enumerate(f):
        if i%64==0:check()
        p=v[face]; x=p[:,0]; y=p[:,1]
        det=(y[1]-y[2])*(x[0]-x[2])+(x[2]-x[1])*(y[0]-y[2])
        if abs(det)<=1e-15:continue
        c0=max(0,math.ceil((x.min()-left)/resolution-0.5));c1=min(width-1,math.floor((x.max()-left)/resolution-0.5))
        r0=max(0,math.ceil((top-y.max())/resolution-0.5));r1=min(height-1,math.floor((top-y.min())/resolution-0.5))
        if c1<c0 or r1<r0:continue
        candidates+=(r1-r0+1)*(c1-c0+1)
        if candidates>max_candidates:raise SceneError('Grid sampling exceeds the work budget; use a coarser resolution.')
        xx=left+(np.arange(c0,c1+1)+0.5)*resolution
        yy=top-(np.arange(r0,r1+1)+0.5)*resolution
        a=((y[1]-y[2])*(xx[None,:]-x[2])+(x[2]-x[1])*(yy[:,None]-y[2]))/det
        b=((y[2]-y[0])*(xx[None,:]-x[2])+(x[0]-x[2])*(yy[:,None]-y[2]))/det
        c=1-a-b
        inside=(a>=-1e-10)&(b>=-1e-10)&(c>=-1e-10)
        values=a*p[0,2]+b*p[1,2]+c*p[2,2]
        zz=z[r0:r1+1,c0:c1+1];qq=qc[r0:r1+1,c0:c1+1]
        conflict=inside&(qq==1)&(np.abs(zz-values)>tolerance)
        fresh=inside&(qq==0);zz[fresh]=values[fresh];qq[fresh]=1
        zz[conflict]=np.nan;qq[conflict]=2
    check()
    return z,qc,(left,top,float(resolution))


def export_grid(vertices, faces, path, *, resolution, crs, vertical_reference,
                provenance, check=None):
    """Atomically write and verify a GeoTIFF, with explicit source and QC."""
    import rasterio
    from rasterio.crs import CRS
    from rasterio.transform import from_origin
    from pyproj import CRS as PyCRS
    for value in (vertical_reference,provenance):
        if not isinstance(value,str) or not value.strip() or len(value)>4096:
            raise SceneError('Vertical reference and provenance are required.')
    try:
        parsed=PyCRS.from_user_input(crs)
        if not parsed.is_projected or len(parsed.axis_info)<2 or any(
                not math.isclose(a.unit_conversion_factor,1.,abs_tol=1e-12) for a in parsed.axis_info[:2]):
            raise ValueError('metric projected CRS required')
        output_crs=CRS.from_wkt(parsed.to_wkt())
    except Exception as exc:raise SceneError('A known projected metric horizontal CRS is required.') from exc
    target=Path(path)
    if target.suffix.lower() not in ('.tif','.tiff'):raise SceneError('GeoTIFF filename must end in .tif or .tiff.')
    check=check or (lambda:None)
    z,qc,(left,top,step)=sample_grid(vertices,faces,resolution,check=check)
    if shutil.disk_usage(target.parent).free < z.size*24+32*1024**2:
        raise SceneError('Insufficient free space to export the grid safely.')
    transform=from_origin(left,top,step,step)
    temp=None
    try:
        with tempfile.NamedTemporaryFile(prefix='.echodzpro-',suffix='.tif',dir=target.parent,delete=False) as stream:
            temp=Path(stream.name)
        with rasterio.open(temp,'w',driver='GTiff',height=z.shape[0],width=z.shape[1],count=2,
                           dtype='float64',crs=output_crs,transform=transform,nodata=np.nan,compress='deflate') as dst:
            dst.write(z,1);dst.write(qc.astype(np.float64),2)
            dst.set_band_description(1,'Interpolated surface Z (m)')
            dst.set_band_description(2,'QC: 0 uncovered, 1 valid, 2 conflicting')
            dst.update_tags(vertical_reference=vertical_reference.strip(),provenance=provenance.strip(),
                interpretation='Interpolated mesh sampled at pixel centres; not original measurements. Narrow gaps can be missed.',
                vertical_exaggeration_applied='false',coordinate_units='m')
        check()
        with rasterio.open(temp) as src:
            if (src.crs!=output_crs or src.transform!=transform or src.count!=2 or
                    not np.array_equal(src.read(1),z,equal_nan=True) or
                    not np.array_equal(src.read(2),qc) or src.tags().get('vertical_reference')!=vertical_reference.strip()):
                raise SceneError('GeoTIFF read-back verification failed.')
        check();os.replace(temp,target);temp=None
    finally:
        if temp is not None:temp.unlink(missing_ok=True)
    return {'valid_pixels':int(np.count_nonzero(qc==1)),'conflicting_pixels':int(np.count_nonzero(qc==2))}
