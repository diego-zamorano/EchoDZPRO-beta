"""Icon used to distinguish 3D viewer windows from the main application."""

from pathlib import Path


def icon_3d():
    """Load the navy 3D icon with orange acoustic waves."""
    from PySide6.QtGui import QIcon
    return QIcon(str(Path(__file__).with_name('app_icon_3d.png')))


def prepare_3d_process():
    """Give the isolated viewer its own Windows taskbar identity."""
    import sys
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('EchoDZPRO.Viewer3D')
