"""Exercise a VTK click on a real curtain, without altering the source."""
import numpy as np


def assert_curtain_click(window,entry,scene,reference,actor):
    from echodzpro.scene3d.navigation_selection import trace_for_hit
    from echodzpro.scene3d.profile_selection import _curtain_hit
    mesh=actor.GetMapper().GetInput();candidates=[]
    # Find an actual triangle whose centre has an unambiguous source trace.
    for cell_id in np.linspace(0,mesh.GetNumberOfCells()-1,min(1000,mesh.GetNumberOfCells()),dtype=int):
        cell=mesh.GetCell(int(cell_id));coords=np.array([mesh.GetPoint(cell.GetPointId(i)) for i in range(3)])
        center=coords.mean(axis=0);candidate=_curtain_hit(actor,int(cell_id),center)
        if candidate is None or 'traces' not in candidate:continue
        ends=np.asarray(candidate['ends']);span=np.linalg.norm(ends[1]-ends[0])
        height=np.ptp(coords[:,2])
        if span<.02 or height<1e-8:continue
        index=trace_for_hit(entry.profile,reference,scene,entry.id,candidate)
        if index is not None:
            candidates.append((center,ends,span,height,index))
            if len(candidates)>=40:break
    assert candidates,'No physically resolvable test triangle in the supplied recording'
    renderer=window._vtk_renderer;camera=renderer.GetActiveCamera()
    hit=actual=None
    for center,ends,span,height,_ in candidates:
        direction=(ends[1]-ends[0])/span;normal=np.array([-direction[1],direction[0],0.])
        extent=max(span,height,1.);camera.SetFocalPoint(*center);camera.SetPosition(*(center+normal*extent*10))
        camera.SetViewUp(0,0,1);camera.ParallelProjectionOn();camera.SetParallelScale(extent*1.5)
        renderer.ResetCameraClippingRange();window._vtk_widget.GetRenderWindow().Render()
        renderer.SetWorldPoint(*center,1.);renderer.WorldToDisplay();x,y,_=renderer.GetDisplayPoint()
        window._vtk_interactor.SetEventPosition(round(x),round(y));seen=[]
        window._profile_selection_callback=lambda *args:seen.append(args)
        tool=window._profile_selection_tool;tool.set_enabled(True);tool._press(None,None);tool._release(None,None)
        if not seen or seen[0][0]!=entry.id or seen[0][1] is None:continue
        hit=seen[0][1]
        assert hit['kind']=='curtain' and 'traces' in hit
        actual=trace_for_hit(entry.profile,reference,scene,entry.id,hit)
        # A curved or overlapping curtain can intercept the ray before its target.
        # An ambiguous intercepted trace must be rejected, not guessed.
        if actual is not None:break
    assert actual is not None and min(hit['traces'])<=actual<=max(hit['traces']), f'actual={actual}, hit={hit}'
    # Another part of a curved line can occlude the aimed triangle. Verify
    # the picked face itself against transformed source navigation.
    from pyproj import Transformer
    from echodzpro.scene3d.geometry import _source_crs
    ids=np.arange(min(hit['traces']),max(hit['traces'])+1)
    coordinates=entry.profile.coordinates
    tx=Transformer.from_crs(_source_crs(entry.profile,reference),scene['local_crs'],always_xy=True,
                            allow_ballpark=False,only_best=True)
    sx,sy=tx.transform(coordinates.x[ids],coordinates.y[ids],errcheck=True)
    first,last=np.asarray(hit['ends'],dtype=float);delta=last-first
    fraction=np.clip(np.dot(np.asarray(hit['xy'])-first,delta)/np.dot(delta,delta),0,1)
    point=first+fraction*delta
    nearest=int(ids[np.argmin(np.hypot(np.asarray(sx)-point[0],np.asarray(sy)-point[1]))])
    assert actual==nearest
    return hit,actual
