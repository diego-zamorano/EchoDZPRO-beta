"""Limited experimental lossless 16-bit sonar display texture.

The texture is a visual preview of native sample indices, not an acoustic
export. Curved/sparse navigation and variable per-ping ranges remain governed
by the existing conservative curtain geometry. Unsupported formats and
processing fail explicitly rather than returning a misleading raw texture. The
viewer uses it only for the selected, unprocessed 16-bit sonar profile.
"""
import base64
import binascii
import zlib
import numpy as np
from .geometry import SceneError
from .texture_gap_mask import conservative_texture_mask

MAX_PIXELS=120_000
MAX_ENCODED=400_000


def prepare_sonar_texture(profile,curtain,ids,*,track,processing=None,max_pixels=MAX_PIXELS,
                          max_inspected_samples=400_000_000,check=None):
    check=check or (lambda:None)
    data=profile.amplitudes
    if (getattr(profile,'amplitude_unit',None)=='raw 3-byte groups (unvalidated sample layout)'
            or data.dtype.kind!='u' or data.dtype.itemsize!=2):
        raise SceneError('Sonar texture prototype supports only native 16-bit unsigned samples.')
    if processing is not None and any(layer.visible for layer in processing.layers):
        raise SceneError('Sonar texture prototype does not support processed layers.')
    if type(max_pixels) is not int or not 4<=max_pixels<=MAX_PIXELS:
        raise SceneError('Invalid sonar texture budget.')
    if type(max_inspected_samples) is not int or not 4<=max_inspected_samples<=600_000_000:
        raise SceneError('Invalid sonar texture inspection budget.')
    ns,nt=profile.shape
    if ns<2 or nt<2 or profile.ping_depth is None or profile.coordinates is None:
        raise SceneError('Sonar texture needs per-ping ranges and navigation.')
    traces=np.asarray(curtain.trace_indices)
    if traces.ndim!=1 or traces.dtype.kind not in 'iu' or len(traces)!=len(curtain.vertices):
        raise SceneError('Sonar texture needs native trace identities.')
    grid=np.unique(traces)
    if len(grid)<2 or len(traces)%len(grid):raise SceneError('Invalid sonar texture geometry.')
    nrows=len(traces)//len(grid)
    if nrows<2 or not np.array_equal(traces,np.tile(grid,nrows)):
        raise SceneError('Sonar texture needs a regular index grid.')
    first,last=int(grid[0]),int(grid[-1])
    if first<0 or last>=nt or first>=last:raise SceneError('Invalid sonar texture extent.')
    width=min(last-first+1,max(2,int(np.sqrt(max_pixels*(last-first+1)/ns))))
    height=min(ns,max(2,max_pixels//width))
    if width*height>max_pixels:height=max_pixels//width
    rows=np.linspace(0,ns-1,height,dtype=np.int64)
    cols=np.linspace(first,last,width,dtype=np.int64)
    # Reject before reading the mapped masks if the conservative neighboring
    # footprints would exceed the shared inspection limit.
    row_start=np.r_[rows[0],rows[:-1]]
    row_end=np.r_[rows[1:],rows[-1]]+1
    if int(np.sum(row_end-row_start))*(last-first+1)>max_inspected_samples:
        raise SceneError('Sonar texture footprint inspection exceeds the work budget; use the base mesh.')
    geom=profile.ping_depth
    nav=(np.asarray(profile.coordinates.horizontal_valid,dtype=bool) &
         np.isfinite(geom.start) & np.isfinite(geom.end) & (geom.end>geom.start))
    check()
    valid=conservative_texture_mask(profile.valid_mask,data,nav,track,
        row_centres=rows,column_centres=cols,max_inspected_samples=max_inspected_samples,check=check)
    # Each texture footprint spans its preceding/following centers. Reject a
    # footprint if any source ping has fewer samples than its upper row.
    r1=np.r_[rows[1:],rows[-1]]+1
    c0=np.r_[cols[0],cols[:-1]];c1=np.r_[cols[1:],cols[-1]]+1
    for i,end in enumerate(r1):
        check()
        bad=(np.asarray(geom.counts)<end)
        prefix=np.empty(nt+1,dtype=np.uint64);prefix[0]=0
        np.cumsum(bad,dtype=np.uint64,out=prefix[1:])
        valid[i] &= (prefix[c1]-prefix[c0])==0
    values=np.asarray(data[np.ix_(rows,cols)],dtype='<u2')
    if not valid.any():raise SceneError('Sonar texture contains no valid footprints.')
    selected=np.asarray(ids,dtype=np.int64)
    if selected.ndim!=1 or np.any(selected<0) or np.any(selected>=len(traces)):
        raise SceneError('Invalid sonar texture vertices.')
    grid_rows=np.linspace(0,ns-1,nrows,dtype=np.int64)
    uv=np.round(np.column_stack(((traces[selected]-first)/(last-first),
                                 grid_rows[selected//len(grid)]/(ns-1))),6)
    samples=base64.b64encode(zlib.compress(values.tobytes(),3)).decode('ascii')
    bitmap=base64.b64encode(zlib.compress(np.packbits(valid.ravel(),bitorder='little').tobytes(),3)).decode('ascii')
    if len(samples)+len(bitmap)>MAX_ENCODED:raise SceneError('Sonar texture exceeds transfer budget.')
    return {'format':'sonar_u16_v1','width':width,'height':height,'samples':samples,'validity':bitmap,'uv':uv.tolist(),
            'note':'Experimental native uint16 texture; missing footprints remain transparent.'}


def decode_sonar_texture(texture,vertex_count):
    """Decode bounded uint16 samples and a separate exact validity bitmap."""
    def unpack(value,expected):
        if type(value) is not str or len(value)>MAX_ENCODED:raise ValueError
        compressed=base64.b64decode(value,validate=True)
        decoder=zlib.decompressobj();raw=decoder.decompress(compressed,expected+1)
        if len(raw)!=expected or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:raise ValueError
        return raw
    try:
        if texture.get('format')!='sonar_u16_v1':raise ValueError
        width,height=texture['width'],texture['height']
        if (type(width) is not int or type(height) is not int or min(width,height)<2 or
                width*height>MAX_PIXELS):raise ValueError
        count=width*height
        if len(texture['samples'])+len(texture['validity'])>MAX_ENCODED:raise ValueError
        values=np.frombuffer(unpack(texture['samples'],count*2),dtype='<u2').reshape(height,width)
        flags=np.unpackbits(np.frombuffer(unpack(texture['validity'],(count+7)//8),dtype=np.uint8),
                            bitorder='little')[:count].reshape(height,width).astype(bool)
        uv=np.asarray(texture['uv'],dtype=float)
        if uv.shape!=(vertex_count,2) or not np.isfinite(uv).all() or np.any((uv<0)|(uv>1)):raise ValueError
        return values,flags,uv
    except (KeyError,TypeError,ValueError,OverflowError,binascii.Error,zlib.error) as exc:
        raise SceneError('Invalid or oversized experimental sonar texture.') from exc
