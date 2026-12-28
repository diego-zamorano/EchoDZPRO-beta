import copy
import os
import pytest


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_switching_from_sonar_to_seismic_updates_reference_and_png(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QFileDialog,QLabel,QMessageBox,QPushButton
    from echodzpro.scene3d.worker import create_window
    from echodzpro.ui.palettes import palette
    from test_scene3d_curtain_integration import scene_payload
    scene=scene_payload();sonar=copy.deepcopy(scene['curtains'][0])
    sonar.update(name='Sonar',entry_id='sonar',modality='ClearVu',active=True,
                 vertical_reference='Relative acoustic range; not physical depth or vertical datum',
                 vertical_quantity='Relative acoustic range, not verified physical depth or bathymetry',
                 amplitude_interpretation='Native counts',palette_name='Thermal',
                 colors=palette('Thermal').tolist(),display_levels=[0.,100.])
    scene['curtains'].append(sonar)
    window=create_window(scene);qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    labels=window.findChildren(QLabel)
    assert any('Sonar acoustic range shown' in label.text() for label in labels)
    seismic=next((row,actor) for row,actor,_ in window._scene_layers if row.parent().text(0)=='Seismic curtains')
    seismic[0].setCheckState(0,Qt.CheckState.Checked)
    assert seismic[1].GetVisibility()
    assert any('Relative navigation' in label.text() for label in labels)
    assert not any('Sonar acoustic range shown' in label.text() for label in labels)
    output=tmp_path/'scene.png'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(output),'PNG image (*.png)'))
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(args[-1]))
    menu=window.findChild(QPushButton,'exportScene3D').menu()
    next(a for a in menu.actions() if a.text()=='Image PNG…').trigger()
    caption=QImage(str(output)).text('Description')
    assert 'Relative navigation' in caption and 'Sonar acoustic range shown' not in caption
    window.close()


@pytest.mark.skipif(not os.getenv('ECHODZPRO_TEST_3D'),reason='Native VTK test not requested')
def test_png_does_not_include_hidden_water_reference(qtbot,tmp_path,monkeypatch):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QFileDialog,QMessageBox,QPushButton
    from echodzpro.scene3d.water_level import water_level
    from echodzpro.scene3d.worker import create_window
    from test_scene3d_curtain_integration import scene_payload
    window=create_window(scene_payload());qtbot.addWidget(window);window.show();window._vtk_widget.Initialize()
    window._apply_water_level(water_level(12,'EGM2008','Gauge 2024'))
    output=tmp_path/'scene.png'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *args:(str(output),'PNG image (*.png)'))
    monkeypatch.setattr(QMessageBox,'information',lambda *args:None)
    monkeypatch.setattr(QMessageBox,'warning',lambda *args:pytest.fail(args[-1]))
    menu=window.findChild(QPushButton,'exportScene3D').menu()
    action=next(a for a in menu.actions() if a.text()=='Image PNG…')
    action.trigger();caption=QImage(str(output)).text('Description')
    assert 'Water reference: 12 m (EGM2008)' in caption and 'not a shoreline' in caption
    seismic=next((row,actor) for row,actor,_ in window._scene_layers if row.parent().text(0)=='Seismic curtains')
    seismic[0].setCheckState(0,Qt.CheckState.Checked)
    assert seismic[1].GetVisibility()
    action.trigger();caption=QImage(str(output)).text('Description')
    assert 'Relative navigation' in caption and 'Water reference: 12 m' not in caption
    window.close()
