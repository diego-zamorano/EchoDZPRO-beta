from types import SimpleNamespace

from echodzpro.ui.qt_filter_progress import FilterProgress
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QWidget


def test_progress_stays_open_until_render_finishes(qtbot):
    parent=QWidget()
    qtbot.addWidget(parent)
    parent.show()
    callbacks=[]
    parent.plot=SimpleNamespace(when_viewport_ready=lambda ready,error:callbacks.append((ready,error)))
    progress=FilterProgress(parent)
    progress.begin()
    assert progress.isVisible()
    assert progress.bar.minimum()==progress.bar.maximum()==0
    progress.wait_for_view(parent)
    assert progress.isVisible() and len(callbacks)==1
    callbacks[0][0]()
    assert not progress.isVisible()


def test_progress_closes_when_render_fails(qtbot):
    parent=QWidget()
    qtbot.addWidget(parent)
    callbacks=[]
    parent.plot=SimpleNamespace(when_viewport_ready=lambda ready,error:callbacks.append((ready,error)))
    progress=FilterProgress(parent)
    progress.begin();progress.wait_for_view(parent)
    callbacks[0][1](RuntimeError('render failed'))
    assert not progress.isVisible()


def test_filter_form_keeps_progress_open_until_viewport_is_ready(qtbot):
    from echodzpro.ui.qt_filter_form import parameters
    parent=QWidget()
    qtbot.addWidget(parent)
    parent.show()
    callbacks=[]
    parent.plot=SimpleNamespace(when_viewport_ready=lambda ready,error:callbacks.append((ready,error)))
    observed=[]

    def apply(_values):
        progress=parent.findChild(FilterProgress,'filterProgress')
        observed.append(progress is not None and progress.isVisible())

    def interact():
        dialog=QApplication.activeModalWidget()
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Apply).click()
        progress=parent.findChild(FilterProgress,'filterProgress')
        assert observed == [True] and progress.isVisible()
        callbacks[0][0]()
        assert not progress.isVisible()
        dialog.reject()

    QTimer.singleShot(0,interact)
    parameters(parent,'Test filter',[('Value',1.,0.,2.)],on_apply=apply)
    assert observed==[True]


def test_direct_processing_command_also_shows_progress(qtbot,monkeypatch):
    from echodzpro.ui.main import MainWindow
    window=MainWindow()
    qtbot.addWidget(window,before_close_func=lambda w:setattr(w,'_dirty',False))
    window.show();window.open_demo()
    seen=[]
    original=FilterProgress.begin
    def begin(dialog):
        original(dialog)
        seen.append(dialog.isVisible())
    monkeypatch.setattr(FilterProgress,'begin',begin)
    assert window.processing_panel.command(lambda stack:stack.add('Gain',2),'Add Gain')
    assert seen==[True]
