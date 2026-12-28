"""Native GUI/VTK coverage for transactional picking clips."""
from dataclasses import replace
import os
import pytest

pytestmark=pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')


def scene_two():
    from echodzpro.scene3d.launch import _payload
    from test_scene3d_picking_cut_values import make_entry
    first=make_entry('Seismics');second=replace(first,id='second-entry')
    entries=[first,second]
    payload=_payload(entries,{},first.id,curtain_options={e.id:(1500.,None,99.,False) for e in entries})
    return payload,entries


def create(qtbot,monkeypatch):
    from PySide6.QtWidgets import QMessageBox
    from echodzpro.scene3d.worker import create_window,validate_payload
    payload,entries=scene_two()
    warnings=[];messages=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    monkeypatch.setattr(QMessageBox,'information',lambda p,t,v:messages.append(v))
    window=create_window(validate_payload(payload));qtbot.addWidget(window)
    window.show();window._vtk_widget.Initialize()
    rows=[r for r in window._scene_layers if r[0].parent().text(0)=='Seismic curtains']
    assert len(rows)==2
    return window,entries,rows,warnings,messages


def test_group_action_applies_reversible_snapshot_and_stale_restores_source(qtbot,monkeypatch):
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QDialog
    import echodzpro.scene3d.picking_clip_ui as ui
    window,entries,rows,warnings,messages=create(qtbot,monkeypatch)
    from vtkmodules.util.numpy_support import vtk_to_numpy
    source=rows[0][1];source.SetPosition(10.,20.,30.);source.SetScale(1.,1.,2.)
    source.GetProperty().SetOpacity(.63);rows[0][2].setValue(63)
    texture=source.GetTexture();assert texture is not None
    original_rgba=vtk_to_numpy(texture.GetInput().GetPointData().GetScalars()).copy()
    checks=[];window._request_cut_check=lambda cb:(checks.append(True),cb(True))
    class FakeDialog:
        def __init__(self,choices,parent):
            assert {c.entry_id for c in choices}=={e.id for e in entries}
            self.selection={entries[0].id:1}
        def exec(self):return QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui,'PickingClipDialog',FakeDialog)
    group=rows[0][0].parent();menu=window._make_layer_menu(group)
    action=menu.findChild(QAction,'hideAbovePicking3D');assert action is not None
    action.trigger();qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings and len(checks)==2
    clips=[r for r in window._scene_layers if '[snapshot]' in r[0].text(0)]
    assert len(clips)==1 and clips[0][1].GetVisibility() and not rows[0][1].GetVisibility()
    assert clips[0][1].GetPosition()==(10.,20.,30.) and clips[0][1].GetScale()==(1.,1.,2.)
    assert clips[0][1].GetProperty().GetOpacity()==pytest.approx(.63)
    assert clips[0][1].GetTexture() is texture
    assert (vtk_to_numpy(texture.GetInput().GetPointData().GetScalars())==original_rgba).all()
    assert clips[0][1].GetMapper().GetInput().GetPointData().GetTCoords() is not None
    assert clips[0][1].GetMapper().GetInput().GetPointData().GetArray('Source trace index') is None
    assert messages and 'trace intervals without picking' in messages[0]
    window._set_snapshot_stale(True)
    assert not any('[snapshot]' in r[0].text(0) for r in window._scene_layers)
    assert rows[0][1].GetVisibility()
    window.close()


def test_cancel_on_stale_during_numeric_work_leaves_scene_unchanged(qtbot,monkeypatch):
    from threading import Event
    import echodzpro.scene3d.picking_clip_batch_prototype as module
    actual=module.clip_picking_batch;entered=Event();release=Event()
    def slow(*args,**kwargs):
        entered.set();assert release.wait(5);kwargs['check']()
        return actual(*args,**kwargs)
    monkeypatch.setattr(module,'clip_picking_batch',slow)
    window,entries,rows,warnings,_=create(qtbot,monkeypatch)
    window._request_cut_check=lambda cb:cb(True)
    original=[bool(r[1].GetVisibility()) for r in rows]
    window._start_picking_clip({entries[0].id:1},{entries[0].id:rows[0]})
    assert entered.wait(5);window._set_snapshot_stale(True);release.set()
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=10000)
    assert not warnings and not any('[snapshot]' in r[0].text(0) for r in window._scene_layers)
    assert [bool(r[1].GetVisibility()) for r in rows]==original
    window.close()


