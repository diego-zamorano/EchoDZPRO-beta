"""Checks executable without Qt: release consistency and UI XML contract."""
import subprocess
import sys
import tomllib
from pathlib import Path
from xml.etree import ElementTree as ET
from echodzpro import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_release_identity():
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']
    assert (tuple(map(int, __version__.split('.'))) + (0,))[:3] == tuple(map(int, project['version'].split('.')))
    assert project['requires-python'] == '==3.13.5'


def test_ui_structure():
    root = ET.parse(ROOT / 'echodzpro/ui/probe.ui').getroot()
    assert root.tag == 'ui' and root.attrib['version'] == '4.0'
    widgets = {node.attrib['name']: node.attrib['class'] for node in root.iter('widget')}
    assert widgets['plotHost'] == 'QWidget'
    assert widgets['eventLabel'] == 'QLabel'
    assert widgets['closeButton'] == widgets['resetButton'] == 'QPushButton'
    assert 'plotLayout' in {n.attrib['name'] for n in root.iter('layout')}


def test_direct_dependencies_pinned():
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']
    pins = (ROOT / 'requirements.txt').read_text().splitlines() + (ROOT / 'requirements-core.txt').read_text().splitlines()
    assert all(dep in pins for dep in project['dependencies'])
    assert 'pytest-qt==4.4.0' in pins
    assert all('==' in line for line in pins if line and not line.startswith(('#', '-r ')))


def test_invalid_combined_mode():
    result = subprocess.run([sys.executable, str(ROOT/'EchoDZPRO.py'), '--check', '--smoke-gui'], capture_output=True, text=True)
    assert result.returncode == 2
    assert 'cannot be combined' in result.stderr


def test_missing_gui_dependency_diagnostic():
    # Force an import failure in a separate interpreter, even if Qt is installed.
    code = "import sys; sys.modules['pyqtgraph']=None; import EchoDZPRO; EchoDZPRO.main([])"
    result = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 2
    assert 'GUI dependencies unavailable' in result.stderr
