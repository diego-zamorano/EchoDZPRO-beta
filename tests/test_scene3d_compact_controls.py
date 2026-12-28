import pytest
from PySide6.QtCore import QPoint,Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QComboBox,QDoubleSpinBox,QHBoxLayout,QLabel,QProgressBar,
                               QPushButton,QToolButton,QVBoxLayout,QWidget)

from echodzpro.scene3d.compact_controls import build_compact_controls


def test_compact_controls_preserve_widgets_actions_and_callbacks(qtbot):
    window=QWidget();qtbot.addWidget(window);layout=QVBoxLayout(window)
    tree=QWidget(window);tree_layout=QVBoxLayout(tree);tree_layout.addWidget(QLabel('Layers'))
    reset=QPushButton('Reset',window);navigation=QToolButton(window);camera=QComboBox(window)
    camera.addItem('Camera');exaggeration=QDoubleSpinBox(window);exaggeration.setValue(2)
    surface=QPushButton('Surface',window);surface.setEnabled(False)
    measure=QPushButton('Measure',window);measure.setCheckable(True)
    dem=QPushButton('DEM',window);unit=QComboBox(window);unit.addItems(['m','ft'])
    progress=QProgressBar(window);cancel=QPushButton('Cancel',window)
    progress.hide();cancel.hide();events=[]
    measure.clicked.connect(lambda checked:events.append(('measure',checked)))
    cancel.clicked.connect(lambda:events.append(('cancel',True)))
    action=QAction('Open scene',window);action.triggered.connect(lambda:events.append(('open',True)))
    bar,menus,footer=build_compact_controls(window,tree,reset=reset,navigation=navigation,camera=camera,
        scene=(surface,action),tools=(measure,),terrain=(dem,unit),exaggeration=exaggeration,
        progress=progress,cancel=cancel,on_sidevu=lambda:events.append(('sidevu',True)),
        on_recorded_bottom=lambda:events.append(('bottom',True)))
    layout.addWidget(bar);layout.addWidget(tree);window.show();qtbot.waitExposed(window)
    assert footer.parent() is tree and footer.isAncestorOf(exaggeration)
    assert exaggeration.value()==2 and progress.isHidden() and cancel.isHidden()
    assert not surface.isEnabled() and surface.parent() is menus['Scene']
    surface.setEnabled(True);assert surface.isEnabled()
    assert action in menus['Scene'].actions()
    action.trigger()
    menus['Tools'].popup(window.mapToGlobal(QPoint(20,20)))
    qtbot.waitUntil(measure.isVisible,timeout=2000)
    qtbot.mouseClick(measure,Qt.MouseButton.LeftButton)
    qtbot.waitUntil(lambda:not menus['Tools'].isVisible(),timeout=2000)
    cancel.click()
    menus['Scene'].findChild(QAction,'openSideVu3D').trigger()
    menus['Scene'].findChild(QAction,'openRecordedBottom3D').trigger()
    assert events==[('open',True),('measure',True),('cancel',True),('sidevu',True),('bottom',True)]
    assert measure.isChecked() and unit.currentText()=='m'
    progress.show();cancel.show();assert not progress.isHidden() and not cancel.isHidden()


def test_compact_controls_validate_before_reparenting(qtbot):
    window=QWidget();qtbot.addWidget(window)
    tree=QWidget(window);QVBoxLayout(tree)
    reset=QPushButton('Reset',window);nav=QToolButton(window);camera=QComboBox(window)
    scale=QDoubleSpinBox(window);progress=QProgressBar(window);cancel=QPushButton('Cancel',window)
    with pytest.raises(ValueError,match='more than one'):
        build_compact_controls(window,tree,reset=reset,navigation=nav,camera=camera,
            scene=(reset,),exaggeration=scale,progress=progress,cancel=cancel)
    assert reset.parent() is window and scale.parent() is window
    assert tree.layout().count()==0


def test_vertical_rail_preserves_controls_and_keeps_jobs_outside_rail(qtbot):
    window=QWidget();qtbot.addWidget(window);layout=QHBoxLayout(window)
    tree=QWidget(window);QVBoxLayout(tree).addWidget(QLabel('Layers'))
    reset=QPushButton('Reset camera',window);nav=QToolButton(window);nav.setText('Navigate')
    camera=QComboBox(window);camera.addItems(['Camera','Top']);scale=QDoubleSpinBox(window)
    progress=QProgressBar(window);cancel=QPushButton('Cancel',window);progress.hide();cancel.hide()
    events=[];reset.clicked.connect(lambda:events.append('reset'))
    camera.currentIndexChanged.connect(lambda index:events.append(('camera',index)))
    cancel.clicked.connect(lambda:events.append('cancel'))
    scene=QPushButton('Open',window);scene.setEnabled(False)
    bar,menus,footer=build_compact_controls(window,tree,reset=reset,navigation=nav,camera=camera,
        scene=(scene,),exaggeration=scale,progress=progress,cancel=cancel,orientation='vertical')
    layout.addWidget(bar);layout.addWidget(tree);window.show();qtbot.waitExposed(window)
    assert bar.width()==36 and layout.itemAt(0).widget() is bar and layout.itemAt(1).widget() is tree
    assert not reset.icon().isNull() and not nav.icon().isNull()
    assert reset.toolTip() and nav.toolTip() and reset.accessibleName() and nav.accessibleName()
    for name in ('Scene','Tools','Terrain'):
        button=bar.findChild(QToolButton,'compact'+name+'3D')
        assert button is not None and not button.icon().isNull() and button.toolTip()==name
    camera_button=bar.findChild(QToolButton,'compactCamera3D')
    assert camera_button is not None and not camera_button.icon().isNull()
    camera_button.menu().popup(window.mapToGlobal(QPoint(50,20)))
    qtbot.waitUntil(camera.isVisible,timeout=2000)
    camera.setCurrentIndex(1);camera_button.menu().close()
    reset.click();assert not scene.isEnabled()
    assert progress.isHidden() and cancel.isHidden() and footer.isAncestorOf(progress)
    assert footer.isAncestorOf(cancel) and not bar.isAncestorOf(progress)
    progress.show();cancel.show();cancel.click()
    assert not progress.isHidden() and not cancel.isHidden() and bar.width()==36
    assert events==[('camera',1),'reset','cancel']
