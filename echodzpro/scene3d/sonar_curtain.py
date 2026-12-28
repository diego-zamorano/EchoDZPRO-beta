"""Bounded sonar curtain with native per-ping sample-centre geometry."""
import json
import numpy as np
from echodzpro.domain.profile import Modality
from .curtains import build_curtain, Curtain
from .geometry import SceneError
from echodzpro.ui.sidevu import RAW3, display_counts


def _conservative_cells(profile,rows,traces,run,cols,*,check,max_work_bytes=64*1024**2):
    """Inspect every native mask sample once per sample band in bounded tiles.

    A false sample anywhere between a pair of displayed vertices rejects that
    entire cell. Prefix sums only summarize the exact per-column reductions;
    they never infer validity from the displayed vertices.
    """
    first,last=int(traces[0]),int(traces[-1]);span=last-first+1
    nrows,ncols=len(rows),len(traces)
    row_block,column_block=128,8192
    # Navigation flags, count comparison, uint64 prefix, output and a tile.
    estimate=span*16+nrows*ncols+row_block*min(column_block,span)*3+65536
    if estimate>max_work_bytes:raise SceneError('Sonar mask reduction exceeds the working-memory budget.')
    geom=profile.ping_depth
    invalid=(~profile.coordinates.horizontal_valid[first:last+1] |
             ~np.isfinite(geom.start[first:last+1]) | ~np.isfinite(geom.end[first:last+1]))
    counts=geom.counts[first:last+1]
    starts=traces[:-1]-first;ends=traces[1:]-first+1
    connected=(run[cols[:-1]]>=0)&(run[cols[:-1]]==run[cols[1:]])
    keep=np.zeros((nrows-1,ncols-1),dtype=bool)
    for i,(start,end) in enumerate(zip(rows[:-1],rows[1:])):
        check()
        bad=invalid.copy() | (counts<=end)
        for r in range(int(start),int(end)+1,row_block):
            for c in range(first,last+1,column_block):
                check()
                rs=slice(r,min(r+row_block,int(end)+1));cs=slice(c,min(c+column_block,last+1))
                bad[c-first:cs.stop-first] |= (~profile.valid_mask[rs,cs]).any(axis=0)
        prefix=np.empty(span+1,dtype=np.uint64);prefix[0]=0
        np.cumsum(bad,dtype=np.uint64,out=prefix[1:])
        keep[i]=connected & ((prefix[ends]-prefix[starts])==0)
    return keep


