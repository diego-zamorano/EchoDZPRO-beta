"""Quantify map-space error of reduced 3D curtain interpolation; no GPU."""
import argparse
from pathlib import Path
import numpy as np
from pyproj import CRS, Transformer
from echodzpro.projects import Entry
from echodzpro.readers.bubbles_txt import read_bubbles_txt
from echodzpro.scene3d.geometry import build_scene

NAMES = (
    'Dickson_2018-11-21_18-36-55to18-53-42_merged_cut2.txt',
    'Dickson_2018-11-21_18-53-42to19-10-26_merged_cut2.txt',
    'Dickson2018-11-21_17-29-46to18-20-09_cut2.txt',
    'Dickson201811_trz_2018-11-16_20-19-47_merged_interval.txt',
)


def quantify(entry, track, local_crs, budget, visible_cells=False):
    profile=entry.profile; ns=profile.shape[0]; nt=len(track.positions)
    nr=min(ns,max(2,int(np.sqrt(budget*ns/nt))))
    nc=min(nt,max(2,budget//nr))
    if nr*nc>budget: nr=budget//nc
    columns=np.linspace(0,nt-1,nc,dtype=np.int64)
    selected=track.positions[columns]
    xy=track.points[columns,:2]
    c=profile.coordinates
    tr=Transformer.from_crs('EPSG:4326',CRS.from_user_input(local_crs),always_xy=True,allow_ballpark=False,only_best=True)
    x,y=tr.transform(c.x,c.y)
    full=np.column_stack((x,y))
    # Match source-index UV interpolation. A scene segment boundary must not
    # join unrelated tracks; invalid navigation is excluded from comparisons.
    run=np.full(nt,-1,dtype=int)
    for start,end in track.segments: run[start:end]=start
    shown=None
    if visible_cells:
        from echodzpro.scene3d.seismic_curtain import seismic_curtain
        curtain=seismic_curtain(profile,track,velocity_m_s=1500.,reference_z_m=0.,
                                vertical_reference='Relative diagnostic',max_vertices=budget)
        # A retained face in any sample row means this horizontal interval
        # contributes to the visible curtain; check full original masks via
        # the same geometry builder as production.
        selected_cols=curtain.faces % nc
        shown=set(np.min(selected_cols,axis=1).tolist())
    errors=[]; cross=[]; counts=0
    for j,(left,right) in enumerate(zip(selected[:-1],selected[1:])):
        if shown is not None and j not in shown: continue
        if run[columns[j]]<0 or run[columns[j]]!=run[columns[j+1]]: continue
        indices=np.arange(left,right+1,dtype=np.int64)
        good=c.horizontal_valid[indices] & np.isfinite(full[indices]).all(axis=1)
        if not np.all(good): continue
        actual=full[indices]; t=(indices-left)/(right-left)
        a,b=xy[j],xy[j+1]; predicted=a[None,:]+t[:,None]*(b-a)[None,:]
        delta=actual-predicted
        errors.extend(np.linalg.norm(delta,axis=1))
        chord=b-a; length=np.linalg.norm(chord)
        if length>0:
            cross.extend(np.abs(delta[:,0]*chord[1]-delta[:,1]*chord[0])/length)
        counts+=1
    def summary(values):
        values=np.asarray(values,dtype=float)
        return {'n':int(values.size),'median_m':float(np.quantile(values,.5)),
                'p95_m':float(np.quantile(values,.95)),'p99_m':float(np.quantile(values,.99)),
                'max_m':float(np.max(values))} if len(values) else {}
    return {'source':entry.path.name,'traces':profile.shape[1],'navigation_points':nt,
            'mesh_columns':int(nc),'cells_checked':counts,'uv_index_xy_error':summary(errors),
            'cross_chord_component':summary(cross)}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('directory',type=Path)
    parser.add_argument('--visible-cells',action='store_true');args=parser.parse_args()
    import json
    entries=[]
    for i,name in enumerate(NAMES):
        path=args.directory/name;profile=read_bubbles_txt(path).profile
        entries.append(Entry.create(str(i),path,profile))
    for subset,units in (([entries[2]],1),(entries,8)):
        scene=build_scene(subset,{e.profile.source:'EPSG:4326' for e in subset},subset[0].id,max_points=50000)
        budget=min(10000,max(64,50000//units))
        for entry,track in zip(subset,scene.tracks):
            print(json.dumps({'scenario':'single_original' if units==1 else 'four_original_plus_processed',
                              'mesh_budget':budget,'visible_cells_only':args.visible_cells,
                              **quantify(entry,track,scene.local_crs,budget,args.visible_cells)}))


if __name__=='__main__': main()
