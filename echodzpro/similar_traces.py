"""Full-trace similarity on the explicitly selected processing snapshot.

Selections retain native record identities and never mutate the input profile.
"""
import math
import numpy as np

from echodzpro.domain import Modality
from echodzpro.trace_qc import Selection
from echodzpro.ui.viewer import geometry, sample_grid


def select_similar(profile, processing, examples, threshold, *, auto=True, check=None, progress=None):
    """Signed, zero-lag Pearson correlation; union of explicit examples.

    A candidate or reference containing NoData is not auto-matched. Explicit
    examples remain selected, including constant or partially missing traces.
    """
    if profile.modality is not Modality.SEISMICS:
        raise ValueError('Waveform similarity requires a seismic profile.')
    positions=tuple(dict.fromkeys(examples))
    if not positions or len(positions)>32 or any(type(i) is not int or not 0<=i<profile.shape[1] for i in positions):
        raise ValueError('Select between 1 and 32 valid example traces.')
    if type(auto) is not bool or not isinstance(threshold,(int,float)) or not math.isfinite(threshold) or not 0<=threshold<=1:
        raise ValueError('Correlation must be between 0 and 1.')
    ns,nt=profile.shape
    # Raw, centred and normalized reference arrays coexist during detection.
    if ns<2 or ns*8*(3*len(positions)+16)>128*1024**2:
        raise ValueError('Example waveforms exceed the similarity memory budget.')
    if check:check()
    indices=np.arange(ns,dtype=np.intp)
    g=geometry(profile)
    refs=sample_grid(profile,g,indices,np.asarray(positions,dtype=np.intp),processing=processing,check=check)
    valid=np.isfinite(refs).all(axis=0)
    centered=refs-np.mean(refs,axis=0)
    norms=np.linalg.norm(centered,axis=0)
    valid &= np.isfinite(norms)&(norms>0)
    templates=centered[:,valid]/norms[valid]
    selected=np.zeros(nt,dtype=bool)
    selected[list(positions)]=True
    if auto and templates.shape[1]:
        width=max(1,min(64,500000//ns))
        for start in range(0,nt,width):
            if check:check()
            stop=min(nt,start+width)
            block=sample_grid(profile,g,indices,np.arange(start,stop,dtype=np.intp),processing=processing,check=check)
            good=np.isfinite(block).all(axis=0)
            centered=block-np.mean(block,axis=0)
            norm=np.linalg.norm(centered,axis=0)
            good &= np.isfinite(norm)&(norm>0)
            if np.any(good):
                corr=templates.T@(centered[:,good]/norm[good])
                match=np.max(np.clip(corr,-1.,1.),axis=0)>=threshold-1e-12
                selected[start:stop][np.flatnonzero(good)[match]]=True
            if progress:progress(stop,nt)
    if check:check()
    records=tuple(map(int,profile.record_ids[selected]))
    return Selection(profile.source.sha256,profile.source.stream,records,'Similar waveform',float(threshold),int(profile.record_ids[positions[0]]))
