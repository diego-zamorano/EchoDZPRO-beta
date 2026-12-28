"""Compare XY error and conservative face coverage; never modifies the source.

This is an experiment, not a replacement for the 3D renderer. Both meshes
use the same rectangular NoData predicate as the seismic preview. Coverage
counts original *cell intervals*, not image pixels, traces or scientific
samples. A cell contributes only if its complete bounding rectangle is valid.
"""
import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from echodzpro.projects import Entry
from echodzpro.readers.bubbles_txt import read_bubbles_txt
from echodzpro.scene3d.adaptive_navigation_prototype import select_navigation
from echodzpro.scene3d.adaptive_navigation_safe import preserves_visible_support
from echodzpro.scene3d.geometry import build_scene
from echodzpro.scene3d.seismic_curtain import seismic_curtain, _curtain_keep
from echodzpro.scene3d.curtain_payload import prepare_curtain


def face_mask(profile, track, rows, columns):
    """Compute the same conservative amplitude/navigation face predicate."""
    run = np.full(len(track.positions), -1, dtype=int)
    for start, end in track.segments:
        run[start:end] = start
    traces = np.asarray(track.positions)[columns]
    gps = profile.coordinates.horizontal_valid
    valid = profile.valid_mask
    keep = np.zeros((len(rows)-1, len(columns)-1), dtype=bool)
    for i, (r0, r1) in enumerate(zip(rows[:-1], rows[1:])):
        for j, (c0, c1) in enumerate(zip(traces[:-1], traces[1:])):
            if (run[columns[j]] >= 0 and run[columns[j]] == run[columns[j+1]]
                    and gps[c0:c1+1].all() and valid[r0:r1+1,c0:c1+1].all()):
                keep[i,j] = True
    return keep


def face_coverage(profile, track, rows, columns):
    """Count original sample/trace intervals covered by retained mesh faces."""
    keep = face_mask(profile, track, rows, columns)
    traces = np.asarray(track.positions)[columns]
    areas = np.diff(rows)[:,None] * np.diff(traces)[None,:]
    return int(areas[keep].sum()), int(areas.sum())


def max_error(track, columns):
    """Independently check index-linear XY error within connected segments."""
    result = 0.0
    pos, xy = np.asarray(track.positions), np.asarray(track.points)[:, :2]
    for start, end in track.segments:
        selected = columns[(columns >= start) & (columns < end)]
        for a, b in zip(selected[:-1], selected[1:]):
            if b <= a+1:
                continue
            t = (pos[a+1:b] - pos[a]) / (pos[b] - pos[a])
            err = np.linalg.norm(xy[a+1:b] - (xy[a] + t[:, None]*(xy[b]-xy[a])), axis=1)
            result = max(result, float(err.max()))
    return result


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('file', type=Path)
    parser.add_argument('--vertices', type=int, default=6250)
    parser.add_argument('--texture', action='store_true')
    args = parser.parse_args()
    before = digest(args.file)
    profile = read_bubbles_txt(args.file).profile
    entry = Entry.create('coverage-test', args.file, profile)
    track = build_scene([entry], {profile.source: 'EPSG:4326'}, entry.id, max_points=50000).tracks[0]
    n = len(track.positions)
    if any(np.any(np.diff(track.positions[a:b]) != 1) for a,b in track.segments):
        raise RuntimeError('The input navigation was reduced: the XY bound would be incomplete.')
    nr = min(profile.shape[0], max(2, int(np.sqrt(args.vertices*profile.shape[0]/n))))
    nc = min(n, max(2, args.vertices//nr))
    rows = np.linspace(0, profile.shape[0]-1, nr, dtype=np.int64)
    uniform = np.linspace(0, n-1, nc, dtype=np.int64)
    start = perf_counter()
    chosen = select_navigation(track.positions, track.points[:, :2], track.segments,
                               max_columns=nc, tolerance_m=0.)
    selection_seconds = perf_counter()-start
    measurements = {}
    masks = {}
    for name, columns in (('uniform', uniform), ('adaptive', chosen.indices)):
        start = perf_counter()
        keep = face_mask(profile, track, rows, columns)
        traces = np.asarray(track.positions)[columns]
        areas = np.diff(rows)[:,None] * np.diff(traces)[None,:]
        retained, total = int(areas[keep].sum()), int(areas.sum())
        masks[name] = keep
        measurements[name] = {'columns': len(columns), 'max_xy_error_m': max_error(track, columns),
            'retained_source_cell_intervals': retained, 'total_source_cell_intervals': total,
            'coverage_seconds': perf_counter()-start}
    start = perf_counter()
    preserved = preserves_visible_support(track.positions[uniform], masks['uniform'],
                                          track.positions[chosen.indices], masks['adaptive'])
    comparison_seconds = perf_counter()-start
    actual=[]
    for enabled in (False,True):
        start=perf_counter()
        actual.append(seismic_curtain(profile,track,velocity_m_s=1500.,reference_z_m=0.,
            vertical_reference='Relative zero TWT (diagnostic)',max_vertices=args.vertices,
            adaptive_navigation=enabled))
        measurements['integrated_'+('adaptive' if enabled else 'uniform')] = {
            'seconds':perf_counter()-start, 'faces':len(actual[-1].faces)}
    old_columns=np.unique(actual[0].trace_indices)
    new_columns=np.unique(actual[1].trace_indices)
    nrows=len(actual[0].vertices)//len(old_columns)
    if not preserves_visible_support(old_columns,_curtain_keep(actual[0],nrows,len(old_columns)),
            new_columns,_curtain_keep(actual[1],nrows,len(new_columns))):
        raise RuntimeError('The integrated candidate lost visible support.')
    for i,name in enumerate(('integrated_uniform','integrated_adaptive')):
        lookup=np.searchsorted(track.positions,np.unique(actual[i].trace_indices))
        measurements[name]['max_xy_error_m']=max_error(track,lookup)
    if args.texture:
        start=perf_counter()
        payload=prepare_curtain(profile,track,velocity_m_s=1500.,reference_z_m=0.,
            vertical_reference='Relative zero TWT (diagnostic)',max_vertices=args.vertices,
            max_texture_pixels=120000)
        if 'texture' not in payload:
            raise RuntimeError('Textured payload was not produced: '+payload.get('texture_note',''))
        uv=np.asarray(payload['texture']['uv']);traces=np.asarray(payload['trace_indices'])
        expected=(traces-traces.min())/(traces.max()-traces.min())
        if not np.allclose(uv[:,0],expected,rtol=0,atol=5.1e-7):
            raise RuntimeError('Texture U does not match the original trace indices.')
        measurements['integrated_textured_payload']={'seconds':perf_counter()-start,
            'vertices':len(payload['vertices']),'faces':len(payload['faces']),
            'texture_pixels':payload['texture']['width']*payload['texture']['height']}
    if digest(args.file) != before:
        raise RuntimeError('The source changed during the experiment.')
    print(json.dumps({'file': str(args.file), 'source_sha256': before, 'rows': nr,
                      'column_budget': nc, 'adaptive_selection_seconds': selection_seconds,
                      'adaptive_preserves_every_uniform_cell': preserved,
                      'exact_support_comparison_seconds': comparison_seconds,
                      'results': measurements}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
