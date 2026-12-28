"""Conservative, bounded visibility mask for sampled texture footprints.

Independent of VTK. The input track defines segment boundaries explicitly;
no connectivity is inferred.
"""
import numpy as np

from .geometry import SceneError


def _centres(value, size, label):
    result=np.asarray(value)
    if (result.ndim!=1 or result.dtype.kind not in 'iu' or len(result)<2 or
            len(result)>size or np.any(result<0) or np.any(result>=size) or
            np.any(np.diff(result.astype(np.int64))<=0)):
        raise SceneError('Invalid '+label+' texel centres.')
    return result.astype(np.int64,copy=False)


def _source_segments(track, native_traces):
    positions=np.asarray(getattr(track,'positions',None))
    segments=getattr(track,'segments',None)
    if (positions.ndim!=1 or positions.dtype.kind not in 'iu' or len(positions)<2 or
            np.any(positions<0) or np.any(positions>=native_traces) or
            np.any(np.diff(positions.astype(np.int64))<=0) or
            not isinstance(segments,(list,tuple)) or not segments or len(segments)>len(positions)):
        raise SceneError('A valid track with explicit segments and native positions is required.')
    result=[];previous=0
    for pair in segments:
        if (not isinstance(pair,(list,tuple)) or len(pair)!=2 or
                any(isinstance(v,(bool,np.bool_)) or not isinstance(v,(int,np.integer)) for v in pair)):
            raise SceneError('Invalid track segment.')
        start,end=map(int,pair)
        if not previous<=start<end<=len(positions):raise SceneError('Invalid or overlapping track segments.')
        result.append((int(positions[start]),int(positions[end-1])+1));previous=end
    return result


def conservative_texture_mask(valid_mask, amplitudes, navigation_valid, track, *, row_centres,
                              column_centres, row_valid=None, max_work_bytes=64*1024**2,
                              max_inspected_samples=400_000_000, row_block=128,
                              column_block=8192, check=None):
    """Return True only for texels whose entire support is valid.

    Support is the inclusive rectangle between each centre's immediately
    preceding and following centres; the first/last clamp to the endpoint.
    ``track.segments`` indexes ``track.positions``, which map to native source
    traces. A texel fails when it crosses a segment boundary even if all GPS
    positions are finite. Nonfinite or invalid samples, missing GPS and
    optional invalid vertical rows are never filled.

    Memory is bounded independently of the number of source samples. Each
    row band is reduced into one boolean per source column, then a prefix
    evaluates all horizontal footprints. Limits reject before allocation or
    before scanning too many samples. The input arrays are not modified.
    """
    check=check or (lambda:None)
    if (not isinstance(valid_mask,np.ndarray) or valid_mask.dtype.kind!='b' or valid_mask.ndim!=2
            or not isinstance(amplitudes,np.ndarray) or amplitudes.ndim!=2
            or amplitudes.dtype.kind not in 'iuf' or amplitudes.shape!=valid_mask.shape):
        raise SceneError('A matching numeric amplitude grid and boolean mask are required.')
    ns,nt=amplitudes.shape
    if min(ns,nt)<2:raise SceneError('Texture source must have at least two samples and traces.')
    if (not isinstance(navigation_valid,np.ndarray) or navigation_valid.dtype.kind!='b'
            or navigation_valid.shape!=(nt,)):
        raise SceneError('A boolean navigation mask per native trace is required.')
    if row_valid is not None and (not isinstance(row_valid,np.ndarray) or row_valid.dtype.kind!='b'
                                  or row_valid.shape!=(ns,)):
        raise SceneError('The vertical validity mask must match the sample axis.')
    for value,label in ((max_work_bytes,'memory budget'),(max_inspected_samples,'inspection budget'),
                        (row_block,'row block'),(column_block,'column block')):
        if type(value) is not int or value<1:raise SceneError('Invalid '+label+'.')
    if nt>=np.iinfo(np.uint32).max:raise SceneError('Texture source exceeds the column-counter budget.')
    rows=_centres(row_centres,ns,'row');cols=_centres(column_centres,nt,'column')
    runs=_source_segments(track,nt)
    h,w=len(rows),len(cols)
    # Input arrays are views and excluded. Reserve 16 bytes/column for the
    # represented/boundary masks, scratch and two uint32 prefixes; four
    # bytes per tile sample covers boolean temporaries, plus output/centres.
    tile=min(ns,row_block)*min(nt,column_block)
    estimated=nt*16+tile*4+h*w*2+(ns+h+w)*16+65536
    if estimated>max_work_bytes:raise SceneError('Texture gap mask exceeds its working-memory budget.')
    represented=np.zeros(nt,dtype=bool);boundaries=np.zeros(nt+1,dtype=bool)
    for start,end in runs:
        represented[start:end]=True;boundaries[start]=True;boundaries[end]=True
    invalid_navigation=(~navigation_valid)|(~represented)
    boundary_prefix=np.zeros(nt+2,dtype=np.uint32)
    np.cumsum(boundaries,dtype=np.uint32,out=boundary_prefix[1:])
    r0=np.r_[rows[0],rows[:-1]];r1=np.r_[rows[1:],rows[-1]]+1
    c0=np.r_[cols[0],cols[:-1]];c1=np.r_[cols[1:],cols[-1]]+1
    row_ok=np.ones(h,dtype=bool)
    if row_valid is not None:
        invalid_rows=np.zeros(ns+1,dtype=np.uint32)
        np.cumsum(~row_valid,dtype=np.uint32,out=invalid_rows[1:])
        row_ok=(invalid_rows[r1]-invalid_rows[r0])==0
    # A boundary strictly inside a footprint separates source segments; one
    # at an outer edge does not make that footprint span the boundary.
    crosses=(boundary_prefix[c1]-boundary_prefix[c0+1])!=0
    good=np.zeros((h,w),dtype=bool);inspected=0
    lo=int(c0[0]);hi=int(c1[-1])
    for index,(start,end) in enumerate(zip(r0,r1)):
        check()
        inspected+=(int(end)-int(start))*(hi-lo)
        if inspected>max_inspected_samples:raise SceneError('Texture gap mask exceeds its inspection budget.')
        if not row_ok[index]:continue
        bad_columns=invalid_navigation[lo:hi].copy()
        for r in range(int(start),int(end),row_block):
            rs=slice(r,min(r+row_block,int(end)))
            for c in range(lo,hi,column_block):
                check();cs=slice(c,min(c+column_block,hi))
                dst=slice(c-lo,min(c+column_block,hi)-lo)
                bad_columns[dst] |= (~valid_mask[rs,cs]).any(axis=0)
                bad_columns[dst] |= (~np.isfinite(amplitudes[rs,cs])).any(axis=0)
        prefix=np.zeros(hi-lo+1,dtype=np.uint32)
        np.cumsum(bad_columns,dtype=np.uint32,out=prefix[1:])
        good[index]=((prefix[c1-lo]-prefix[c0-lo])==0)&(~crosses)
    check();return good
