"""Bounded, display-only texture samples for seismic curtains.

The existing curtain faces remain authoritative for navigation and NoData gaps.
A texture adds no geometry and is not a scientific amplitude export.
"""
import base64
import binascii
import zlib
import numpy as np
from .geometry import SceneError

MAX_TEXTURE_PIXELS=240_000
MAX_TEXTURE_ENCODED=700_000


def prepare_texture(profile, curtain, ids, *, track, scale, max_pixels=120_000, check=None):
    """Sample a regular source-index raster and UVs; preserve invalid texels.

    The raster uses a scaled 16-bit float solely for display. Each texel's
    conservative source footprint must have valid samples and navigation and
    must not cross a track segment boundary. Nearest sampling is used in VTK.
    """
    check=check or (lambda:None)
    if type(max_pixels) is not int or not 4<=max_pixels<=MAX_TEXTURE_PIXELS:
        raise SceneError('Invalid curtain texture budget.')
    if type(scale) not in (int,float) or not np.isfinite(scale) or scale<=0:
        raise SceneError('Invalid curtain texture scale.')
    ns,nt=profile.shape
    traces=np.asarray(curtain.trace_indices)
    if traces.ndim!=1 or len(traces)!=len(curtain.vertices):
        raise SceneError('Curtain texture requires source-trace indices.')
    trace_grid=np.unique(traces)
    if len(trace_grid)<2 or len(curtain.vertices)%len(trace_grid):
        raise SceneError('Invalid curtain texture geometry.')
    grid_rows=len(curtain.vertices)//len(trace_grid)
    if grid_rows<2:raise SceneError('Invalid curtain texture sample geometry.')
    first,last=int(trace_grid[0]),int(trace_grid[-1])
    if first<0 or last>=nt or last<=first:raise SceneError('Invalid curtain texture extent.')
    width=min(last-first+1,max(2,int(np.sqrt(max_pixels*(last-first+1)/ns))))
    height=min(ns,max(2,max_pixels//width))
    if width*height>max_pixels:height=max_pixels//width
    cols=np.linspace(first,last,width,dtype=np.int64)
    rows=np.linspace(0,ns-1,height,dtype=np.int64)
    check()
    values=np.asarray(profile.amplitudes[np.ix_(rows,cols)],dtype=np.float64)
    if profile.coordinates is None:
        raise SceneError('Texture requires explicit navigation validity.')
    from .texture_gap_mask import conservative_texture_mask
    centre_good=np.asarray(profile.valid_mask[np.ix_(rows,cols)],dtype=bool) & np.isfinite(values)
    good=conservative_texture_mask(profile.valid_mask,profile.amplitudes,
        profile.coordinates.horizontal_valid,track,row_centres=rows,column_centres=cols,check=check)
    masked=int(np.count_nonzero(centre_good & ~good))
    if not good.any():raise SceneError('Curtain texture contains no valid samples.')
    quant=np.full(values.shape,np.nan,dtype='<f2')
    with np.errstate(over='ignore',under='ignore',invalid='ignore'):
        normalized=values[good]/float(scale)
        saturated=int(np.count_nonzero(np.abs(normalized)>65504.))
        quant[good]=np.clip(normalized,-65504.,65504.).astype('<f2')
    check()
    encoded=base64.b64encode(zlib.compress(quant.tobytes(),3)).decode('ascii')
    if len(encoded)>MAX_TEXTURE_ENCODED:raise SceneError('Curtain texture exceeds its encoded budget.')
    ids=np.asarray(ids,dtype=np.int64)
    selected_rows=np.linspace(0,ns-1,grid_rows,dtype=np.int64)[ids//len(trace_grid)]
    # Six decimal places correspond to well under one texel at the allowed
    # texture sizes; avoid expanding float32 binary artifacts into long JSON.
    uv=np.round(np.column_stack(((traces[ids]-first)/(last-first),selected_rows/(ns-1))),6)
    return {'width':width,'height':height,'scale':float(scale),'saturated':saturated,'conservative_masked':masked,
            'data':encoded,'uv':uv.tolist()}


def decode_texture(texture, vertex_count):
    """Validate/decompress a bounded texture without accepting zip bombs."""
    try:
        if not isinstance(texture,dict):raise ValueError
        width,height=texture['width'],texture['height']
        scale=texture['scale'];saturated=texture.get('saturated',0);masked=texture.get('conservative_masked',0)
        data=texture['data']
        if (type(width) is not int or type(height) is not int or min(width,height)<2 or
            width*height>MAX_TEXTURE_PIXELS or type(data) is not str or len(data)>MAX_TEXTURE_ENCODED or
            type(scale) not in (int,float) or not np.isfinite(scale) or scale<=0 or
            type(saturated) is not int or not 0<=saturated<=width*height or
            type(masked) is not int or not 0<=masked<=width*height):
            raise ValueError
        uv=np.asarray(texture['uv'],dtype=np.float64)
        if uv.shape!=(vertex_count,2) or not np.isfinite(uv).all() or np.any((uv<0)|(uv>1)):
            raise ValueError
        encoded=base64.b64decode(data,validate=True)
        decoder=zlib.decompressobj()
        raw=decoder.decompress(encoded,width*height*2+1)
        if len(raw)!=width*height*2 or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
            raise ValueError
        pixels=np.frombuffer(raw,dtype='<f2').reshape(height,width)
        if np.isinf(pixels).any():raise ValueError
    except (KeyError,TypeError,ValueError,OverflowError,binascii.Error,zlib.error) as exc:
        raise SceneError('Invalid or oversized seismic curtain texture.') from exc
    return pixels,uv,float(scale)


def validate_rgba_texture(texture):
    """Validate an in-memory scene-export texture with a strict byte bound."""
    if not isinstance(texture,dict):raise SceneError('Invalid scene texture.')
    width,height=texture.get('width'),texture.get('height')
    rgba=texture.get('rgba')
    if (type(width) is not int or type(height) is not int or min(width,height)<2 or
            width*height>MAX_TEXTURE_PIXELS or not isinstance(rgba,bytes) or len(rgba)!=width*height*4):
        raise SceneError('Invalid or oversized scene texture.')
    return width,height,rgba


def extract_actor_texture(actor):
    """Copy a bounded actor texture for lossless scene interchange export."""
    texture=actor.GetTexture()
    if texture is None:return None
    from vtkmodules.util.numpy_support import vtk_to_numpy
    image=texture.GetInput()
    if image is None:raise SceneError('Scene texture has no image.')
    width,height,depth=image.GetDimensions()
    scalars=image.GetPointData().GetScalars()
    if (depth!=1 or scalars is None or scalars.GetNumberOfComponents()!=4 or
            scalars.GetNumberOfTuples()!=width*height):
        raise SceneError('Unsupported scene texture format.')
    values=vtk_to_numpy(scalars)
    if values.dtype!=np.uint8:raise SceneError('Unsupported scene texture type.')
    result={'width':width,'height':height,'rgba':values.tobytes()}
    validate_rgba_texture(result)
    return result
