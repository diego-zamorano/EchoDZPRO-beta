import json
import os
from pathlib import Path
import subprocess
import sys
import pytest


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_synthetic_3d_diagnostic_in_separate_process():
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run([sys.executable,str(root/'EchoDZPRO.py'),'--check-3d'],cwd=root,
                          capture_output=True,text=True,timeout=45)
    assert result.returncode==0,result.stderr
    info=json.loads(result.stdout)
    assert info['result']=='PASS' and info['framebuffer_width']>=100
    assert info['framebuffer_height']>=100 and info['distinct_rgb_colors']>=20
    assert info['orientation_changed_pixels']>=10 and info['terrain_changed_pixels']>=100
    assert 'not a desktop compositor' in info['scope']


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
@pytest.mark.parametrize('failure, message', [('transparent terrain','terrain did not affect'),
                                               ('disabled marker','orientation marker is unavailable')])
def test_diagnostic_rejects_missing_graphics_component(qtbot,monkeypatch,failure,message):
    from echodzpro.scene3d import worker
    from echodzpro.scene3d.selftest import run_selftest
    create=worker.create_window
    def broken(payload):
        window=create(payload)
        install=window._install_terrain
        def install_broken(*args,**kwargs):
            install(*args,**kwargs)
            if failure=='transparent terrain':
                actor=next(actor for row,actor,_ in window._scene_layers if row.parent().text(0)=='Terrain')
                actor.GetProperty().SetOpacity(0.)
            else:
                window._orientation_marker.SetEnabled(0)
        window._install_terrain=install_broken
        return window
    monkeypatch.setattr(worker,'create_window',broken)
    with pytest.raises(RuntimeError,match=message):
        run_selftest()


def test_diagnostic_rejects_combined_commands():
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run([sys.executable,str(root/'EchoDZPRO.py'),'--check-3d','--check'],
                          cwd=root,capture_output=True,text=True,timeout=15)
    assert result.returncode!=0 and 'cannot be combined' in result.stderr


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_synthetic_surface_export_diagnostic_in_separate_process():
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run([sys.executable,str(root/'EchoDZPRO.py'),'--check-3d-export'],cwd=root,
                          capture_output=True,text=True,timeout=45)
    assert result.returncode==0,result.stderr
    info=json.loads(result.stdout)
    assert info['result']=='PASS' and info['valid_pixels']==4 and info['gap_pixels']==2
    assert 'not field or scientific validation' in info['scope']


def test_surface_diagnostic_rejects_combined_commands():
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run([sys.executable,str(root/'EchoDZPRO.py'),'--check-3d-export','--check'],
                          cwd=root,capture_output=True,text=True,timeout=15)
    assert result.returncode!=0 and 'cannot be combined' in result.stderr


@pytest.mark.skipif(not os.environ.get('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_surface_diagnostic_detects_incorrect_export(monkeypatch):
    from echodzpro.scene3d import surface_grid
    from echodzpro.scene3d.surface_export_selftest import run_selftest
    export=surface_grid.export_grid
    def damaged(*args,**kwargs):
        result=export(*args,**kwargs)
        import rasterio
        with rasterio.open(args[2],'r+') as raster:
            values=raster.read(1);values[0,0]+=1;raster.write(values,1)
        return result
    monkeypatch.setattr(surface_grid,'export_grid',damaged)
    with pytest.raises(RuntimeError,match='failed independent verification'):
        run_selftest()