def sonar_curtain(profile,track,*,reference_z_m,vertical_reference,max_vertices=10000,
                  max_inspected_samples=300_000_000,processing=None,check=None):
    if profile.modality not in (Modality.TRADITIONAL,Modality.CLEARVU) or profile.source != track.source:
        raise SceneError('A matching Traditional or ClearVu profile is required.')
    if profile.ping_depth is None or profile.coordinates is None:
        raise SceneError('Per-ping geometry and navigation are required.')
    if not isinstance(vertical_reference,str) or not vertical_reference.strip() or not np.isfinite(reference_z_m):
        raise SceneError('A documented vertical reference and height are required.')
    if type(max_vertices) is not int or not 4<=max_vertices<=500000 or type(max_inspected_samples) is not int or max_inspected_samples<4:
        raise SceneError('Invalid display or work budget.')
    check=check or (lambda:None); check()
    positions=np.asarray(track.positions); xy=np.asarray(track.points)
    if (positions.ndim!=1 or positions.dtype.kind not in 'iu' or len(positions)!=len(xy) or len(positions)<2
            or xy.shape!=(len(positions),3) or np.any(positions<0) or np.any(positions>=profile.shape[1])
            or np.any(np.diff(positions)<=0)):
        raise SceneError('Invalid navigation positions.')
    ns,nt=profile.shape[0],len(positions)
    if ns<2: raise SceneError('At least two samples are required.')
    nr=min(ns,max(2,int(np.sqrt(max_vertices*ns/nt)))); nc=min(nt,max(2,max_vertices//nr))
    if nr*nc>max_vertices: nr=max_vertices//nc
    rows=np.linspace(0,ns-1,nr,dtype=np.int64); cols=np.linspace(0,nt-1,nc,dtype=np.int64)
    traces=positions[cols]
    if (ns+nr)*(int(traces[-1])-int(traces[0])+nc)>max_inspected_samples:
        raise SceneError('Sonar curtain inspection exceeds its work budget.')
    geom=profile.ping_depth; counts=geom.counts[traces]
    with np.errstate(invalid='ignore',divide='ignore'):
        depths=geom.start[traces][None,:]+rows[:,None]*(geom.end[traces]-geom.start[traces])[None,:]/(counts[None,:]-1)
    depths[rows[:,None]>=counts[None,:]]=np.nan
    valid=profile.valid_mask[np.ix_(rows,traces)]
    if processing is not None:
        # Apply the same display-count decoding and full native-ping filtering
        # used by the 2D viewer, before reducing the samples for rendering.
        # All supported sonar operations act independently on each ping.
        from echodzpro.ui.viewer import sonar_filtered_samples
        processing.validate_profile(profile)
        indices=np.broadcast_to(rows[:,None],(nr,nc))
        values=sonar_filtered_samples(profile,processing,indices,traces,valid,check=check)
    else:
        values=np.asarray(display_counts(profile,rows[:,None],traces[None,:]),dtype=float).copy()
        values[~valid]=np.nan
    run=np.full(nt,-1,dtype=int); previous=0
    for start,end in track.segments:
        if not previous<=start<end<=nt: raise SceneError('Invalid navigation segments.')
        run[start:end]=start; previous=end
    edges=np.r_[0,np.flatnonzero((run[cols][1:]!=run[cols][:-1])|(run[cols][1:]<0))+1,nc]
    segments=[(int(a),int(b)) for a,b in zip(edges[:-1],edges[1:]) if run[cols[a]]>=0]
    curtain=build_curtain(xy[cols,:2],reference_z_m-depths,values,segments,
                          vertical_reference=vertical_reference,max_vertices=max_vertices,check=check,trace_indices=traces)
    keep=_conservative_cells(profile,rows,traces,run,cols,check=check)
    if not len(curtain.faces): return curtain
    first=curtain.faces[::2,0]; selected=keep[first//nc,first%nc]
    faces=curtain.faces[np.repeat(selected,2)].copy(); faces.setflags(write=False)
    return Curtain(curtain.vertices,faces,curtain.amplitudes,curtain.vertical_reference,curtain.trace_indices)


def prepare_sonar_curtain(profile,track,*,reference_z_m,vertical_reference,max_vertices=10000,
                          max_bytes=4*1024*1024,processing=None,check=None,detail_texture=False):
    if type(max_bytes) is not int or not 1024<=max_bytes<=16*1024*1024:
        raise SceneError('Invalid transfer budget.')
    curtain=sonar_curtain(profile,track,reference_z_m=reference_z_m,
                           vertical_reference=vertical_reference,max_vertices=max_vertices,processing=processing,check=check)
    if not len(curtain.faces): raise SceneError('No valid connected sonar cells.')
    ids,inverse=np.unique(curtain.faces.ravel(),return_inverse=True)
    vertices=curtain.vertices[ids]; amplitudes=curtain.amplitudes[ids]
    if not np.isfinite(vertices).all() or not np.isfinite(amplitudes).all():
        raise SceneError('Invalid sonar mesh.')
    interpretation=('Legacy 16-bit view of 3-byte groups; acoustic layout unvalidated'
                    if profile.amplitude_unit==RAW3 else 'Native sample counts')
    result={'name':str(track.name),'modality':str(profile.modality),'data_layer':'ORIGINAL',
            'amplitude_interpretation':interpretation,
            'vertical_quantity':'Relative acoustic range, not verified physical depth or bathymetry',
            'vertical_reference':curtain.vertical_reference,'reference_z_m':float(reference_z_m),
            'vertices':vertices.tolist(),'faces':inverse.reshape(-1,3).tolist(),
            'amplitudes':amplitudes.tolist(),'trace_indices':curtain.trace_indices[ids].tolist()}
    if detail_texture:
        try:
            from .sonar_texture_prototype import prepare_sonar_texture
            result['texture']=prepare_sonar_texture(profile,curtain,ids,track=track,processing=processing,
                                                    max_inspected_samples=500_000_000,check=check)
            result['texture_note']='Native uint16 detail texture; masked footprints are transparent. Display only.'
        except (SceneError,MemoryError) as exc:
            result['texture_note']='Detail texture unavailable; using bounded mesh. '+str(exc)
    if processing is not None:
        layers=[layer for layer in processing.layers if layer.visible]
        if not layers: raise SceneError('No visible processing layers to display.')
        result['data_layer']='PROCESSED'
        result['processing_operations']=[f'{layer.id}: {layer.operation}' for layer in layers]
        from .processing_details import describe_layers
        result['processing_details']=describe_layers(layers)
    if len(json.dumps(result,allow_nan=False,separators=(',',':')).encode())>max_bytes:
        raise SceneError('Sonar curtain exceeds transfer budget.')
    if check: check()
    return result
