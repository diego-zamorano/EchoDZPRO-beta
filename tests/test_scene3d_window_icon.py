from pathlib import Path

from PySide6.QtGui import QIcon,QImage

from echodzpro.scene3d.window_icon import icon_3d


def test_3d_window_icon_loads_separately_from_main_icon(qtbot):
    icon=icon_3d()
    assert not icon.isNull()
    image=icon.pixmap(64,64).toImage().convertToFormat(QImage.Format.Format_RGB32)
    assert (image.width(),image.height())==(64,64)
    background=image.pixelColor(32,5)
    assert background.blue()>background.red() and background.blue()>background.green()
    wave=image.pixelColor(32,31)
    assert wave.red()>200 and wave.green()>80 and wave.blue()<70
    dot=image.pixelColor(32,14)
    assert dot.red()>180 and dot.green()<120 and dot.blue()<120
    root=Path(__file__).resolve().parents[1]
    assert (root/'echodzpro'/'ui'/'app_icon.ico').is_file()
    spec=(root/'EchoDZPRO.spec').read_text(encoding='utf-8')
    assert "app_icon_3d.png" in spec


def test_main_executable_icon_uses_downward_white_waves(qtbot):
    root=Path(__file__).resolve().parents[1]
    image=QIcon(str(root/'echodzpro'/'ui'/'app_icon.ico')).pixmap(64,64).toImage().convertToFormat(QImage.Format.Format_ARGB32)
    assert not image.isNull()
    background=image.pixelColor(32,5);dot=image.pixelColor(32,14);wave=image.pixelColor(32,31)
    assert background.blue()>background.red() and dot.green()>180 and dot.blue()>150
    assert min(wave.red(),wave.green(),wave.blue())>220


def test_windows_3d_process_has_distinct_taskbar_id():
    import subprocess,sys
    import pytest
    if sys.platform!='win32':pytest.skip('Windows taskbar identity')
    code="""
import ctypes
from echodzpro.scene3d.window_icon import prepare_3d_process
prepare_3d_process()
value=ctypes.c_wchar_p()
result=ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(value))
assert result==0 and value.value=='EchoDZPRO.Viewer3D'
ctypes.windll.ole32.CoTaskMemFree(ctypes.cast(value,ctypes.c_void_p))
"""
    subprocess.run([sys.executable,'-c',code],check=True,timeout=15)
