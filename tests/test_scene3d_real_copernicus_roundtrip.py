"""Opt-in roundtrip with a real Todos los Santos profile and Copernicus DEM."""
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

pytestmark = pytest.mark.skipif(
    not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_REAL_COPERNICUS')
         and os.getenv('ECHODZPRO_TEST_TODOS_SANTOS')),
    reason='Explicit real profile and online Copernicus test not configured')


def test_real_copernicus_project_roundtrip(tmp_path, qtbot, monkeypatch):
    import copy
    from echodzpro.projects import Entry, Project, save_project
    from echodzpro.readers.bubbles_txt import read_bubbles_txt
    from echodzpro.readers.io import CancellationToken
    from echodzpro.readers.rsd_project import reopen_rsd
    from echodzpro.scene3d.launch import _payload
    from echodzpro.scene3d.project_scene import capture_scene, restore_scene
    from echodzpro.scene3d.project_terrain import capture as capture_terrain
    from echodzpro.scene3d.project_scene_resource import resolve
    from echodzpro.scene3d.terrain_display import elevation_rgba
    from echodzpro.scene3d.terrain_online import prepare_online_terrain
    from echodzpro.scene3d.terrain_render import build_terrain_actors
    from echodzpro.scene3d.worker import create_window

    source = Path(os.environ['ECHODZPRO_TEST_TODOS_SANTOS'])
    assert source.name == 'bp_trz_2024-01-19_10-30-47.txt'
    def digest(path):
        with path.open('rb') as file:
            return hashlib.file_digest(file, 'sha256').hexdigest()
    before = digest(source)
    profile = read_bubbles_txt(source, cache_directory=tmp_path).profile
    entry = Entry.create('Todos los Santos', source, profile)
    payload = _payload([entry], {profile.source: 'EPSG:4326'}, entry.id,
        curtain_options={entry.id:(1500.,None,99.,False)}, basemap_enabled=False)
    assert -73.5 < payload['origin_lon'] < -71.5 and -42.0 < payload['origin_lat'] < -40.5
    scene = SimpleNamespace(origin_lon=payload['origin_lon'], origin_lat=payload['origin_lat'],
        local_crs=payload['local_crs'], tracks=tuple(SimpleNamespace(points=t['points']) for t in payload['tracks']))
    cache=Path(os.environ.get('ECHODZPRO_DEM_CACHE',str(tmp_path/'cache')))
    terrain = prepare_online_terrain(scene, cache, token=CancellationToken(),
        radius_km=0.5, resolution_m=30, fallback=True, water_mask_path='copernicus')
    assert terrain.source.startswith('Copernicus DEM') and len(terrain.vertices) > 100 and len(terrain.faces) > 100
    assert any('WBM' in warning for warning in terrain.warnings)
    satellite=bool(os.environ.get('ECHODZPRO_TEST_REAL_ESRI'))
    if satellite:
        from echodzpro.scene3d.tilemap import plan_tiles
        from echodzpro.scene3d.esri_tiles import fetch_mosaic
        from echodzpro.scene3d.esri_terrain import sample_mosaic_on_terrain
        from echodzpro.scene3d.imagery_mesh import refine_imagery_mesh
        ids=np.unique(terrain.faces.ravel())
        image_scene=SimpleNamespace(origin_lon=scene.origin_lon, origin_lat=scene.origin_lat,
            local_crs=scene.local_crs, tracks=(SimpleNamespace(points=terrain.vertices[ids]),))
        mosaic=fetch_mosaic(plan_tiles(image_scene,cap=16),check=CancellationToken().check)
        render_terrain=refine_imagery_mesh(terrain,check=CancellationToken().check)
        colors,coverage=sample_mosaic_on_terrain(mosaic,render_terrain,scene,
            check=CancellationToken().check,include_face_coverage=True)
    else:
        render_terrain=terrain;colors=elevation_rgba(terrain);coverage=None
    first = create_window(payload); qtbot.addWidget(first); first.show(); first._vtk_widget.Initialize()
    actors=build_terrain_actors(render_terrain,colors,texture_faces=coverage)
    if satellite:assert actors.textured_faces > 0
    first._install_terrain(terrain,actors,True,
        satellite=satellite,style='satellite' if satellite else 'elevation',visual_overlay=True)
    before_snapshot=capture_terrain(first)
    first_profile = next((r, a) for r, a, _ in first._scene_layers
        if first._scene_layer_metadata[id(r)].get('kind') == 'curtain')
    assert first_profile[1].GetVisibility()
    stage = tmp_path/('.echo-scene-'+'a'*32+'-real'); stage.mkdir()
    state = capture_scene(first, payload, resource_root=stage)
    assert not state['unsupported']
    project = Project([entry]); project._scene3d_state = state; project._scene3d_staging_root = stage
    path = save_project(project, tmp_path/'real_copernicus.echo')
    reopened = reopen_rsd(path, mixed=True).project
    restored_state = copy.deepcopy(reopened._scene3d_state)
    resource = resolve(restored_state['terrain'], reopened._scene3d_base, token=CancellationToken())
    restored_state['terrain']['path'] = str(resource)
    second = create_window(payload); qtbot.addWidget(second); second.show(); second._vtk_widget.Initialize()
    assert restore_scene(second, payload, restored_state) == []
    assert second._terrain_data.source == terrain.source
    np.testing.assert_array_equal(second._terrain_data.vertices, terrain.vertices)
    np.testing.assert_array_equal(second._terrain_data.faces, terrain.faces)
    visual = next(a for r, a, _ in second._scene_layers if r.parent().text(0) == 'Terrain')
    assert visual.GetVisibility() and second._terrain_style == ('satellite' if satellite else 'elevation')
    after_snapshot=capture_terrain(second)
    assert before_snapshot.metadata==after_snapshot.metadata
    for key in before_snapshot.arrays:
        np.testing.assert_array_equal(before_snapshot.arrays[key],after_snapshot.arrays[key])
    second_profile = next((r, a) for r, a, _ in second._scene_layers
        if second._scene_layer_metadata[id(r)].get('kind') == 'curtain')
    assert second_profile[1].GetVisibility() and second._visual_overlay_height is not None
    assert digest(source) == before
    first._force_close = True; first.close(); second._force_close = True; second.close()
    # Exercise the actual 2D-to-child IPC restore and a second scene capture.
    from echodzpro.ui.main import MainWindow
    from echodzpro.ui.qt_tiles import TileLayer
    monkeypatch.setattr(TileLayer, 'schedule', lambda *args: None)
    main = MainWindow(); qtbot.addWidget(main, before_close_func=lambda obj:setattr(obj, '_dirty', False))
    main.attach_project(reopened); main.show()
    monkeypatch.setattr(main.track_plot, 'source_reference', lambda profile:'EPSG:4326')
    with monkeypatch.context() as patch:
        packed=os.environ.get('ECHODZPRO_TEST_PACKAGED_3D')
        if packed:
            import sys
            assert Path(packed).is_file()
            patch.setattr(sys, 'frozen', True, raising=False)
            patch.setattr(sys, 'executable', packed)
        main.actions['scene3d'].trigger(); child = main._scene3d_process
        qtbot.waitUntil(lambda:child._project_scene_restore_result is not None or
            (child.job is None and child.process is None), timeout=60000)
        assert child.ready and child._project_scene_restore_result == []
        state_from_child = child.capture_project_scene(tmp_path/'second.echo')
        assert state_from_child['terrain']['sha256'] and not state_from_child['unsupported']
        child.release_project_scene_staging(); child.stop()
    main._dirty = False; main.close()
    assert digest(source) == before
