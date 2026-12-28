"""Bounded source-index detail tiles for the live seismic 3D preview.

Tiles are transient display samples, never a new seismic dataset. Existing
curtain geometry remains authoritative; a renderer must clip its overlay to
the returned index extent and preserve its masks and vertical reference.
"""
import base64
import math
import re
import shutil
import tempfile
from types import SimpleNamespace
import zlib

import numpy as np

from .geometry import SceneError
from .texture_gap_mask import conservative_texture_mask
from .texture_payload import MAX_TEXTURE_ENCODED, MAX_TEXTURE_PIXELS

MAX_TRACE_SPAN=100_000
MAX_SOURCE_SAMPLES=120_000_000
MAX_TEMP_BYTES=2*1024**3
RESERVE_BYTES=256*1024**2


def validate_detail_request(request, shape):
    """Validate a bounded worker request with inclusive native index ranges."""
    if not isinstance(request,dict) or set(request)!={'id','entry_id','layer','rows','traces','width','height'}:
        raise SceneError('Invalid 3D detail request.')
    key=request['id'];entry=request['entry_id']
    if (not isinstance(key,str) or re.fullmatch(r'[A-Za-z0-9_-]{1,64}',key) is None or
            not isinstance(entry,str) or not entry.strip() or len(entry)>256 or
            any(ord(ch)<32 or ord(ch)==127 for ch in entry) or
            request['layer'] not in ('ORIGINAL','PROCESSED')):
        raise SceneError('Invalid 3D detail identity.')
    if len(shape)!=2 or any(type(n) is not int or n<2 for n in shape):
        raise SceneError('Invalid detail source dimensions.')
    for name,size in (('rows',shape[0]),('traces',shape[1])):
        value=request[name]
        if (not isinstance(value,list) or len(value)!=2 or any(type(x) is not int for x in value)
                or not 0<=value[0]<value[1]<size):
            raise SceneError('Invalid detail source interval.')
    if (request['traces'][1]-request['traces'][0]+1>MAX_TRACE_SPAN or
            any(type(request[k]) is not int or not 2<=request[k]<=4096 for k in ('width','height'))):
        raise SceneError('3D detail request exceeds its work budget.')
    return dict(request)


