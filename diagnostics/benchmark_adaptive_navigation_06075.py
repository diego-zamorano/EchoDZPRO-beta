"""Compare adaptive navigation against the uniform budget on real profiles."""
import argparse
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from echodzpro.projects import Entry
from echodzpro.readers.bubbles_txt import read_bubbles_txt
from echodzpro.scene3d.geometry import build_scene
from echodzpro.scene3d.adaptive_navigation_prototype import select_navigation
from texture_lateral_error_06075 import NAMES


def independent_max(track,result):
    worst=0.
    for a,b in result.segments:
        ids=result.indices[a:b]
        for left,right in zip(ids[:-1],ids[1:]):
            for j in range(left+1,right):
                t=(int(track.positions[j])-int(track.positions[left]))/(int(track.positions[right])-int(track.positions[left]))
                estimate=(1-t)*track.points[left,:2]+t*track.points[right,:2]
                worst=max(worst,float(np.linalg.norm(track.points[j,:2]-estimate)))
    return worst


def main():
    parser=argparse.ArgumentParser();parser.add_argument('directory',type=Path);args=parser.parse_args()
    entries=[]
    for index,name in enumerate(NAMES):
        path=args.directory/name;profile=read_bubbles_txt(path).profile
        entries.append(Entry.create(str(index),path,profile))
    scene=build_scene(entries,{entry.profile.source:'EPSG:4326' for entry in entries},entries[0].id,max_points=50000)
    for entry,track in zip(entries,scene.tracks):
        n=len(track.positions);ns=entry.profile.shape[0];budget=6250
        rows=min(ns,max(2,int(np.sqrt(budget*ns/n))))
        columns=min(n,max(2,budget//rows))
        for tolerance in (.25,1.):
            start=perf_counter()
            selected=select_navigation(track.positions,track.points[:,:2],track.segments,
                                       max_columns=columns,tolerance_m=tolerance)
            elapsed=perf_counter()-start
            independent=independent_max(track,selected)
            if not np.isclose(independent,selected.max_error_m,rtol=1e-9,atol=1e-9):
                raise AssertionError('Independent XY bound differs')
            print(json.dumps({'file':entry.path.name,'original_positions':n,'column_budget':columns,
                'selected_columns':len(selected.indices),'target_m':tolerance,'max_m':selected.max_error_m,
                'target_met':selected.tolerance_met,'evaluations':selected.evaluations,
                'seconds':elapsed}),flush=True)


if __name__=='__main__':main()
