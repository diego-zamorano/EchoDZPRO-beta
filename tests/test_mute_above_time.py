import json
import numpy as np
import pytest
from PySide6.QtWidgets import QDialog, QDialogButtonBox

from echodzpro.horizon_layers import Frozen
from echodzpro.processing import Operation, Stack
from echodzpro.picking import PickingCatalog, Pick
from echodzpro.ui.qt_mute_below import MuteBelowDialog
from test_mute_below_time import profile
from test_filter_scope import _project
from test_qt_main import window


@pytest.mark.parametrize('shape,width,expected',[
    ('direct',0.,[0,0,0,1,1]),
    ('linear',2.,[0,0,.5,1,1]),
    ('cosine',2.,[0,0,.5,1,1]),
    ('exponential',2.,[0,0,(np.exp(2)-1)/(np.exp(4)-1),1,1]),
])
def test_above_time_transitions_keep_boundary_and_nodata(shape,width,expected):
    p=profile()
    value=Frozen.capture_fixed(p,13.,width,shape=shape)
    stack=Stack().add(Operation.ABOVE,value)
    restored=Stack.load(json.loads(json.dumps(stack.dump())))
    result=restored.evaluate(p.amplitudes,p.valid_mask,records=p.record_ids)
    np.testing.assert_allclose(result[:,0],expected,atol=1e-7)
    assert np.isnan(result[2,1])
    np.testing.assert_array_equal(p.amplitudes,np.ones((5,3)))


def test_above_dialog_scope_update_and_top_removed(window,tmp_path,monkeypatch):
    project=_project(tmp_path);window.track_plot.set_provider('none');window.attach_project(project)
    histories=[project.processing_history(str(i)) for i in range(3)]
    def exercise(dialog):
        assert dialog.windowTitle()=='Mute Above'
        dialog.mode.setCurrentIndex(dialog.mode.findData('time'))
        dialog.time.setValue(4.)
        dialog.transition.setCurrentIndex(dialog.transition.findData('linear'))
        dialog.width.setValue(2.)
        if dialog.scope: dialog.scope.selector.setCurrentIndex(1)
        dialog.buttons.button(QDialogButtonBox.StandardButton.Apply).click()
        assert not dialog.error.text()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(MuteBelowDialog,'exec',exercise)
    window.processing_panel.add(Operation.ABOVE)
    assert all(len(h.current.layers)==1 and h.current.layers[0].operation is Operation.ABOVE for h in histories)
    window.processing_panel.widget.setCurrentRow(0)
    window.processing_panel.edit()
    assert len(histories[0].current.layers)==1
    assert all('Top Mute' not in action.text() for action in window.processing_panel.horizon_menu.actions())


def test_above_picking_without_pick_leaves_other_traces_unchanged():
    p=profile()
    catalog=PickingCatalog(p).edit(1,[(p.key_at(0),Pick.for_profile(p,13.))])
    value=Frozen.capture(catalog,[1],2.,shape='linear')
    result=Stack().add(Operation.ABOVE,value).evaluate(p.amplitudes,p.valid_mask,records=p.record_ids)
    np.testing.assert_allclose(result[:,0],[0,0,.5,1,1])
    np.testing.assert_array_equal(result[:,2],np.ones(5))