def test_processing_update_invalidates_cut_and_restores_original(qtbot,monkeypatch):
    window,entries,rows,warnings,_=create(qtbot,monkeypatch)
    window._request_cut_check=lambda cb:cb(True)
    window._start_picking_clip({entries[0].id:1},{entries[0].id:rows[0]})
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert not warnings and any('[snapshot]' in r[0].text(0) for r in window._scene_layers)
    window._update_processing_curtains([{'entry_id':entries[0].id,'curtain':None}])
    assert not any('[snapshot]' in r[0].text(0) for r in window._scene_layers)
    assert rows[0][1].GetVisibility() and window._picking_cuts_invalid
    window.close()


def test_restore_full_curtain_removes_snapshot_and_shows_full_source(qtbot,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction
    from vtkmodules.util.numpy_support import vtk_to_numpy
    window,entries,rows,warnings,_=create(qtbot,monkeypatch)
    window._request_cut_check=lambda cb:cb(True)
    source=rows[0];mesh=source[1].GetMapper().GetInput()
    before=vtk_to_numpy(mesh.GetPoints().GetData()).copy()
    window._start_picking_clip({entries[0].id:1},{entries[0].id:source})
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    clip=next(r for r in window._scene_layers if '[snapshot]' in r[0].text(0))
    source[0].setCheckState(0,Qt.CheckState.Checked)
    assert source[1].GetVisibility() and clip[1].GetVisibility()
    action=window._make_layer_menu(clip[0]).findChild(QAction,'restoreFullCurtain3D')
    assert action is not None;action.trigger()
    assert not warnings and source[1].GetVisibility()
    assert not any('[snapshot]' in r[0].text(0) for r in window._scene_layers)
    assert not window._picking_cut_links
    import numpy as np
    np.testing.assert_array_equal(vtk_to_numpy(mesh.GetPoints().GetData()),before)
    window.close()


def test_failed_second_commit_rolls_back_all_layers(qtbot,monkeypatch):
    window,entries,rows,warnings,_=create(qtbot,monkeypatch)
    window._request_cut_check=lambda cb:cb(True)
    real=window._scene_add_layer;calls=[]
    def fail_second(*args,**kwargs):
        calls.append(1)
        if len(calls)==2:raise RuntimeError('injected commit failure')
        return real(*args,**kwargs)
    window._scene_add_layer=fail_second
    original=[(r[0].checkState(0),bool(r[1].GetVisibility())) for r in rows]
    window._start_picking_clip({e.id:1 for e in entries},{e.id:r for e,r in zip(entries,rows)})
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert warnings and 'injected commit failure' in warnings[-1]
    assert not any('[snapshot]' in r[0].text(0) for r in window._scene_layers)
    assert [(r[0].checkState(0),bool(r[1].GetVisibility())) for r in rows]==original
    window.close()


def test_rejected_commit_check_keeps_scene_unchanged(qtbot,monkeypatch):
    window,entries,rows,warnings,_=create(qtbot,monkeypatch)
    window._request_cut_check=lambda cb:cb(False)
    original=[bool(r[1].GetVisibility()) for r in rows]
    window._start_picking_clip({entries[0].id:1},{entries[0].id:rows[0]})
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=15000)
    assert warnings and 'could not be verified' in warnings[-1]
    assert not any('[snapshot]' in r[0].text(0) for r in window._scene_layers)
    assert [bool(r[1].GetVisibility()) for r in rows]==original
    window.close()


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_DICKSON_LONG') and os.getenv('ECHODZPRO_TEST_DICKSON_PICK')),
                    reason='Real complete Dickson profile and matching picking required')
