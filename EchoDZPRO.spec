# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.hooks import collect_all
from PyInstaller.utils.hooks import collect_submodules
import os
import re
from pathlib import Path

version_text = Path('echodzpro/__init__.py').read_text(encoding='utf-8')
version_match = re.search(r'__version__\s*=\s*["\']([^"\']+)', version_text)
if not version_match:
    raise RuntimeError('EchoDZPRO version not found.')
gui_executable_name = 'EchoDZPRO_v' + version_match.group(1)

datas = [('echodzpro\\ui\\probe.ui', 'echodzpro\\ui'), ('echodzpro\\ui\\main.ui', 'echodzpro\\ui'), ('echodzpro\\ui\\sonar_symbol.png', 'echodzpro\\ui'), ('docs', 'docs'), ('THIRD_PARTY_NOTICES.txt', '.')]
datas += [('echodzpro\\ui\\app_icon.ico', 'echodzpro\\ui')]
datas += [('echodzpro\\scene3d\\app_icon_3d.png', 'echodzpro\\scene3d')]
datas += [('licenses', 'licenses')]
binaries = []
hiddenimports = collect_submodules('numpy._core') + collect_submodules('scipy')
datas += collect_data_files('pyproj')
tmp_ret = collect_all('rasterio')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
if os.environ.get('ECHO_BUILD_3D') == '1':
    hiddenimports += ['echodzpro.scene3d.detail_tiles', 'echodzpro.scene3d.detail_controller',
                      'echodzpro.scene3d.detail_overlay', 'echodzpro.scene3d.detail_mesh',
                      'echodzpro.scene3d.visible_texture_bounds', 'echodzpro.scene3d.reference_grid']
    import vtkmodules
    vtk_package = Path(vtkmodules.__file__).resolve().parent
    vtk_libs = vtk_package.parent / 'vtk.libs'
    if not vtk_libs.is_dir():
        raise RuntimeError('VTK runtime libraries not found.')
    binaries += [(str(path), 'vtk.libs') for path in vtk_libs.glob('*.dll')]
    # VTK resolves many extension modules and Python overrides dynamically.
    binaries += [(str(path), 'vtkmodules') for path in vtk_package.glob('*.pyd')]
    for name in ('util', 'numpy_interface'):
        for path in (vtk_package / name).rglob('*.py'):
            dest = (Path('vtkmodules') / path.relative_to(vtk_package).parent).as_posix()
            datas.append((str(path), dest))


a = Analysis(
    ['EchoDZPRO.py'],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=gui_executable_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon='echodzpro\\ui\\app_icon.ico',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
cli = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='EchoDZPRO-CLI',
    contents_directory='.',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    icon='echodzpro\\ui\\app_icon.ico',
)
coll = COLLECT(
    exe,
    cli,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='EchoDZPRO',
)
