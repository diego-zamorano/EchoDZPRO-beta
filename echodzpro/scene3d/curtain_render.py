"""Render validated curtain faces without constructing geometry over gaps."""
import numpy as np
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
from vtkmodules.vtkCommonCore import vtkPoints, vtkLookupTable
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkRenderingCore import vtkActor, vtkPolyDataMapper
from .geometry import SceneError


def build_curtain_actor(curtain, *, clip=None, palette='seismic', levels=None,
                        lut_rgb=None, max_work_bytes=256*1024**2, check=None):
    """Map signed amplitudes blue-white-red using an explicit symmetric clip.

    Invalid unused vertices are placeholders only; faces referencing invalid
    position or amplitude are rejected. No geometry is synthesized. The clip
    is display-only and never alters the source amplitude values.
    """
    check=check or (lambda: None)
    check()
    v=np.asarray(curtain.vertices); f=np.asarray(curtain.faces); a=np.asarray(curtain.amplitudes)
    if v.ndim!=2 or v.shape[1]!=3 or f.ndim!=2 or f.shape[1]!=3 or a.shape!=(len(v),):
        raise SceneError('Invalid curtain mesh dimensions.')
    if f.dtype.kind not in 'iu' or (len(f) and (f.min()<0 or f.max()>=len(v))):
        raise SceneError('Invalid curtain face indices.')
    if not isinstance(curtain.vertical_reference,str) or not curtain.vertical_reference.strip():
        raise SceneError('Curtain vertical reference is required.')
    if palette not in ('seismic','radar','sonar'):
        raise SceneError('Unknown curtain palette.')
    supplied_colors=lut_rgb
    supplied_levels=levels
    if palette=='seismic' and lut_rgb is None and hasattr(curtain,'colors'):
        supplied_colors=np.asarray(curtain.colors)
        supplied_levels=getattr(curtain,'display_levels',None)
    if palette=='sonar' or (palette=='seismic' and supplied_colors is not None):
        try:
            limits=np.asarray(supplied_levels,dtype=float)
        except (TypeError,ValueError) as exc:
            raise SceneError('Sonar display levels must be finite and increasing.') from exc
        if limits.shape!=(2,) or not np.isfinite(limits).all() or limits[0]>=limits[1]:
            raise SceneError('Sonar display levels must be finite and increasing.')
        if supplied_colors is None:
            from echodzpro.ui.palettes import palette as color_palette, RSD_DEFAULT
            colors=color_palette(RSD_DEFAULT)
        else:
            colors=np.asarray(supplied_colors)
            if palette=='seismic' and colors.dtype.kind in 'iu' and np.all((colors>=0)&(colors<=255)):
                colors=colors.astype(np.uint8)
        if colors.dtype!=np.uint8 or colors.ndim!=2 or colors.shape[1]!=3 or not 2<=len(colors)<=4096:
            raise SceneError('Sonar LUT must be a uint8 RGB array with 2–4096 entries.')
        low,high=map(float,limits)
        colors=colors.astype(float)/255.
    else:
        if clip is None or isinstance(clip,bool) or not np.isfinite(clip) or clip<=0:
            raise SceneError('Curtain clip must be finite and positive.')
        low,high=-float(clip),float(clip)
    if type(max_work_bytes) is not int or max_work_bytes<4096 or len(v)*120+len(f)*100>max_work_bytes:
        raise SceneError('Curtain rendering exceeds its memory budget.')
    if len(f) and (not np.isfinite(v[f]).all() or not np.isfinite(a[f]).all()):
        raise SceneError('Curtain faces reference missing samples.')
    xyz=np.asarray(v,dtype=np.float64).copy(); xyz[~np.isfinite(xyz)]=0
    values=np.asarray(a,dtype=np.float64).copy(); values[~np.isfinite(values)]=0
    points=vtkPoints(); points.SetData(numpy_to_vtk(xyz,deep=True))
    cells=vtkCellArray(); data=np.empty((len(f),4),dtype=np.int64); data[:,0]=3; data[:,1:]=f
    cells.SetCells(len(f),numpy_to_vtkIdTypeArray(data.ravel(),deep=True))
    mesh=vtkPolyData(); mesh.SetPoints(points); mesh.SetPolys(cells)
    scalar=numpy_to_vtk(values,deep=True); scalar.SetName('Original amplitude'); mesh.GetPointData().SetScalars(scalar)
    trace_indices=getattr(curtain,'trace_indices',None)
    if trace_indices is not None:
        trace_indices=np.asarray(trace_indices)
        if (trace_indices.shape!=(len(v),) or trace_indices.dtype.kind not in 'iu'
                or np.any(trace_indices<0) or np.any(trace_indices>2147483647)):
            raise SceneError('Invalid curtain source trace indices.')
        source_trace=numpy_to_vtk(trace_indices.astype(np.int64),deep=True)
        source_trace.SetName('Source trace index');mesh.GetPointData().AddArray(source_trace)
    custom=palette=='sonar' or (palette=='seismic' and supplied_colors is not None)
    count=len(colors) if custom else 256
    lut=vtkLookupTable(); lut.SetNumberOfTableValues(count); lut.SetRange(low,high); lut.Build()
    if palette=='seismic' and not custom:
        from echodzpro.ui.palettes import palette as color_palette, SEISMIC_DEFAULT
        seismic_colors=color_palette(SEISMIC_DEFAULT).astype(float)/255.
    for i in range(count):
        t=i/(count-1)
        if custom: lut.SetTableValue(i,*colors[i],1.)
        elif palette=='radar': lut.SetTableValue(i,1-t,1-t,1-t,1.)
        else: lut.SetTableValue(i,*seismic_colors[i],1.)
    mapper=vtkPolyDataMapper(); mapper.SetInputData(mesh); mapper.SetLookupTable(lut); mapper.SetScalarRange(low,high); mapper.ScalarVisibilityOn()
    # Map samples to colours first: interpolating signed amplitudes before the
    # LUT makes alternating polarities collapse to the white zero colour.
    if palette=='seismic':mapper.InterpolateScalarsBeforeMappingOff()
    actor=vtkActor(); actor.SetMapper(mapper); actor.GetProperty().LightingOff()
    if palette in ('seismic','sonar') and getattr(curtain,'texture',None) is not None:
        from vtkmodules.vtkCommonDataModel import vtkImageData
        from vtkmodules.vtkRenderingCore import vtkTexture
        if palette=='sonar':
            from .sonar_texture_prototype import decode_sonar_texture
            pixels,good,uv=decode_sonar_texture(curtain.texture,len(v));texture_scale=1.
        else:
            from .texture_payload import decode_texture
            pixels,uv,texture_scale=decode_texture(curtain.texture,len(v))
            good=np.isfinite(pixels)
        if len(v)*120+len(f)*100+pixels.size*32>max_work_bytes:
            raise SceneError('Curtain texture rendering exceeds its memory budget.')
        normalized=np.zeros(pixels.shape,dtype=np.float64)
        with np.errstate(over='ignore',invalid='ignore'):
            normalized[good]=pixels[good].astype(np.float64)*texture_scale
        np.nan_to_num(normalized,copy=False,nan=0.,posinf=np.finfo(np.float64).max,neginf=-np.finfo(np.float64).max)
        if getattr(curtain,'display_reversed',False):normalized[good]*=-1.
        values_for_color=np.clip(normalized,low,high)
        with np.errstate(over='ignore',under='ignore',invalid='ignore'):
            span=high-low
            fractions=((values_for_color-low)/span if np.isfinite(span) else
                       (values_for_color/2.-low/2.)/(high/2.-low/2.))
        indices=np.floor(np.clip(fractions,0.,1.)*(count-1)+.5).astype(np.int64)
        table=np.array([lut.GetTableValue(i)[:3] for i in range(count)],dtype=np.float64)
        rgba=np.zeros((*pixels.shape,4),dtype=np.uint8)
        rgba[...,:3]=np.rint(table[indices]*255.).astype(np.uint8)
        rgba[...,3]=good.astype(np.uint8)*255
        coords=numpy_to_vtk(np.asarray(uv,dtype=np.float32),deep=True)
        coords.SetName('Texture coordinates');mesh.GetPointData().SetTCoords(coords)
        image=vtkImageData();image.SetDimensions(pixels.shape[1],pixels.shape[0],1)
        image.GetPointData().SetScalars(numpy_to_vtk(rgba.reshape(-1,4),deep=True))
        texture=vtkTexture();texture.SetInputData(image);texture.SetColorModeToDirectScalars()
        texture.InterpolateOff();texture.RepeatOff();texture.EdgeClampOn()
        actor.SetTexture(texture);mapper.ScalarVisibilityOff()
    check()
    return actor
