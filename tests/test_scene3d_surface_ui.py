from PySide6.QtWidgets import QDialog
from echodzpro.scene3d.surface_ui import SurfaceDialog


def test_surface_options_require_documented_compatibility(qtbot):
    dialog=SurfaceDialog();qtbot.addWidget(dialog);dialog.show()
    dialog.accept()
    assert dialog.result()!=QDialog.DialogCode.Accepted and dialog.options is None
    dialog.edge.setValue(25.)
    dialog.provenance.setText('Survey reference')
    dialog.confirm.setChecked(True)
    dialog.accept()
    assert dialog.result()==QDialog.DialogCode.Accepted
    assert dialog.options.max_edge_m==25. and dialog.options.provenance=='Survey reference'


def test_gap_requires_explicit_segment_selection(qtbot):
    horizons=[{'profile_name':'R1','horizon_id':1,'segments':[[0,5],[5,8]]},
              {'profile_name':'R2','horizon_id':1,'segments':[[0,7]]}]
    dialog=SurfaceDialog(None,horizons);qtbot.addWidget(dialog)
    dialog.edge.setValue(25.);dialog.provenance.setText('Same datum');dialog.confirm.setChecked(True)
    dialog.accept();assert dialog.result()!=QDialog.DialogCode.Accepted
    dialog.segment_selectors[0].setCurrentIndex(2);dialog.accept()
    assert dialog.options.segments==(1,0)
