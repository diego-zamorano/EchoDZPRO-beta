import os
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK required')
def test_theme_clipboard_and_measure_are_in_left_rail(qtbot,monkeypatch):
    from PySide6.QtWidgets import QApplication,QPushButton
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    class Clipboard:
        image=None
        def setImage(self,image):self.image=image
    clipboard=Clipboard();monkeypatch.setattr(QApplication,'clipboard',lambda:clipboard)
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    assert not window.windowIcon().isNull()
    renderer=window._vtk_renderer;camera=renderer.GetActiveCamera();position=camera.GetPosition()
    before=tuple(renderer.GetBackground());assert min(before)>.9
    theme=window.findChild(QPushButton,'sceneTheme3D');copy=window.findChild(QPushButton,'copyScene3D')
    measure=window.findChild(QPushButton,'measure3D');rail=window.findChild(type(theme.parent()),'compactControls3D')
    assert rail is not None and all(rail.isAncestorOf(button) for button in (theme,copy,measure))
    theme.click();assert max(renderer.GetBackground())<.2 and camera.GetPosition()==position
    assert window._measurement_tool.actor.GetProperty().GetColor()==pytest.approx((.1,1.,.25))
    theme.click();assert renderer.GetBackground()==pytest.approx(before)
    measure.click();assert measure.isChecked() and window._measurement_tool.enabled
    measure.click();assert not measure.isChecked() and not window._measurement_tool.enabled
    copy.click();assert clipboard.image is not None and not clipboard.image.isNull()
    assert 'Vertical exaggeration' in clipboard.image.text('Description')
    assert camera.GetPosition()==position
    window.close()
