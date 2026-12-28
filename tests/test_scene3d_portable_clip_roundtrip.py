"""Check a scene produced through the packaged application's real RSD UI."""
import os
from pathlib import Path

import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_PORTABLE_CLIP'),
                    reason='A scene exported by the portable application is required')
def test_packaged_real_sonar_clip_archive():
    from echodzpro.scene3d.import_scene import load_scene

    _, layers = load_scene(Path(os.environ['ECHODZPRO_TEST_PORTABLE_CLIP']))
    clipped = [(meta, mesh) for meta, mesh in layers if ' — Z [-12, -3] m' in meta['name']]
    assert len(clipped) == 1
    meta, mesh = clipped[0]
    assert mesh.GetNumberOfPolys() > 0
    assert mesh.GetBounds()[4:6] == pytest.approx((-12., -3.), abs=1e-5)
    assert mesh.GetPointData().GetArray('Source trace index') is None
    assert 'edge geometry interpolated' in meta['provenance']
    assert 'source unchanged' in meta['provenance']
    assert any('Traditional | ORIGINAL, acoustic range' in original['name']
               and ' — Z [' not in original['name'] and data.GetBounds()[4] < -12.
               for original, data in layers)


@pytest.mark.skipif(not (os.getenv('ECHODZPRO_TEST_3D') and os.getenv('ECHODZPRO_TEST_PORTABLE_CLIP')),
                    reason='Native VTK and a real portable scene are required')
def test_camera_steps_keep_real_sonar_scene_unchanged(qtbot):
    import hashlib
    import numpy as np
    from PySide6.QtWidgets import QToolButton
    from echodzpro.scene3d.import_scene import load_scene
    from echodzpro.scene3d.archive_viewer import create_archive_window
    path=Path(os.environ['ECHODZPRO_TEST_PORTABLE_CLIP'])
    before=hashlib.sha256(path.read_bytes()).digest()
    window=create_archive_window(*load_scene(path));qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    row=next(row for row in window._archive_rows if ' — Z [-12, -3] m' in row[0].text(0))
    bounds=row[1].GetMapper().GetInput().GetBounds()
    camera=window._vtk_renderer.GetActiveCamera();position=np.asarray(camera.GetPosition())
    actions={a.objectName():a for a in window.findChild(QToolButton,'cameraNavigate3D').menu().actions()}
    actions['cameraStep_orbit_right'].trigger();actions['cameraStep_pan_up'].trigger()
    assert not np.allclose(camera.GetPosition(),position)
    assert row[1].GetMapper().GetInput().GetBounds()==bounds
    window.close();assert hashlib.sha256(path.read_bytes()).digest()==before
