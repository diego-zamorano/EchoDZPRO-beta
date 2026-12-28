from types import SimpleNamespace
from echodzpro.scene3d.sidevu_reference_ui import SideVuReferenceDialog


def test_selector_defaults_to_recorded_and_returns_picking(qtbot):
    horizon=SimpleNamespace(id=2,name='Lake floor',picks=(1,))
    catalog=SimpleNamespace(horizons=(horizon,))
    profile=SimpleNamespace(source=SimpleNamespace(stream='rsd:0:0'))
    entry=SimpleNamespace(catalog=catalog,profile=profile)
    dialog=SideVuReferenceDialog(None,[entry]);qtbot.addWidget(dialog)
    assert dialog.selection() is None and not dialog.tolerance.isEnabled()
    dialog.source.setCurrentIndex(1)
    assert dialog.tolerance.isEnabled() and dialog.selection()==(catalog,2,40.)


def test_selector_loads_matching_file(qtbot,monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    import echodzpro.picking.files as files
    horizon=SimpleNamespace(id=3,name='File horizon',picks=(1,))
    profile=SimpleNamespace(source=SimpleNamespace(stream='rsd:0:0'))
    catalog=SimpleNamespace(horizons=(horizon,),profile=profile)
    entry=SimpleNamespace(catalog=SimpleNamespace(horizons=()),profile=profile)
    dialog=SideVuReferenceDialog(None,[entry]);qtbot.addWidget(dialog)
    monkeypatch.setattr(QFileDialog,'getOpenFileName',lambda *args:('test.epick',''))
    monkeypatch.setattr(files,'load_picking',lambda profile,path:catalog)
    dialog.load_file()
    assert dialog.selection()==(catalog,3,40.)
