"""Progress indicator for filter publication and the resulting viewport render."""
from PySide6.QtCore import QEventLoop, Qt
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QProgressBar, QVBoxLayout


class FilterProgress(QDialog):
    def __init__(self, parent):
        super().__init__(parent, Qt.WindowType.Dialog | Qt.WindowType.CustomizeWindowHint |
                         Qt.WindowType.WindowTitleHint)
        self.setObjectName('filterProgress')
        self.setWindowTitle('Applying filter')
        self.setWindowModality(Qt.WindowModality.WindowModal)
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel('Applying filter and updating the profile...'))
        self.bar=QProgressBar(self)
        self.bar.setRange(0,0)
        layout.addWidget(self.bar)

    def begin(self):
        self.show()
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)

    def finish(self, *_):
        try:
            self.hide()
            self.deleteLater()
        except RuntimeError:
            pass  # Parent closed while a worker was completing.

    def wait_for_view(self, window):
        plot=getattr(window,'plot',None)
        if plot is None or not hasattr(plot,'when_viewport_ready'):
            self.finish()
            return
        plot.when_viewport_ready(self.finish,self.finish)


def apply_with_progress(window, callback, *, parent=None):
    """Reuse a surrounding indicator for nested filter-publishing calls."""
    if any(isinstance(w,FilterProgress) and w.isVisible() for w in QApplication.topLevelWidgets()):
        return callback()
    progress=FilterProgress(parent or QApplication.activeModalWidget() or window)
    progress.begin()
    try:
        result=callback()
    except BaseException:
        progress.finish()
        raise
    progress.wait_for_view(window)
    return result