def test_complete_dickson_manual_picking_with_texture(qtbot,monkeypatch):
    import hashlib,time
    import numpy as np
    from pathlib import Path
    from PySide6.QtWidgets import QMessageBox
    from vtkmodules.util.numpy_support import vtk_to_numpy
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.picking.files import load_picking
    from echodzpro.projects import Entry
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.worker import create_window,validate_payload
    path=Path(os.environ['ECHODZPRO_TEST_DICKSON_LONG']);pick=Path(os.environ['ECHODZPRO_TEST_DICKSON_PICK'])
    def digest(p):
        with p.open('rb') as stream:return hashlib.file_digest(stream,'sha256').digest()
    before=[digest(p) for p in (path,pick)]
    profile=read_bubbles_txt(path).profile;catalog=load_picking(profile,pick)
    entry=replace(Entry.create('dickson',path,profile),catalog=catalog)
    payload=_payload([entry],{profile.source:'EPSG:4326'},entry.id,
                     curtain_options={entry.id:(1500.,None,99.,False)})
    warnings=[];messages=[]
    monkeypatch.setattr(QMessageBox,'warning',lambda p,t,v:warnings.append(v))
    monkeypatch.setattr(QMessageBox,'information',lambda p,t,v:messages.append(v))
    window=create_window(validate_payload(payload));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._request_cut_check=lambda cb:cb(True)
    original=next(r for r in window._scene_layers if r[0].parent().text(0)=='Seismic curtains')
    original_data=original[1].GetMapper().GetInput();before_points=vtk_to_numpy(original_data.GetPoints().GetData()).copy()
    texture=original[1].GetTexture();assert texture is not None
    rgba=vtk_to_numpy(texture.GetInput().GetPointData().GetScalars()).copy()
    original[1].SetPosition(0.,0.,30.);original[1].SetScale(1.,1.,2.)
    start=time.perf_counter();window._start_picking_clip({entry.id:catalog.active_id},{entry.id:original})
    qtbot.waitUntil(lambda:window._terrain_job is None,timeout=60000)
    elapsed=time.perf_counter()-start
    assert not warnings
    derived=next(r for r in window._scene_layers if '[snapshot]' in r[0].text(0))
    assert derived[1].GetVisibility() and not original[1].GetVisibility()
    assert derived[1].GetPosition()==(0.,0.,30.) and derived[1].GetScale()==(1.,1.,2.)
    assert derived[1].GetTexture() is texture
    np.testing.assert_array_equal(vtk_to_numpy(texture.GetInput().GetPointData().GetScalars()),rgba)
    data=derived[1].GetMapper().GetInput();xyz=vtk_to_numpy(data.GetPoints().GetData())
    uv=vtk_to_numpy(data.GetPointData().GetTCoords());assert data.GetNumberOfPolys()>0
    # U is a rounded 3D display coordinate, so omit near-integer boundaries
    # adjacent to unknown picks and allow 2 cm for quantization/interpolation.
    trace=uv[:,0]*(profile.shape[1]-1);left=np.floor(np.clip(trace,0,profile.shape[1]-1)).astype(int)
    right=np.minimum(left+1,profile.shape[1]-1);alpha=trace-left
    picks=catalog.project(catalog.active_id)[0];expected=-.75*(picks[left]*(1-alpha)+picks[right]*alpha)
    mask=(alpha>.02)&(alpha<.98)&np.isfinite(expected)
    assert mask.any() and np.max(xyz[mask,2]-expected[mask])<.02
    assert data.GetPointData().GetArray('Source trace index') is None
    np.testing.assert_array_equal(vtk_to_numpy(original_data.GetPoints().GetData()),before_points)
    assert [digest(p) for p in (path,pick)]==before
    print(f'Complete Dickson picking clip elapsed: {elapsed:.3f}s; triangles={data.GetNumberOfPolys()}')
    window.close()
