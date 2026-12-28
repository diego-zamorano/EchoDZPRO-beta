from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QFileDialog

from test_qt_main import window


def test_save_and_load_default_to_source_picking_folder(window,tmp_path,monkeypatch):
    from echodzpro.readers.rsd_project import import_recording
    from test_bubbles_txt import make
    source=make(tmp_path)
    original=source.read_bytes()
    window.track_plot.set_provider('none')
    window.attach_project(import_recording(source).project)
    folder=source.parent/'Picking'
    seen=[]
    def save(parent,title,suggested,filters):
        seen.append(Path(suggested))
        assert folder.is_dir()
        return suggested,'Active horizon (*.epick)'
    monkeypatch.setattr(QFileDialog,'getSaveFileName',save)
    window.save_picking()
    assert seen==[folder/(source.stem+'_P1.epick')]
    assert seen[0].is_file() and source.read_bytes()==original
    def load(parent,title,initial,filters):
        assert Path(initial)==folder
        return str(seen[0]),''
    monkeypatch.setattr(QFileDialog,'getOpenFileName',load)
    window.load_picking()
    assert window.session.selected_horizon.name==seen[0].name
    assert source.read_bytes()==original


def test_load_uses_source_directory_when_picking_folder_missing(window,tmp_path,monkeypatch):
    from echodzpro.readers.rsd_project import import_recording
    from test_bubbles_txt import make
    source=make(tmp_path)
    window.track_plot.set_provider('none');window.attach_project(import_recording(source).project)
    def load(parent,title,initial,filters):
        assert Path(initial)==source.parent
        return '', ''
    monkeypatch.setattr(QFileDialog,'getOpenFileName',load)
    window.load_picking()
    assert not (source.parent/'Picking').exists()


@pytest.mark.parametrize('mode',['manual','smart'])
def test_color_change_keeps_uncommitted_anchors_and_preview(window,qtbot,monkeypatch,mode):
    import echodzpro.picking.unified as picking
    window.open_demo();window.profiles.setCurrentRow(4)
    tool=window.plot.picking_tool;tool.start(mode)
    tool.select(0,1.25);tool.select(5,1.5)
    if mode=='smart':
        monkeypatch.setattr(picking,'reflector_segment',lambda p,a,c,s,*,check:picking.manual_segment(p,a))
        tool.accept();qtbot.waitUntil(lambda:not tool.busy,timeout=10000)
    anchors=tuple(tool.anchors);pending=tool.pending
    assert anchors and pending is not None
    previous=window.session.active.catalog
    monkeypatch.setattr(QColorDialog,'getColor',lambda *args:QColor('#437182'))
    window.change_color()
    assert window.session.active.catalog is not previous
    assert tool.mode==mode and tuple(tool.anchors)==anchors and tool.pending is pending
    assert tool.context==tool.read_context()
    assert window.session.selected_horizon.color=='#437182'
    tool.accept()
    assert window.session.active.catalog.get(1).picks


def test_color_change_during_smart_computation_keeps_result(window,qtbot,monkeypatch):
    import echodzpro.picking.unified as picking
    started,release=Event(),Event()
    def slow(profile,anchors,config,stack,*,check):
        started.set()
        while not release.wait(.01):check()
        return picking.manual_segment(profile,anchors)
    monkeypatch.setattr(picking,'reflector_segment',slow)
    monkeypatch.setattr(QColorDialog,'getColor',lambda *args:QColor('#437182'))
    window.open_demo();window.profiles.setCurrentRow(4)
    tool=window.plot.picking_tool;tool.start('smart')
    tool.select(0,1.25);tool.select(5,1.5);tool.accept()
    try:
        qtbot.waitUntil(started.is_set,timeout=3000)
        worker=tool._smart_worker;anchors=tuple(tool.anchors)
        window.change_color()
        assert tool.mode=='smart' and tool._smart_worker is worker
        assert tuple(tool.anchors)==anchors and not worker.token._event.is_set()
        release.set();qtbot.waitUntil(lambda:not tool.busy,timeout=10000)
        assert tool.pending is not None and tool.context==tool.read_context()
        tool.accept()
        assert window.session.active.catalog.get(1).picks
    finally:release.set()


def test_combined_interpolation_dialog_preview_and_anchor_preservation(window,qtbot,monkeypatch):
    import numpy as np
    from PySide6.QtWidgets import QDialog
    from echodzpro.ui.qt_picking_interpolation import PickingInterpolationDialog
    window.open_demo();window.profiles.setCurrentRow(4)
    tool=window.plot.picking_tool;tool.start('manual')
    tool.select(0,1.25);tool.select(5,1.5);tool.select(10,1.25)
    anchors=tuple(tool.anchors)
    def accept(dialog):
        assert dialog.values()==('Linear','Linear')
        dialog.manual_combo.setCurrentText('Smooth')
        dialog.smart_combo.setCurrentText('Smoother')
        assert dialog.diagram.manual_mode=='Smooth' and dialog.diagram.smart_mode=='Smoother'
        assert not np.allclose(dialog.diagram.manual['Linear'],dialog.diagram.manual['Smooth'])
        assert not np.allclose(dialog.diagram.raw,dialog.diagram.smart['Smoother'])
        dialog.show();qtbot.waitUntil(dialog.isVisible);assert not dialog.diagram.grab().isNull()
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(PickingInterpolationDialog,'exec',accept)
    window.actions['picking_interpolation'].trigger()
    assert (tool.manual_interpolation,tool.smart_interpolation)==('Smooth','Smoother')
    assert tuple(tool.anchors)==anchors and tool.mode=='manual' and tool.pending
    def cancel(dialog):
        assert dialog.values()==('Smooth','Smoother')
        dialog.manual_combo.setCurrentText('Linear')
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(PickingInterpolationDialog,'exec',cancel)
    window.actions['picking_interpolation'].trigger()
    assert (tool.manual_interpolation,tool.smart_interpolation)==('Smooth','Smoother')
    assert tuple(tool.anchors)==anchors


def test_add_horizon_is_only_in_picking_settings(window):
    main=next(a.menu() for a in window.menuBar().actions() if a.text().replace('&','')=='Picking')
    assert main.actions()==[window.actions['show_picking_toolbar']]
    assert window.actions['add'] in window.picking_settings_menu.actions()
    assert window.actions['add'] not in main.actions()
    assert [a.text() for a in window.picking_settings_menu.actions()].count('Picking interpolation...')==1
    assert not any(a.text() in ('Manual interpolation...','Smart interpolation...') for a in window.picking_settings_menu.actions())
    assert not window.actions['add'].isEnabled()
    window.open_demo()
    assert window.actions['add'].isEnabled()
