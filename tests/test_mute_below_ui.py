from PySide6.QtWidgets import QDialog,QDialogButtonBox
from echodzpro.processing import Operation
from echodzpro.ui.qt_mute_below import MuteBelowDialog
from test_filter_scope import _project
from test_qt_main import window


def test_fixed_time_scope_reapply_and_invalid_is_atomic(window,tmp_path,monkeypatch):
    project=_project(tmp_path);window.track_plot.set_provider('none');window.attach_project(project)
    histories=[project.processing_history(str(i)) for i in range(3)]
    def exercise(dialog):
        dialog.mode.setCurrentIndex(dialog.mode.findData('time'))
        assert not dialog.time.isHidden() and dialog.horizon.isHidden()
        dialog.time.setValue(4.)
        dialog.transition.setCurrentIndex(dialog.transition.findData('linear'))
        dialog.width.setValue(2.)
        dialog.scope.selector.setCurrentIndex(1)
        dialog.buttons.button(QDialogButtonBox.StandardButton.Apply).click()
        assert [len(h.current.layers) for h in histories]==[1,1,1]
        assert [h.current.layers[0].value.fixed_time for h in histories]==[4.,4.,4.]
        dialog.time.setValue(6.)
        dialog.buttons.button(QDialogButtonBox.StandardButton.Apply).click()
        assert [len(h.current.layers) for h in histories]==[1,1,1]
        before=[h.current for h in histories]
        dialog.time.setValue(10.) # exceeds first two profiles' time range
        dialog.buttons.button(QDialogButtonBox.StandardButton.Apply).click()
        assert dialog.error.text() and [h.current for h in histories]==before
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(MuteBelowDialog,'exec',exercise)
    window.processing_panel.add(Operation.BELOW)
    assert [h.current.layers[0].value.fixed_time for h in histories]==[6.,6.,6.]


def test_reference_switch_and_edit_existing_layer(window,tmp_path,monkeypatch):
    project=_project(tmp_path);window.track_plot.set_provider('none');window.attach_project(project)
    history=project.processing_history()
    calls=[]
    def exercise(dialog):
        calls.append(dialog)
        dialog.mode.setCurrentIndex(dialog.mode.findData('picking'))
        assert dialog.time.isHidden() and not dialog.horizon.isHidden()
        dialog.mode.setCurrentIndex(dialog.mode.findData('time'))
        dialog.time.setValue(3.)
        dialog.transition.setCurrentIndex(dialog.transition.findData('exponential'))
        dialog.width.setValue(1.)
        dialog.buttons.button(QDialogButtonBox.StandardButton.Apply).click()
        assert not dialog.error.text()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(MuteBelowDialog,'exec',exercise)
    window.processing_panel.add(Operation.BELOW)
    assert history.current.layers[0].value.fixed_time==3.
    assert history.current.layers[0].value.shape=='exponential'
    window.processing_panel.widget.setCurrentRow(0)
    window.processing_panel.edit()
    assert len(history.current.layers)==1
    assert history.current.layers[0].value.fixed_time==3.


def test_picking_reference_applies_gradual_transition(window,tmp_path,monkeypatch):
    from echodzpro.picking import Pick
    project=_project(tmp_path);profile=project.entries[0].profile
    project.history('0').apply('pick',lambda c:c.edit(1,[(profile.key_at(0),Pick.for_profile(profile,4.))]))
    window.track_plot.set_provider('none');window.attach_project(project)
    def exercise(dialog):
        dialog.mode.setCurrentIndex(dialog.mode.findData('picking'))
        dialog.transition.setCurrentIndex(dialog.transition.findData('cosine'))
        dialog.width.setValue(1.)
        dialog.buttons.button(QDialogButtonBox.StandardButton.Apply).click()
        assert not dialog.error.text()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(MuteBelowDialog,'exec',exercise)
    window.processing_panel.add(Operation.BELOW)
    value=project.processing_history('0').current.layers[0].value
    assert value.fixed_time is None and value.shape=='cosine' and value.taper==1.
    assert value.lookup[int(profile.record_ids[0])]==(4.,)
    assert value.lookup[int(profile.record_ids[1])]==(None,)
