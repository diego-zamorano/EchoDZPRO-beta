import numpy as np
import pytest
from echodzpro.scene3d.geometry import SceneError
from echodzpro.scene3d.picking_clip_batch_prototype import PickingClipSnapshot, clip_picking_batch
from test_scene3d_picking_subdivision_prototype import mesh


def snapshot(key,picks=None,*,uv=True):
    points,faces,values,traces,coords=mesh()
    return PickingClipSnapshot(key,'P1',points,faces,values,traces,
        np.array([-2.,-5.,-1.]) if picks is None else np.asarray(picks,dtype=float),
        curtain_reference='native z',picking_reference='native z',uv=coords if uv else None)


def test_two_unique_inputs_succeed_and_keep_snapshots_independent():
    first=snapshot('first');second=snapshot('second',uv=False)
    before=[a.copy() for a in (first.vertices,first.faces,first.amplitudes,first.picking_z)]
    result=clip_picking_batch([first,second])
    assert isinstance(result,tuple) and [r.key for r in result]==['first','second']
    assert all(r.result.faces.size for r in result)
    assert result[0].result.uv is not None and result[1].result.uv is None
    for a,previous in zip((first.vertices,first.faces,first.amplitudes,first.picking_z),before):
        np.testing.assert_array_equal(a,previous)
        assert not a.flags.writeable
        with pytest.raises(ValueError):a.setflags(write=True)
    assert not np.shares_memory(result[0].result.vertices,first.vertices)
    assert not result[0].result.vertices.flags.writeable


def test_duplicate_sources_invalid_selection_and_invalid_budget_rejected():
    with pytest.raises(SceneError,match='only once'):
        clip_picking_batch([snapshot('same'),snapshot('same')])
    with pytest.raises(SceneError,match='bounded sequence'):
        clip_picking_batch(iter([snapshot('one')]))
    with pytest.raises(SceneError,match='budget'):
        clip_picking_batch([snapshot('one')],max_batch_bytes=8192,max_job_bytes=4096)
    with pytest.raises(SceneError,match='adjacent traces'):
        snapshot('missing',[np.nan,-2.,np.nan])


def test_error_on_second_source_raises_and_never_mutates_first():
    first=snapshot('first');second=snapshot('second',[-100.,-100.,-100.])
    before=[s.vertices.copy() for s in (first,second)]
    with pytest.raises(SceneError,match='No curtain faces remain'):
        clip_picking_batch([first,second])
    for s,previous in zip((first,second),before):np.testing.assert_array_equal(s.vertices,previous)


def test_cancellation_after_first_result_returns_no_partial_batch(monkeypatch):
    import echodzpro.scene3d.picking_clip_batch_prototype as module
    actual=module.subdivide_below_picking;state={'finished':0}
    def tracked(*args,**kwargs):
        result=actual(*args,**kwargs);state['finished']+=1;return result
    monkeypatch.setattr(module,'subdivide_below_picking',tracked)
    def cancel_after_first():
        if state['finished']:raise RuntimeError('cancelled')
    first=snapshot('first');second=snapshot('second');before=first.vertices.copy()
    with pytest.raises(RuntimeError,match='cancelled'):
        clip_picking_batch([first,second],check=cancel_after_first)
    assert state['finished']==1
    np.testing.assert_array_equal(first.vertices,before)


def test_snapshot_copies_input_and_rejects_mismatched_references():
    p,f,v,t,uv=mesh();picks=np.full(3,-3.)
    s=PickingClipSnapshot('a','P1',p,f,v,t,picks,curtain_reference='z',picking_reference='z',uv=uv)
    p[0,0]=123;picks[:]=np.nan
    assert s.vertices[0,0]==0 and np.isfinite(s.picking_z).all()
    with pytest.raises(SceneError,match='references'):
        PickingClipSnapshot('a','P1',p,f,v,t,np.full(3,-3.),curtain_reference='a',picking_reference='b',uv=uv)
