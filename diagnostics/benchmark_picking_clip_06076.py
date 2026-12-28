"""Measure prototype affine-picking acceptance using a real manual horizon."""
import hashlib
import json
import time
from pathlib import Path

import numpy as np
from echodzpro.projects import Entry
from echodzpro.readers.bubbles_txt import read_bubbles_txt
from echodzpro.picking.files import load_picking
from echodzpro.scene3d.geometry import build_scene
from echodzpro.scene3d.seismic_curtain import seismic_curtain


def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def main():
    root=Path(r'C:\Users\diego\Desktop\BP\Archivos MERGE TXT')
    picking=root/'Picking'/'Dickson_2018-11-21_18-36-55to18-53-42_merged_cut2_P1.epick'
    from echodzpro.picking.files import PickingSourceMismatch
    source=profile=catalog=None
    for candidate in sorted(root.glob('*.txt')):
        current=read_bubbles_txt(candidate).profile
        try: catalog=load_picking(current,picking)
        except PickingSourceMismatch:continue
        source,profile=candidate,current;break
    if profile is None:raise RuntimeError('No TXT source matches the picking fingerprint.')
    before=[digest(p) for p in (source,picking)]
    h=catalog.get(catalog.active_id)
    values=np.asarray(catalog.project(h.id)[0],dtype=np.float64)
    entry=Entry.create('real manual',source,profile)
    scene=build_scene([entry],{profile.source:'EPSG:4326'},entry.id,max_points=50000)
    track=scene.tracks[0]
    for budget in (10000,6250):
        curtain=seismic_curtain(profile,track,velocity_m_s=1500.,reference_z_m=0.,
            vertical_reference='diagnostic relative',max_vertices=budget)
        pairs=np.sort(curtain.trace_indices[curtain.faces],axis=1)[:,[0,2]]
        pairs=np.unique(pairs,axis=0)
        valid=0; deviations=[];coverage=0
        for left,right in pairs:
            pick=values[left:right+1]
            if not np.isfinite(pick).all():continue
            valid+=1; coverage+=len(pick)
            z=-pick*.75
            deviations.append(float(np.max(np.abs(z-np.linspace(z[0],z[-1],len(z))))))
        deviations=np.asarray(deviations)
        print(json.dumps({'source':source.name,'mesh_budget':budget,'visible_intervals':len(pairs),'complete_intervals':valid,
             'covered_traces_overlapping':coverage,'affine_tolerance_m':{str(t):int(np.count_nonzero(deviations<=t))
             for t in (1e-8,.001,.01,.1,1.)},
             'deviation_m':None if not len(deviations) else {'median':float(np.median(deviations)),
             'p95':float(np.quantile(deviations,.95)),'max':float(np.max(deviations))}},allow_nan=False))
        from echodzpro.scene3d.picking_subdivision_prototype import subdivide_below_picking
        ids,inverse=np.unique(curtain.faces.ravel(),return_inverse=True)
        start=time.perf_counter()
        try:
            result=subdivide_below_picking(curtain.vertices[ids],inverse.reshape(-1,3),
                curtain.amplitudes[ids],curtain.trace_indices[ids],-values*.75,
                curtain_reference='relative water',picking_reference='relative water')
        except Exception as exc:
            print(json.dumps({'mesh_budget':budget,'subdivision_error':str(exc),'seconds':time.perf_counter()-start}))
            continue
        trace=result.trace_coordinate
        lo=np.floor(np.clip(trace,0,len(values)-1)).astype(int)
        hi=np.minimum(lo+1,len(values)-1)
        alpha=trace-lo;expected=-(values[lo]*(1-alpha)+values[hi]*alpha)*.75
        # Unknown strips deliberately remain uncut. Only report vertices where
        # both endpoints are known and the interpolation lies inside a strip.
        interior=(alpha>1e-7)&(alpha<1-1e-7)&np.isfinite(expected)
        excess=(result.vertices[interior,2]-expected[interior])
        print(json.dumps({'mesh_budget':budget,'subdivision_seconds':time.perf_counter()-start,
            'report':result.report,'max_known_interior_excess_m':float(max(0.,np.max(excess))) if excess.size else None}))
    assert [digest(p) for p in (source,picking)]==before


if __name__=='__main__':main()