def _sample_steps(row_range,trace_range,width,height):
    nr=row_range[1]-row_range[0]+1;nc=trace_range[1]-trace_range[0]+1
    # Preserve independent integer steps, hence exactly affine mapping from a
    # pixel centre to a native trace/sample index. Reduction is display-only.
    factor=min(1.,math.sqrt(MAX_TEXTURE_PIXELS/(width*height)))
    desired_width=max(2,int(width*factor));desired_height=max(2,int(height*factor))
    rs=max(1,math.ceil((nr-1)/(desired_height-1)))
    cs=max(1,math.ceil((nc-1)/(desired_width-1)))
    while ((nr-1)//rs+1)*((nc-1)//cs+1)>MAX_TEXTURE_PIXELS:
        if ((nc-1)//cs+1)>=((nr-1)//rs+1):cs+=1
        else:rs+=1
    rows=np.arange(row_range[0],row_range[1]+1,rs,dtype=np.int64)
    cols=np.arange(trace_range[0],trace_range[1]+1,cs,dtype=np.int64)
    if len(rows)<2 or len(cols)<2:raise SceneError('Detail interval is too small.')
    return rows,cols,rs,cs


def _local_track(track, first, last):
    """Restrict already-validated navigation segments without joining gaps."""
    positions=np.asarray(track['positions'],dtype=np.int64)
    if (positions.ndim!=1 or len(positions)<2 or np.any(np.diff(positions)<=0) or
            not isinstance(track.get('segments'),list)):
        raise SceneError('Invalid detail navigation.')
    selected=[];segments=[];previous=0
    for pair in track['segments']:
        if (not isinstance(pair,list) or len(pair)!=2 or any(type(v) is not int for v in pair)
                or not previous<=pair[0]<pair[1]<=len(positions)):
            raise SceneError('Invalid detail navigation segments.')
        previous=pair[1];a,b=pair
        # Existing segment semantics cover native indices between its first
        # and last stored navigation samples. Crop that support, not just
        # the stored preview vertices: a zoomed interval can lie entirely
        # between two vertices. These endpoints are mask indices only and
        # never become geographic positions or new curtain geometry.
        lo=max(first,int(positions[a]));hi=min(last,int(positions[b-1]))
        if lo>hi:continue
        start=len(selected);selected.append(lo-first)
        if hi>lo:selected.append(hi-first)
        segments.append((start,len(selected)))
    if len(selected)<2:raise SceneError('No connected navigation in the requested detail.')
    return SimpleNamespace(positions=np.asarray(selected,dtype=np.int64),segments=tuple(segments))


def prepare_detail_tile(entry, track, request, *, scale, check=None):
    """Sample a requested window, including all existing visible processing.

    A processed tile uses the existing cut/processing implementation on full
    sample traces; spatial filters resolve their full required source aperture.
    The caller must supply an immutable, revision-checked entry snapshot.
    """
    from echodzpro.domain.profile import Modality
    check=check or (lambda:None)
    profile=entry.profile
    request=validate_detail_request(request,tuple(map(int,profile.shape)))
    if request['entry_id']!=entry.id or profile.modality is not Modality.SEISMICS:
        raise SceneError('Detail request does not match a seismic source.')
    if not isinstance(track,dict) or track.get('entry_id')!=entry.id:
        raise SceneError('Detail request does not match navigation identity.')
    if isinstance(scale,bool) or not isinstance(scale,(int,float)) or not math.isfinite(scale) or scale<=0:
        raise SceneError('Invalid detail display scale.')
    rows,cols,row_step,col_step=_sample_steps(request['rows'],request['traces'],request['width'],request['height'])
    # Mask support is determined by adjacent requested texels, so only the
    # exact returned interval is inspected and no adjacent data is invented.
    first,last=int(cols[0]),int(cols[-1]);count=profile.shape[0]*(last-first+1)
    if count>MAX_SOURCE_SAMPLES:raise SceneError('Detail window exceeds its source inspection budget.')
    check()
    with tempfile.TemporaryDirectory(prefix='echodzpro-3d-detail-') as directory:
        if request['layer']=='PROCESSED':
            if not any(layer.visible for layer in entry.processing.layers):
                raise SceneError('The requested processed layer is unavailable.')
            if count*32>MAX_TEMP_BYTES or shutil.disk_usage(directory).free<count*32+RESERVE_BYTES:
                raise SceneError('Insufficient temporary storage for processed detail.')
            from echodzpro.projects.cut import subset
            records=[int(value) for value in profile.record_ids[first:last+1]]
            data=subset(profile,records,entry.processing,cache_directory=directory,check=check)
            offset=first
        else:
            data=profile;offset=0
        check()
        nav=_local_track(track,first,last)
        # For an original profile use a non-copying cropped view so both the
        # source and track use local indices. Processed data already uses it.
        amplitudes=data.amplitudes if offset else data.amplitudes[:,first:last+1]
        valid=data.valid_mask if offset else data.valid_mask[:,first:last+1]
        coords=data.coordinates
        if coords is None:raise SceneError('Detail navigation validity is unavailable.')
        gps=coords.horizontal_valid if offset else coords.horizontal_valid[first:last+1]
        local_cols=cols-first
        values=np.asarray(amplitudes[np.ix_(rows,local_cols)],dtype=np.float64)
        mask=conservative_texture_mask(valid,amplitudes,gps,nav,row_centres=rows,
            column_centres=local_cols,max_inspected_samples=MAX_SOURCE_SAMPLES,check=check)
        mask &= np.isfinite(values)
        if not mask.any():raise SceneError('The requested detail has no valid samples.')
        result=np.full(values.shape,np.nan,dtype='<f2')
        with np.errstate(over='ignore',invalid='ignore',under='ignore'):
            normalized=values[mask]/float(scale)
            saturated=int(np.count_nonzero(np.abs(normalized)>65504.))
            result[mask]=np.clip(normalized,-65504.,65504.).astype('<f2')
        check()
        encoded=base64.b64encode(zlib.compress(result.tobytes(),3)).decode('ascii')
        if len(encoded)>MAX_TEXTURE_ENCODED:raise SceneError('Detail tile exceeds its transfer budget.')
        check()
        return {'id':request['id'],'entry_id':entry.id,'layer':request['layer'],
                'rows':[int(rows[0]),int(rows[-1]),row_step],
                'traces':[int(cols[0]),int(cols[-1]),col_step],
                'width':len(cols),'height':len(rows),'scale':float(scale),
                'saturated':saturated,'data':encoded}
